"""Prepared mutation-test fixture and explicit evidence checks.

No arbitrary source execution, repository edits or automatic mutation runs.
The initial native fixture uses only a host-owned disposable project.
"""
from pathlib import Path
import hashlib
import re

VERSION='3.9.0'
# The installed console-script entry point imports the canonical module; avoid
# re-executing __main__ under a second module identity in spawn workers.
ENTRYPOINT='from mutmut.__main__ import cli; cli()'
SOURCE='def increment(value):\n    return value + 1\n'
STRONG_TEST='from sample import increment\n\ndef test_increment():\n    assert increment(2) == 3\n'
WEAK_TEST='from sample import increment\n\ndef test_increment():\n    assert increment(2) is not None\n'
CONFIG='[tool.mutmut]\nsource_paths = ["sample.py"]\nprocess_isolation = "spawn"\nuse_setproctitle = false\n'
# Only the fixture module is expected; no result lines from other projects.
LINE=re.compile(r'\s*(sample(?:\.[A-Za-z_][A-Za-z0-9_]*)+):\s+([a-z][a-z_ ]*)\s*')
STATES=frozenset(('killed','survived','no tests','no_tests','timeout','suspicious','skipped',
                  'segfault','type check error','type_check_error','not checked','not_checked'))

def create_fixture(root,*,strong):
    if type(strong) is not bool:raise ValueError('Expected explicit fixture strength')
    root=Path(root)
    root.mkdir(parents=False,exist_ok=False)
    content={'sample.py':SOURCE,'test_sample.py':STRONG_TEST if strong else WEAK_TEST,'pyproject.toml':CONFIG}
    for name,body in content.items():
        with (root/name).open('x',encoding='utf-8',newline='\n') as out:out.write(body)
    return {name:hashlib.sha256((root/name).read_bytes()).hexdigest() for name in content}

def intact(root,hashes):
    root=Path(root)
    return all((root/name).is_file() and not (root/name).is_symlink()
               and hashlib.sha256((root/name).read_bytes()).hexdigest()==digest
               for name,digest in hashes.items())

def parse_results(output):
    if not isinstance(output,str):raise ValueError('Expected mutation result text')
    results={}
    for line in output.splitlines():
        if not line.strip():continue
        match=LINE.fullmatch(line)
        if not match:raise ValueError('Unexpected mutation result line')
        key,state=match.groups()
        if key in results or state not in STATES:raise ValueError('Invalid mutation evidence')
        results[key]=state
    if not results:raise ValueError('No mutation results')
    return results

def compare(strong,weak):
    if not isinstance(strong,dict) or not isinstance(weak,dict) or not strong or set(strong)!=set(weak):
        raise ValueError('Require identical nonempty mutant identities')
    if any(state not in STATES for rows in (strong,weak) for state in rows.values()):
        raise ValueError('Unknown mutant state')
    detected=sorted(key for key in strong if strong[key]=='killed' and weak[key]=='survived')
    return {'status':'observed' if detected else 'no_observed_improvement',
            'mutants':len(strong),'strong_killed':sum(v=='killed' for v in strong.values()),
            'weak_killed':sum(v=='killed' for v in weak.values()),'newly_detected':detected,
            'fixture_only':True,'production_changed':False}


def run_fixture(*,run=None,check_version=None):
    """Execute only the fixed synthetic project in a fresh temporary directory.

    Production source and existing project tests are never copied or mutated.
    Actual CLI results, not predetermined mutation outcomes, are compared.
    """
    import os
    import sys
    import subprocess
    import tempfile
    from importlib.metadata import version
    if (check_version or version)('mutmut')!=VERSION:
        raise RuntimeError('Unexpected mutmut version')
    execute=run or subprocess.run
    env={k:v for k,v in os.environ.items() if k.upper() not in
         ('PYTHONPATH','PYTHONHOME','PYTEST_ADDOPTS','PYTEST_PLUGINS','MUTANT_UNDER_TEST')}
    env['PYTEST_DISABLE_PLUGIN_AUTOLOAD']='1'
    def command(root,*args):
        try:
            return execute([sys.executable,'-I','-X','utf8','-c',ENTRYPOINT,*args],
                           cwd=root,env=env,check=True,capture_output=True,text=True,
                           encoding='utf-8',errors='replace',timeout=120)
        except (subprocess.CalledProcessError,subprocess.TimeoutExpired) as exc:
            # This runner only executes the fixed public synthetic fixture.
            # Surface bounded diagnostic output instead of losing the cause.
            def excerpt(value):
                if isinstance(value,bytes):value=value.decode('utf-8',errors='replace')
                return (value or '')[-6000:].replace(str(root),'<fixture>')
            raise RuntimeError(
                f'Mutmut {root.name} {args[0]} failed: {type(exc).__name__}; '
                f'exit={getattr(exc,"returncode",None)}\n'
                f'stdout:\n{excerpt(exc.stdout)}\nstderr:\n{excerpt(exc.stderr)}'
            ) from exc
    results={}
    with tempfile.TemporaryDirectory(prefix='triad-mutation-') as td:
        for label,strong in (('strong',True),('weak',False)):
            root=Path(td)/label
            hashes=create_fixture(root,strong=strong)
            command(root,'run','--max-children','1')
            # mutmut 3.9.0 declares --all as a Boolean value, not a flag.
            result=command(root,'results','--all=true')
            if not intact(root,hashes):
                raise RuntimeError('Original fixture changed during mutation testing')
            results[label]=parse_results(result.stdout)
        report=compare(results['strong'],results['weak'])
        return dict(report,source_integrity_verified=True,backend='mutmut',
                    strong_results=results['strong'],weak_results=results['weak'])


