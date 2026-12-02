"""Finite STRIPS action planning over supplied facts, not execution authority."""
from collections import deque
from importlib.metadata import version
from .intelligence_relational import literal

def validate(facts,initial,goal,actions):
    def names(items):
        if not isinstance(items,list) or any(not literal(v) for v in items) or len(set(items))!=len(items):
            raise ValueError('Expected distinct literal fact names')
        return set(items)
    domain=names(facts)
    if not domain or not names(initial)<=domain or not names(goal)<=domain:
        raise ValueError('Initial and goal facts must be declared')
    if not isinstance(actions,list):raise ValueError('Expected action list')
    operators={}
    for a in actions:
        if not isinstance(a,dict) or set(a)!={'name','requires','adds','removes'} or not literal(a['name']) or a['name'] in operators:
            raise ValueError('Expected uniquely named typed actions')
        pre,add,delete=(names(a[k]) for k in ('requires','adds','removes'))
        if not (pre|add|delete)<=domain or add&delete:
            raise ValueError('Action effects and prerequisites must be declared and consistent')
        operators[a['name']]=(pre,add,delete)
    return operators

def unique_additive_plan(initial,goal,operators):
    """Exact linear-style closure for one producer per fact, no deletions.

    Every missing prerequisite has exactly one mandatory producer. Replaying
    that backward closure in dependency order proves minimum action count;
    cycles or missing producers prove infeasibility within this domain.
    """
    producers={}
    for name,(pre,add,delete) in operators.items():
        if delete or len(add)!=1:return False,None
        fact=next(iter(add))
        if fact in producers:return False,None
        producers[fact]=name
    known=set(initial);required=set();pending=list(set(goal)-known)
    while pending:
        fact=pending.pop()
        if fact in known:continue
        name=producers.get(fact)
        if name is None:return True,None
        if name in required:continue
        required.add(name)
        pending.extend(operators[name][0]-known)
    plan=[]
    while required:
        ready=sorted(name for name in required if operators[name][0]<=known)
        if not ready:return True,None
        for name in ready:
            known.update(operators[name][1]);required.remove(name);plan.append(name)
    return True,plan

def distance(initial,goal,operators):
    """Independent shortest distance, including finite exhaustion."""
    supported,plan=unique_additive_plan(initial,goal,operators)
    if supported:return None if plan is None else len(plan)
    first=frozenset(initial); target=set(goal)
    queue=deque([(first,0)]); seen={first}
    while queue:
        state,steps=queue.popleft()
        if target<=state:return steps
        for pre,add,delete in operators.values():
            if pre<=state:
                nxt=(state-delete)|add
                if nxt not in seen:
                    seen.add(nxt);queue.append((nxt,steps+1))
    return None

def replay(initial,goal,operators,plan):
    state=set(initial)
    for name in plan:
        if not isinstance(name,str) or name not in operators:
            raise ValueError('Unknown planned action')
        pre,add,delete=operators[name]
        if not pre<=state:raise ValueError('Unsatisfied action prerequisite')
        state=(state-delete)|add
    if not set(goal)<=state:raise ValueError('Plan does not achieve supplied goal')
    return sorted(state)

def solve(facts,initial,goal,actions):
    operators=validate(facts,initial,goal,actions)
    if version('pyperplan')!='2.1':raise RuntimeError('Unexpected planner version')
    from pyperplan.task import Task,Operator
    from pyperplan.search import breadth_first_search
    task=Task('reviewed',set(facts),frozenset(initial),frozenset(goal),
              [Operator(name,pre,add,delete) for name,(pre,add,delete) in operators.items()])
    supported,reference=unique_additive_plan(initial,goal,operators)
    if supported:
        from pyperplan.search import greedy_best_first_search
        from pyperplan.heuristics.relaxation import hFFHeuristic
        candidate=greedy_best_first_search(task,hFFHeuristic(task))
    else:candidate=breadth_first_search(task)
    plan=None if candidate is None else [op.name for op in candidate]
    expected=distance(initial,goal,operators)
    if (plan is None and expected is not None) or (plan is not None and len(plan)!=expected):
        raise ValueError('Planner disagrees with independent shortest distance')
    final=None if plan is None else replay(initial,goal,operators,plan)
    from .intelligence_plan_validation import observe
    validation=observe(facts,initial,goal,actions,plan)
    if validation=='disagreement':raise ValueError('Unified Planning disagrees with plan replay')
    return {'plan':plan,'final_facts':final,'minimum_steps':expected,'independent_distance_checked':True,
            'unified_planning_validation':validation}

def checked_result(facts,initial,goal,actions,result):
    operators=validate(facts,initial,goal,actions)
    required={'plan','final_facts','minimum_steps','independent_distance_checked'}
    if (not isinstance(result,dict) or not required<=set(result) or set(result)-required-{'unified_planning_validation'}
            or result['independent_distance_checked'] is not True):
        raise ValueError('Missing independent planning evidence')
    plan=result['plan']
    validation=result.get('unified_planning_validation','not_reported')
    supported,reference=unique_additive_plan(initial,goal,operators)
    if supported and ((reference is None)!=(plan is None) or
                      (reference is not None and result['minimum_steps']!=len(reference))):
        raise ValueError('Planner disagrees with exact prerequisite closure')
    allowed=('not_applicable','not_reported') if plan is None else ('verified','unavailable','not_reported')
    if validation not in allowed:raise ValueError('Invalid or disagreeing plan validation evidence')
    if plan is None:
        if result['minimum_steps'] is not None or result['final_facts'] is not None:
            raise ValueError('Inconsistent infeasibility evidence')
        status='no_plan_in_supplied_domain'
    else:
        if not isinstance(plan,list) or type(result['minimum_steps']) is not int or result['minimum_steps']!=len(plan):
            raise ValueError('Invalid minimum plan evidence')
        if result['final_facts']!=replay(initial,goal,operators,plan):
            raise ValueError('Final state disagrees with independent replay')
        status='goal_reached'
    return dict(result,status=status,authority=False,claims_verified=False)
