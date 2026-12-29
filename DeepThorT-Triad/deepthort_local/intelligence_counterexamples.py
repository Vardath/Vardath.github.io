"""Property search for the existing restricted cross-project predicate.

Never execute candidate source as Python. The same restricted interpreter
and independent host-owned predicate oracle evaluate generated rows.
"""
from importlib.metadata import version

def witness(source,row):
    from .self_regression import expression,evaluate
    if not isinstance(row,dict) or set(row)-{'mode','project'} or any(v is not None and not isinstance(v,str) for v in row.values()):
        raise ValueError('Invalid generated fixture')
    expected=bool(row.get('project')) and row.get('mode')=='draft_plan' and row.get('project')!='(general)'
    try:
        actual=evaluate(expression(source),row)
        passed=type(actual) is bool and actual==expected
        return {'row':row,'expected':expected,'passed':passed,'raised_key_error':False}
    except KeyError:
        return {'row':row,'expected':expected,'passed':False,'raised_key_error':True}

def solve(source):
    from .self_regression import expression
    expression(source)
    if version('hypothesis')!='6.151.2':raise RuntimeError('Unexpected Hypothesis version')
    from hypothesis import find,settings,strategies as st
    from hypothesis.errors import NoSuchExample
    text=st.one_of(st.none(),st.sampled_from(['draft_plan','chat','(general)','','example','other']),st.text())
    rows=st.fixed_dictionaries({},optional={'mode':text,'project':text})
    try:
        row=find(rows,lambda r:not witness(source,r)['passed'],
                 settings=settings(max_examples=200,derandomize=True,database=None,deadline=None))
    except NoSuchExample:
        return {'status':'no_counterexample_found','witness':None}
    return {'status':'counterexample_found','witness':witness(source,row)}

def checked(source,result):
    if not isinstance(result,dict) or set(result)!={'status','witness'}:
        raise ValueError('Invalid property search receipt')
    if result['status']=='no_counterexample_found' and result['witness'] is None:
        return dict(result,exhaustive=False)
    if result['status']=='counterexample_found' and isinstance(result['witness'],dict):
        observed=witness(source,result['witness'].get('row'))
        if observed==result['witness'] and not observed['passed']:
            return dict(result,exhaustive=False)
    raise ValueError('Counterexample failed independent replay')

def search(source):
    from .intelligence_runtime import invoke
    try:
        return checked(source,invoke('--predicate-counterexample',{'source':source}))
    except (ValueError,OSError,RuntimeError,TypeError,KeyError):
        # Preserve prior fixed-fixture functionality if optional library is absent.
        return {'status':'unavailable','witness':None,'exhaustive':False}
