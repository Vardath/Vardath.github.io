"""Independent local validation of finite typed action plans using Unified Planning."""
from importlib.metadata import version

def validate_plan(facts,initial,goal,actions,plan):
    from .intelligence_planning import validate
    operators=validate(facts,initial,goal,actions)
    if not isinstance(plan,list) or any(not isinstance(n,str) or n not in operators for n in plan):
        raise ValueError('Unknown action in candidate plan')
    if (version('unified-planning'),version('ConfigSpace'),version('more-itertools'))!=('1.3.0','1.2.2','10.8.0'):
        raise RuntimeError('Unexpected plan validator dependency')
    from unified_planning.environment import Environment
    from unified_planning.model import Problem,Fluent,InstantaneousAction
    from unified_planning.plans import SequentialPlan,ActionInstance
    from unified_planning.engines.plan_validator import SequentialPlanValidator
    from unified_planning.engines.results import ValidationResultStatus
    # New isolated environment and generated identifiers avoid collisions
    # with user fact/action names. No external planners or execution.
    env=Environment()
    problem=Problem('triad_plan',environment=env)
    boolean=env.type_manager.BoolType()
    symbols={name:Fluent('fact_'+str(i),boolean,environment=env) for i,name in enumerate(sorted(facts))}
    for name,fluent in symbols.items():
        problem.add_fluent(fluent,default_initial_value=False)
        if name in initial:problem.set_initial_value(fluent,True)
    for name in sorted(goal):problem.add_goal(symbols[name])
    compiled={}
    for i,(name,(pre,add,remove)) in enumerate(sorted(operators.items())):
        action=InstantaneousAction('action_'+str(i),_env=env)
        for fact in sorted(pre):action.add_precondition(symbols[fact])
        for fact in sorted(add):action.add_effect(symbols[fact],True)
        for fact in sorted(remove):action.add_effect(symbols[fact],False)
        problem.add_action(action)
        compiled[name]=action
    candidate=SequentialPlan([ActionInstance(compiled[n]) for n in plan],environment=env)
    with SequentialPlanValidator() as validator:
        result=validator.validate(problem,candidate)
    if result.status==ValidationResultStatus.VALID:return 'verified'
    if result.status==ValidationResultStatus.INVALID:return 'disagreement'
    return 'unavailable'

def observe(facts,initial,goal,actions,plan):
    if plan is None:return 'not_applicable'
    try:
        return validate_plan(facts,initial,goal,actions,plan)
    except (ImportError,OSError,RuntimeError,ValueError,TypeError,KeyError):
        return 'unavailable'
