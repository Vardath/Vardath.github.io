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


# The project mode retains the tested native spawn/CLI contract. Only an
# explicitly reviewed, standalone flat Python module and its tests are copied.
# This is trusted project test execution, NOT a security sandbox.
MODULE=re.compile(r'[A-Za-z_][A-Za-z0-9_]*\Z')
TEST=re.compile(r'test_[A-Za-z_][A-Za-z0-9_]*\.py\Z')
MUTATION_STATES=STATES

def project_inputs(source,tests):
    if (not isinstance(source,str) or not source.endswith('.py')
            or not MODULE.fullmatch(source[:-3]) or source.startswith('test_')
            or source in ('conftest.py','__init__.py','sitecustomize.py','usercustomize.py')):
        raise ValueError('Choose a standalone project Python module')
    if (not isinstance(tests,dict) or not tests
            or any(not isinstance(k,str) or not TEST.fullmatch(k) for k in tests)):
        raise ValueError('Choose existing flat Python test files')
    return source,sorted(tests)

def parse_project_results(output,module):
    if not MODULE.fullmatch(module):raise ValueError('Invalid mutation module')
    pattern=re.compile(r'\s*('+re.escape(module)+r'(?:\.[A-Za-z_][A-Za-z0-9_]*)+):\s+([a-z][a-z_ ]*)\s*')
    results={}
    for line in output.splitlines():
        if not line.strip():continue
        match=pattern.fullmatch(line)
        if not match:raise ValueError('Unexpected project mutant result')
        key,state=match.groups()
        if key in results or state not in MUTATION_STATES:
            raise ValueError('Invalid project mutation result')
        results[key]=state
    if not results:raise ValueError('No project mutation results')
    return results

def run_project(source,source_text,tests,*,run=None,check_version=None):
    import ast
    import json
    import os
    import subprocess
    import sys
    import tempfile
    from collections import Counter
    from importlib.metadata import version
    source,names=project_inputs(source,tests)
    bodies={source:source_text,**tests}
    if any(not isinstance(body,str) or not body.strip() for body in bodies.values()):
        raise ValueError('Expected reviewed Python text')
    if sum(len(body.encode('utf-8')) for body in bodies.values())>2_000_000:
        raise ValueError('Reviewed standalone mutation inputs exceed materialization bound')
    for name,body in bodies.items():ast.parse(body,filename=name)
    if (check_version or version)('mutmut')!=VERSION:raise RuntimeError('Unexpected mutmut version')
    execute=run or subprocess.run
    env={k:v for k,v in os.environ.items() if k.upper() not in
         ('PYTHONPATH','PYTHONHOME','PYTEST_ADDOPTS','PYTEST_PLUGINS','MUTANT_UNDER_TEST')}
    env['PYTEST_DISABLE_PLUGIN_AUTOLOAD']='1'
    with tempfile.TemporaryDirectory(prefix='triad-project-mutation-') as td:
        root=Path(td)
        for name,body in bodies.items():
            (root/name).write_bytes(body.encode('utf-8'))
        config=CONFIG.replace('"sample.py"',json.dumps(source))
        (root/'pyproject.toml').write_bytes(config.encode('utf-8'))
        hashes={name:hashlib.sha256((root/name).read_bytes()).hexdigest()
                for name in (*bodies,'pyproject.toml')}
        def command(*args):
            return execute([sys.executable,'-I','-X','utf8','-c',ENTRYPOINT,*args],
                           cwd=root,env=env,check=True,capture_output=True,text=True,
                           encoding='utf-8',errors='replace',timeout=120)
        command('run','--max-children','1')
        result=command('results','--all=true')
        if not intact(root,hashes):raise RuntimeError('Reviewed disposable inputs changed')
        mutants=parse_project_results(result.stdout,source[:-3])
        counts=dict(Counter(mutants.values()))
        decided=counts.get('killed',0)+counts.get('survived',0)
        return {'status':'observed' if decided else 'inconclusive','backend':'mutmut',
                'source':source,'input_sha256':{name:hashes[name] for name in bodies},
                'mutants':mutants,'counts':counts,
                'mutation_score':counts.get('killed',0)/decided if decided else None,
                'all_mutants_decided':decided==len(mutants),
                'disposable_inputs_unchanged':True,'fixture_only':False,
                'complete_project_verified':False}


