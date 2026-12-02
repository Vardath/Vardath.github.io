"""Prepared fixed planning and restricted counterexample fixtures.

No execution of project or model-authored code. Use existing native operations
and existing independent host verification, not a replacement planning system.
"""
def paths(*names):
    return tuple('deepthort_local/'+name+'.py' for name in names)

PROFILES={
    '--action-plan':(('pyperplan','wheel'),paths('intelligence_planning','intelligence_plan_validation','intelligence_relational','intelligence_unification')),
    '--predicate-counterexample':(('hypothesis',),paths('intelligence_counterexamples','self_regression')),
    '--symbolic-counterexample':(('crosshair-tool','z3-solver'),paths('intelligence_symbolic_counterexamples','intelligence_counterexamples','self_regression')),
}

WEAK="def _cross_allowed(row):\n    return row.get('mode')=='draft_plan' and row.get('project')=='example'"
FIXED="def _cross_allowed(row):\n    return bool(row.get('project')) and row.get('mode')=='draft_plan' and row.get('project')!='(general)'"

def require(condition):
    if not condition:raise RuntimeError('Independent planning/test fixture disagrees with expected result')

def planning():
    from .intelligence_planning import solve,checked_result
    spec={'facts':['raw','built','tested'],'initial':['raw'],'goal':['tested'],
          'actions':[{'name':'build','requires':['raw'],'adds':['built'],'removes':['raw']},
                     {'name':'test','requires':['built'],'adds':['tested'],'removes':[]}]}
    result=solve(**spec)
    require(result['plan']==['build','test'] and result['minimum_steps']==2)
    require(checked_result(**spec,result=result)['status']=='goal_reached')
    # Unified Planning is an optional second validator in existing solve;
    # a missing validator must not make the independent planner unavailable.
    require(result['unified_planning_validation'] in ('verified','unavailable'))
    require(solve(**dict(spec,actions=[]))['plan'] is None)
    require(solve(**dict(spec,goal=['raw']))['plan']==[])

def counterexamples(solve):
    from .intelligence_counterexamples import checked
    result=checked(WEAK,solve(WEAK))
    require(result['status']=='counterexample_found' and result['witness']['passed'] is False
            and result['exhaustive'] is False)
    require(checked(FIXED,solve(FIXED))=={'status':'no_counterexample_found','witness':None,'exhaustive':False})

def property_search():
    from .intelligence_counterexamples import solve
    counterexamples(solve)

def symbolic_search():
    from .intelligence_symbolic_counterexamples import solve
    from .intelligence_counterexamples import checked
    counterexamples(solve)
    weak="def _cross_allowed(row):\n    if row.get('mode')=='draft_plan':\n        return row.get('project')=='example'\n    return False"
    fixed="def _cross_allowed(row):\n    if row.get('mode')!='draft_plan':\n        return False\n    if not row.get('project'):\n        return False\n    return row.get('project')!='(general)'"
    result=checked(weak,solve(weak))
    require(result['status']=='counterexample_found' and not result['witness']['passed'])
    require(checked(fixed,solve(fixed))=={'status':'no_counterexample_found','witness':None,'exhaustive':False})

def run_fixture(mode):
    handlers=dict(zip(PROFILES,(planning,property_search,symbolic_search)))
    if mode not in handlers:raise ValueError('Unknown prepared planning/test profile')
    handlers[mode]()
    return {'mode':mode,'status':'passed','fixture_only':True}