def project_target(value):
    """Initial explicit single-module project mutation scope."""
    if (not isinstance(value,str) or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*\.py',value)
            or value.startswith('test_') or value in ('conftest.py','setup.py','__init__.py')):
        raise ValueError('Select one top-level implementation Python module')
    return value

def project_results(output,module):
    """Same strict state parsing as the fixed native fixture, scoped to the module."""
    project_target(module)
    pattern=re.compile(r'\s*('+re.escape(module[:-3])+r'(?:\.[A-Za-z_][A-Za-z0-9_]*)+):\s+([a-z][a-z_ ]*)\s*')
    result={}
    for line in output.splitlines():
        if not line.strip():continue
        match=pattern.fullmatch(line)
        if not match:raise ValueError('Unexpected project mutant result')
        key,state=match.groups()
        if key in result or state not in STATES:raise ValueError('Invalid project mutation evidence')
        result[key]=state
    if not result:raise ValueError('No project mutation results')
    return result

def project_inputs(root,suite,target,expected):
    from .integration_suite import fingerprint, suite_path
    root=Path(root)
    target=project_target(target)
    suite_path(root,suite)
    selected={}
    prefix=suite+'/'
    def collect(relative,raw):
        if relative==target or (relative.startswith(prefix) and '/' not in relative[len(prefix):]
                and re.fullmatch(r'test_[A-Za-z0-9_]+\.py',relative[len(prefix):])):
            selected[relative]=raw
    if fingerprint(root,observe=collect)!=expected:
        raise ValueError('Reviewed source or tests changed')
    if target not in selected or len(selected)<2:
        raise ValueError('Mutation testing requires selected module and flat test_*.py files')
    return selected

def run_project(root,plan,*,run=None,check_version=None):
    """Execute reviewed source/test bytes only in a disposable project, not a sandbox."""
    import json
    import os
    import sys
    import subprocess
    import tempfile
    from importlib.metadata import version
    from .integration_suite import validate,fingerprint
    root,_=validate(root,plan)
    target=plan['mutation_target']
    inputs=project_inputs(root,plan['suite'],target,plan['fingerprint'])
    if (check_version or version)('mutmut')!=VERSION:
        raise ValueError('Pinned mutmut unavailable; use Install Dependencies')
    execute=run or subprocess.run
    env={k:v for k,v in os.environ.items() if k.upper() not in
         ('PYTHONPATH','PYTHONHOME','PYTEST_ADDOPTS','PYTEST_PLUGINS','MUTANT_UNDER_TEST')}
    env['PYTEST_DISABLE_PLUGIN_AUTOLOAD']='1'
    with tempfile.TemporaryDirectory(prefix='triad-project-mutation-') as td:
        work=Path(td)
        hashes={}
        for relative,raw in inputs.items():
            name=Path(relative).name
            (work/name).write_bytes(raw)
            hashes[name]=hashlib.sha256(raw).hexdigest()
        config='[tool.mutmut]\nsource_paths = ['+json.dumps(target)+']\nprocess_isolation = "spawn"\nuse_setproctitle = false\n'
        (work/'pyproject.toml').write_bytes(config.encode('utf-8'))
        hashes['pyproject.toml']=hashlib.sha256(config.encode('utf-8')).hexdigest()
        def command(*args):
            return execute([sys.executable,'-I','-X','utf8','-c',ENTRYPOINT,*args],
                cwd=work,env=env,check=True,capture_output=True,text=True,
                encoding='utf-8',errors='replace',timeout=120)
        try:
            command('run','--max-children','1')
            observed=project_results(command('results','--all=true').stdout,target)
        except (subprocess.SubprocessError,OSError,ValueError) as exc:
            raise ValueError('Project mutation execution incomplete: '+type(exc).__name__) from exc
        if not intact(work,hashes):
            raise ValueError('Disposable original source or tests changed')
        if fingerprint(root)!=plan['fingerprint']:
            raise ValueError('Reviewed original project changed during mutation testing')
    complete=all(state in ('killed','survived') for state in observed.values())
    return {'schema':'janus-project-mutation-result-v1','status':'observed' if complete else 'inconclusive',
            'target':target,'suite':plan['suite'],'source':plan['fingerprint'],
            'input_hashes':{relative:hashlib.sha256(raw).hexdigest() for relative,raw in inputs.items()},
            'results':observed,'killed':sum(v=='killed' for v in observed.values()),
            'survived':sum(v=='survived' for v in observed.values()),
            'source_stable':True,'security_sandbox':False,'full_application_verified':False,
            'backend':'mutmut','version':VERSION}