PROJECT_SCHEMA='janus-project-mutation-v1'

def reviewed_inputs(root,source,tests,exclude=()):
    """Bind only explicitly selected existing files, retaining their exact bytes."""
    from .typed_project_tool import path_for,exclusions,exact
    from .action_guards import snapshot_file
    if not isinstance(tests,list) or not tests or any(not isinstance(t,str) for t in tests):
        raise ValueError('Choose existing standalone test files')
    if len(set(tests))!=len(tests):raise ValueError('Duplicate test files')
    project_inputs(source,{t:None for t in tests})
    root=Path(root).resolve(strict=True);exclude=exclusions(exclude)
    records={};bodies={};total=0
    for name in (source,*sorted(tests)):
        p=path_for(root,name,exclude,{'.py'},exists=True)
        record=snapshot_file(p)
        raw=exact(p,record,2_000_000)
        total+=len(raw)
        if total>2_000_000:raise ValueError('Reviewed mutation input bytes exceed materialization bound')
        bodies[name]=raw.decode('utf-8')
        records[name]=record
    return records,bodies

def review_project(root,source,tests,exclude=()):
    import time
    from .typed_project_tool import exclusions
    root=Path(root).resolve(strict=True);exclude=exclusions(exclude)
    records,_=reviewed_inputs(root,source,tests,exclude)
    return {'schema':PROJECT_SCHEMA,'root':str(root),'source':source,'tests':sorted(tests),
            'exclude':exclude,'guards':records,'expires_at':int(time.time())+1800}

def execute_project(root,plan,*,invoke=None):
    """Use the capped private runtime; never run mutated code in the source folder."""
    import time
    from .typed_project_tool import exclusions
    from collections import Counter
    root=Path(root).resolve(strict=True)
    if (not isinstance(plan,dict) or set(plan)!={'schema','root','source','tests','exclude','guards','expires_at'}
            or plan['schema']!=PROJECT_SCHEMA or plan['root']!=str(root)
            or type(plan['expires_at']) is not int or not time.time()<plan['expires_at']<=time.time()+1800
            or exclusions(plan['exclude'])!=plan['exclude']):
        raise ValueError('Invalid or expired project mutation review')
    records,bodies=reviewed_inputs(root,plan['source'],plan['tests'],plan['exclude'])
    if records!=plan['guards']:raise ValueError('Reviewed project mutation input changed')
    if invoke is None:
        from .intelligence_runtime import invoke
    source=plan['source']
    result=invoke('--project-mutation',{'source':source,'source_text':bodies[source],
                 'tests':{name:bodies[name] for name in plan['tests']}},timeout=270)
    current,_=reviewed_inputs(root,source,plan['tests'],plan['exclude'])
    if current!=records:raise ValueError('Original project input changed during mutation run')
    if (not isinstance(result,dict) or result.get('backend')!='mutmut' or result.get('source')!=source
            or result.get('input_sha256')!={name:hashlib.sha256(body.encode('utf-8')).hexdigest() for name,body in bodies.items()}
            or result.get('disposable_inputs_unchanged') is not True or result.get('fixture_only') is not False
            or result.get('complete_project_verified') is not False):
        raise ValueError('Invalid project mutation receipt')
    mutants=result.get('mutants')
    if not isinstance(mutants,dict) or not mutants or any(not isinstance(k,str) or not isinstance(v,str) for k,v in mutants.items()):
        raise ValueError('Missing mutation identities')
    checked=parse_project_results('\n'.join(k+': '+v for k,v in mutants.items()),source[:-3])
    counts=dict(Counter(checked.values()))
    decided=counts.get('killed',0)+counts.get('survived',0)
    score=counts.get('killed',0)/decided if decided else None
    if (result.get('counts')!=counts or result.get('status')!=('observed' if decided else 'inconclusive')
            or result.get('mutation_score')!=score or result.get('all_mutants_decided') is not (decided==len(mutants))):
        raise ValueError('Inconsistent mutation outcomes')
    return dict(result,schema='janus-project-mutation-result-v1',original_inputs_unchanged=True)
