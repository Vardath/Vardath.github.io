"""Prepared mutation-test fixture and explicit evidence checks.

No arbitrary source execution, repository edits or automatic mutation runs.
The initial native fixture uses only a host-owned disposable project.
"""
from pathlib import Path
import hashlib
import re

VERSION='3.9.0'
SOURCE='def increment(value):\n    return value + 1\n'
STRONG_TEST='from sample import increment\n\ndef test_increment():\n    assert increment(2) == 3\n'
WEAK_TEST='from sample import increment\n\ndef test_increment():\n    assert increment(2) is not None\n'
CONFIG='[tool.mutmut]\npaths_to_mutate = ["sample.py"]\nprocess_isolation = "spawn"\nuse_setproctitle = false\n'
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
