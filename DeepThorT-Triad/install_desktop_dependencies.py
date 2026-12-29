"""Install existing desktop document dependency groups, without model weights.

Run through the existing supervised desktop installer. All package manifests
are fixed host-owned files. Preserve the desktop interpreter used by the
production document workers; never install these only into OpenVINO Python.
"""
from pathlib import Path
import subprocess
import sys
from deepthort_local.triad_profiles import ROOT

GROUPS=(
    ('PDF','requirements-pdf-production.txt',('requirements-documents.txt','requirements-pdf-production.txt'),
     {'pypdf':'pypdf','reportlab':'reportlab','pdfplumber':'pdfplumber'}),
    ('Spreadsheet','requirements-spreadsheets.txt',('requirements-spreadsheets.txt',),
     {'openpyxl':'openpyxl','et-xmlfile':'et_xmlfile'}),
    ('Presentation','requirements-presentations.txt',('requirements-presentations.txt',),
     {'python-pptx':'pptx','lxml':'lxml.etree'}),
)

# Verify in a fresh interpreter with the same user site as desktop production.
# Ignore PYTHON* environment overrides and remove the command's cwd import entry;
# -I would hide legitimate per-user pip installations on non-admin Windows.
PROBE = r"""
import sys
if sys.path and sys.path[0] == '':
    del sys.path[0]
import importlib, importlib.metadata as md, json
try:
    from packaging.requirements import Requirement
    from packaging.utils import canonicalize_name
except ImportError:
    from pip._vendor.packaging.requirements import Requirement
    from pip._vendor.packaging.utils import canonicalize_name
pins, modules = json.loads(sys.argv[1])
seen = set()
def check(requirement, extras=()):
    req = Requirement(requirement)
    if req.marker and not any(req.marker.evaluate({'extra': extra}) for extra in ('', *extras)):
        return
    dist = md.distribution(req.name)
    if req.specifier and not req.specifier.contains(dist.version, prereleases=True):
        raise RuntimeError(req.name + ': incompatible installed version ' + dist.version + ' for ' + str(req.specifier))
    key = (canonicalize_name(req.name), tuple(sorted(req.extras)))
    if key in seen:
        return
    seen.add(key)
    for child in dist.requires or ():
        check(child, tuple(req.extras))
for name, version in pins.items():
    check(name + '==' + version)
    importlib.import_module(modules[name])
print('Verified direct pins, imports and declared applicable dependency closure.', flush=True)
"""

def group_pins(root, manifests, modules):
    """Accept exact package pins only, in the known manifest group."""
    pins={}
    for name in manifests:
        for line in (Path(root)/name).read_text('utf-8').splitlines():
            line=line.strip()
            if not line or line.startswith('#') or line=='-r requirements-documents.txt':
                continue
            package,sep,version=line.partition('==')
            if not sep or package not in modules or not version or any(c.isspace() for c in version) or package in pins:
                raise ValueError('Unexpected desktop dependency pin: '+line)
            pins[package]=version
    if pins.keys()!=modules.keys():
        raise ValueError('Incomplete desktop dependency manifest')
    return pins

def install_coverage(root,*,run,python):
    """Reuse the exact shared intelligence pin/hashes in desktop Python."""
    import json
    import re
    import tempfile
    root=Path(root)
    rows=[line.strip() for line in (root/'requirements-intelligence.txt').read_text('utf-8').splitlines()
          if line.strip().startswith('coverage==')]
    if len(rows)!=1 or not re.fullmatch(r'coverage==7\.16\.2(?:\s+--hash=sha256:[0-9a-f]{64})+',rows[0]):
        raise ValueError('Missing or invalid desktop coverage lock row')
    probe=[python,'-E','-c',PROBE,json.dumps([{'coverage':'7.16.2'},{'coverage':'coverage'}],sort_keys=True)]
    if run(probe,cwd=root,check=False,capture_output=True,text=True).returncode:
        with tempfile.TemporaryDirectory(prefix='triad-desktop-coverage-') as td:
            lock=Path(td)/'coverage.txt';lock.write_text(rows[0]+'\n',encoding='utf-8')
            run([python,'-m','pip','--isolated','install','--no-input','--only-binary=:all:',
                 '--require-hashes','--no-deps','-r',str(lock)],cwd=root,check=True)
        run(probe,cwd=root,check=True)

def install_pillow(root,*,run,python):
    """Verify pinned picture decoding in the desktop interpreter used by vision tools."""
    import json
    import re
    import tempfile
    root=Path(root)
    rows=[line.strip() for line in (root/'requirements-intelligence.txt').read_text('utf-8').splitlines()
          if line.strip().startswith('pillow==')]
    if len(rows)!=1 or not re.fullmatch(r'pillow==11\.3\.0(?:\s+--hash=sha256:[0-9a-f]{64})+',rows[0]):
        raise ValueError('Missing or invalid desktop Pillow lock row')
    probe=[python,'-E','-c',PROBE,json.dumps([{'pillow':'11.3.0'},{'pillow':'PIL.Image'}],sort_keys=True)]
    if run(probe,cwd=root,check=False,capture_output=True,text=True).returncode:
        with tempfile.TemporaryDirectory(prefix='triad-desktop-pillow-') as td:
            lock=Path(td)/'pillow.txt';lock.write_text(rows[0]+'\n',encoding='utf-8')
            run([python,'-m','pip','--isolated','install','--no-input','--only-binary=:all:',
                 '--require-hashes','--no-deps','-r',str(lock)],cwd=root,check=True)
        run(probe,cwd=root,check=True)


