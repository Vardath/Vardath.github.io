"""Fast metadata-only check of changed intelligence wheel pins in CI.

No package installation, source archives, model startup or user-runtime network.
The existing hash-enforced native Windows installation remains authoritative.
"""
import argparse
import json
import re
import subprocess
from pathlib import Path
from urllib.request import Request, urlopen

try:
    from packaging.requirements import Requirement
    from packaging.specifiers import SpecifierSet
    from packaging.tags import cpython_tags, compatible_tags
    from packaging.utils import canonicalize_name, parse_wheel_filename
except ImportError:
    # setup-python provides pip; use its bundled parser only on CI hosts
    # without standalone packaging. No additional network installation.
    from pip._vendor.packaging.requirements import Requirement
    from pip._vendor.packaging.specifiers import SpecifierSet
    from pip._vendor.packaging.tags import cpython_tags, compatible_tags
    from pip._vendor.packaging.utils import canonicalize_name, parse_wheel_filename

LOCK='DeepThorT-Triad/requirements-intelligence.txt'
SCRIPT='DeepThorT-Triad/ci_wheel_audit.py'
MINORS=(10,11,12,13)
REPAIR_SAMPLES={'h11','anyio','click','tqdm'}
HASH=re.compile(r'--hash=sha256:([0-9a-f]{64})(?=\s|$)')

def pins(source):
    result={}
    for line in source.splitlines():
        line=line.strip()
        if not line or line.startswith('#'):continue
        parts=re.split(r'\s+--hash=',line,maxsplit=1)
        if len(parts)!=2:raise ValueError('Missing wheel hash: '+line)
        requirement=Requirement(parts[0].strip())
        versions=list(requirement.specifier)
        if (requirement.url or requirement.extras or len(versions)!=1
                or versions[0].operator!='==' or '*' in versions[0].version):
            raise ValueError('Expected exact distribution version')
        raw='--hash='+parts[1]
        hashes=frozenset(HASH.findall(raw))
        if not hashes or HASH.sub('',raw).strip():
            raise ValueError('Invalid SHA256 pin for '+requirement.name)
        name=canonicalize_name(requirement.name)
        key=(name,str(requirement.marker or ''))
        if key in result:raise ValueError('Duplicate requirement '+str(key))
        result[key]=(requirement,versions[0].version,hashes)
    return result

def changed(old,new,*,samples=False):
    previous,current=pins(old),pins(new)
    chosen=[(key,value) for key,value in current.items()
            if key not in previous or value[1:]!=previous[key][1:]]
    if samples:
        chosen_keys={key for key,_ in chosen}
        chosen.extend((key,value) for key,value in current.items()
                      if key[0] in REPAIR_SAMPLES and key not in chosen_keys)
    return [value for _,value in sorted(chosen,key=lambda pair:pair[0])]

def environment(minor):
    v=f'3.{minor}'
    return {'python_version':v,'python_full_version':v+'.0',
            'implementation_name':'cpython','implementation_version':v+'.0',
            'platform_python_implementation':'CPython','sys_platform':'win32',
            'os_name':'nt','platform_system':'Windows','platform_machine':'AMD64',
            'platform_release':'10','platform_version':'10.0','extra':''}

def supported_tags(minor):
    version=(3,minor);interpreter=f'cp3{minor}'
    return set(cpython_tags(version,abis=[interpreter],platforms=['win_amd64'])) | set(
        compatible_tags(version,interpreter=interpreter,platforms=['win_amd64']))

def metadata(name,version):
    request=Request(f'https://pypi.org/pypi/{name}/{version}/json',
                    headers={'Accept':'application/json','User-Agent':'DeepThorTriad-CI-wheel-audit/1'})
    with urlopen(request,timeout=20) as response:
        return json.load(response)

def audit(pin,fetch=metadata):
    req,version,hashes=pin
    name=canonicalize_name(req.name)
    release=fetch(name,version)
    info=release['info']
    if canonicalize_name(info['name'])!=name or info['version'] not in SpecifierSet('=='+version):
        raise ValueError(f'{name}: release metadata identity mismatch')
    wheels={}
    for entry in release['urls']:
        filename=entry.get('filename','')
        digest=entry.get('digests',{}).get('sha256')
        if digest not in hashes or entry.get('packagetype')!='bdist_wheel' or entry.get('yanked'):
            continue
        wheel_name,wheel_version,_,tags=parse_wheel_filename(filename)
        if wheel_name!=name or str(wheel_version) not in SpecifierSet('=='+version):continue
        wheels[digest]=(filename,tags,entry.get('requires_python') or info.get('requires_python') or '')
    missing=hashes-set(wheels)
    if missing:
        raise ValueError(f'{name}=={version}: SHA256 not published for non-yanked wheel: {", ".join(sorted(missing))}')
    selected={}
    for minor in MINORS:
        if req.marker and not req.marker.evaluate(environment(minor)):continue
        tags=supported_tags(minor)
        matches=sorted(filename for filename,wtags,requires in wheels.values()
                       if tags&wtags and f'3.{minor}.0' in SpecifierSet(requires))
        if not matches:
            raise ValueError(f'{name}=={version}: no pinned compatible Windows x64 wheel for Python 3.{minor}')
        selected[f'3.{minor}']=matches
    return selected

def git(*args):
    return subprocess.check_output(['git',*args],timeout=30,text=True,encoding='utf-8')

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--base',required=True)
    p.add_argument('--head',required=True)
    args=p.parse_args()
    files=set(git('diff','--name-only',args.base,args.head,'--',LOCK,SCRIPT).splitlines())
    if not files:return
    previous=git('show',args.base+':'+LOCK)
    current=git('show',args.head+':'+LOCK)
    work=changed(previous,current,samples=SCRIPT in files)
    for pin in work:
        print(f'Auditing {pin[0].name}=={pin[1]}',flush=True)
        print(json.dumps(audit(pin),sort_keys=True),flush=True)
    print(f'Wheel metadata audit passed: {len(work)} changed/sample pins; native execution remains required.',flush=True)

if __name__=='__main__':main()
