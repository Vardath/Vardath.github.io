"""Optional observation of the existing isolated Python regression command.

No new test execution authority; this instruments the same selected unittest
module once. Diagnostic coverage does not replace passing test evidence.
"""
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import re
import sys
import unittest

MARKER='DEEPTHOR_COVERAGE_V1 '
PIN='7.16.2'

def baseline(root):
    root=Path(root).resolve()
    scope=root/'deepthort_local'
    return {p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(scope.rglob('*.py')) if p.is_file() and not p.is_symlink()
            and p.resolve().is_relative_to(scope.resolve())}

def collector(root):
    if version('coverage')!=PIN:raise RuntimeError('Unexpected coverage version')
    from coverage import Coverage
    return Coverage(branch=True,source=[str(Path(root).resolve()/'deepthort_local')],
                    config_file=False,data_file=None)

def observation(cov,root,before):
    root=Path(root).resolve()
    if baseline(root)!=before:return {'status':'stale_source','files':[]}
    files=[]
    for name in sorted(cov.get_data().measured_files()):
        path=Path(name).resolve()
        if not path.is_relative_to(root):continue
        rel=path.relative_to(root).as_posix()
        if rel not in before:continue
        _,statements,excluded,missing,_=cov.analysis2(str(path))
        stats=cov.branch_stats(str(path))
        files.append({'path':rel,'sha256':before[rel],
                      'statements':len(statements),'missing_lines':sorted(missing),
                      'branches':sum(total for total,taken in stats.values()),
                      'branches_taken':sum(taken for total,taken in stats.values())})
    return {'status':'observed' if files else 'no_observations','files':files}

def checked_receipt(result,root,before):
    if not isinstance(result,dict) or set(result)!={'status','files'} or result['status'] not in (
            'observed','no_observations','unavailable','stale_source','incomplete'):
        raise ValueError('Invalid coverage receipt')
    rows=result['files']
    if not isinstance(rows,list) or (result['status']=='observed')!=bool(rows):
        raise ValueError('Invalid coverage rows')
    seen=set()
    for row in rows:
        if not isinstance(row,dict) or set(row)!={'path','sha256','statements','missing_lines','branches','branches_taken'}:
            raise ValueError('Invalid coverage file')
        rel=row['path']
        if not isinstance(rel,str) or rel not in before or rel in seen or row['sha256']!=before[rel]:
            raise ValueError('Coverage outside source baseline')
        for key in ('statements','branches','branches_taken'):
            if type(row[key]) is not int or row[key]<0:raise ValueError('Invalid coverage count')
        if row['branches_taken']>row['branches']:raise ValueError('Invalid branch count')
        missing=row['missing_lines']
        if not isinstance(missing,list) or any(type(x) is not int or x<1 for x in missing) or missing!=sorted(set(missing)) or len(missing)>row['statements']:
            raise ValueError('Invalid missing lines')
        path=Path(root).resolve()/rel
        if any(x>len(path.read_bytes().splitlines()) for x in missing):raise ValueError('Missing line outside source')
        seen.add(rel)
    if baseline(root)!=before:return {'status':'stale_source','files':[]}
    return result

def read_result(output,root,before,*,timed_out=False):
    if timed_out:return {'status':'incomplete','files':[]}
    markers=[line[len(MARKER):] for line in output.splitlines() if line.startswith(MARKER)]
    if len(markers)!=1:return {'status':'incomplete','files':[]}
    try:return checked_receipt(json.loads(markers[0]),root,before)
    except (ValueError,OSError,TypeError,KeyError):return {'status':'incomplete','files':[]}

def main():
    root=Path(__file__).resolve().parents[1]
    if len(sys.argv)!=2 or not re.fullmatch(r'tests\.test_[A-Za-z0-9_]+',sys.argv[1]):
        raise SystemExit('Expected existing unittest module')
    module=sys.argv[1]
    before=baseline(root)
    cov=None
    try:
        cov=collector(root)
        cov.start()
    except Exception:
        cov=None
    # This is the original unittest module selection, not a second execution.
    try:
        run=unittest.main(module=None,argv=['unittest','-q',module],exit=False)
        return 0 if run.result.wasSuccessful() else 1
    finally:
        if cov is None:report={'status':'unavailable','files':[]}
        else:
            try:
                cov.stop()
                report=observation(cov,root,before)
            except Exception:report={'status':'incomplete','files':[]}
        print(MARKER+json.dumps(report,ensure_ascii=True,sort_keys=True),flush=True)

if __name__=='__main__':sys.exit(main())