def install_property_tests(root,*,run,python):
    """Install the existing Hypothesis pin and applicable exact dependencies in desktop Python."""
    import json
    import re
    import tempfile
    root=Path(root)
    pins={'hypothesis':'6.151.2','sortedcontainers':'2.4.0',
          'exceptiongroup':'1.3.1','typing-extensions':'4.15.0'}
    manifest=(root/'requirements-intelligence.txt').read_text('utf-8').splitlines()
    rows=[]
    for name,pin in pins.items():
        matches=[line.strip() for line in manifest if line.strip().startswith(name+'==')]
        marker=r'\s*;\s*python_version\s*<\s*"3\.11"' if name=='exceptiongroup' else ''
        if len(matches)!=1 or not re.fullmatch(re.escape(name+'=='+pin)+marker+
                r'(?:\s+--hash=sha256:[0-9a-f]{64})+',matches[0]):
            raise ValueError('Invalid desktop property-test lock row: '+name)
        row=matches[0]
        if name=='typing-extensions':
            # Needed for the conditional exceptiongroup dependency on Python 3.10.
            # Do not alter desktop typing-extensions on newer interpreters.
            row=re.sub(r'\s+--hash=', ' ; python_version < "3.11" --hash=',row,count=1)
        rows.append(row)
    probe=[python,'-E','-c',PROBE,json.dumps([
        {'hypothesis':pins['hypothesis'],'sortedcontainers':pins['sortedcontainers']},
        {'hypothesis':'hypothesis','sortedcontainers':'sortedcontainers'}],sort_keys=True)]
    if run(probe,cwd=root,check=False,capture_output=True,text=True).returncode:
        with tempfile.TemporaryDirectory(prefix='triad-desktop-property-') as td:
            lock=Path(td)/'property.txt';lock.write_text('\n'.join(rows)+'\n',encoding='utf-8')
            run([python,'-m','pip','--isolated','install','--no-input','--only-binary=:all:',
                 '--require-hashes','--no-deps','-r',str(lock)],cwd=root,check=True)
        run(probe,cwd=root,check=True)

def install_groups(root=ROOT,*,run=subprocess.run,python=sys.executable):
    import json
    root=Path(root)
    failures=[]
    for label,manifest,manifests,modules in GROUPS:
        print('Checking '+label+' dependencies in desktop Python...',flush=True)
        try:
            pins=group_pins(root,manifests,modules)
            probe=[python,'-E','-c',PROBE,json.dumps([pins,modules],sort_keys=True)]
            first=run(probe,cwd=root,check=False,capture_output=True,text=True)
            if first.returncode:
                # Same fixed manifests as the pre-existing dedicated controls.
                # Do not use model-authored package names or commands.
                run([python,'-m','pip','--isolated','install','--no-input','--only-binary=:all:',
                     '-r',str(root/manifest)],cwd=root,check=True)
                run(probe,cwd=root,check=True)
            print(label+' dependencies verified.',flush=True)
        except (OSError,ValueError,subprocess.SubprocessError) as exc:
            failures.append(label)
            print(label+' dependency installation or verification failed: '+str(exc),flush=True)
    print('Checking image and inscription dependencies in desktop Python...',flush=True)
    try:
        install_pillow(root,run=run,python=python)
        print('Pinned desktop Pillow verified.',flush=True)
    except (OSError,ValueError,subprocess.SubprocessError) as exc:
        failures.append('Pillow')
        print('Desktop picture decoding unavailable: '+str(exc),flush=True)
    print('Checking project test Coverage.py in desktop Python...',flush=True)
    try:
        install_coverage(root,run=run,python=python)
        print('Project test Coverage.py verified.',flush=True)
    except (OSError,ValueError,subprocess.SubprocessError) as exc:
        failures.append('Coverage.py')
        print('Project test Coverage.py unavailable: '+str(exc),flush=True)
    print('Checking project property tests in desktop Python...',flush=True)
    try:
        install_property_tests(root,run=run,python=python)
        print('Project property-test dependencies verified.',flush=True)
    except (OSError,ValueError,subprocess.SubprocessError) as exc:
        failures.append('Hypothesis')
        print('Project property tests unavailable: '+str(exc),flush=True)
    if failures:
        raise RuntimeError('Desktop dependency groups failed: '+', '.join(failures))

if __name__=='__main__':
    from deepthort_local.triad_job import verify_root_cap
    verify_root_cap()
    install_groups()
