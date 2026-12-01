"""Local Z3 constraint evidence; no executable model-generated expressions."""
from importlib.metadata import version

def examine(tasks,requirements):
    """Find a feasible precedence assignment or an evidence-linked unsat core.

    tasks: exact known identifiers, requirements: (ID, earlier, later).
    The input is data, not Python or SMT-LIB. The solver cannot execute tools.
    """
    import z3
    if version('z3-solver')!='4.16.0.0':raise RuntimeError('Unverified Z3 version')
    if not isinstance(tasks,(list,tuple)) or not 1<=len(tasks)<=1000 or any(not isinstance(x,str) or not x for x in tasks) or len(set(tasks))!=len(tasks):
        raise ValueError('Unique exact task identifiers required')
    if not isinstance(requirements,(list,tuple)) or len(requirements)>10000:raise ValueError('Invalid requirement list')
    solver=z3.Solver()
    solver.set(timeout=5000)
    positions={name:z3.Int('task_'+str(i)) for i,name in enumerate(tasks)}
    for position in positions.values():solver.add(position>=0,position<len(tasks))
    labels={}
    for index,row in enumerate(requirements):
        if not isinstance(row,(list,tuple)) or len(row)!=3:raise ValueError('Invalid precedence row')
        ident,first,second=row
        if not isinstance(ident,str) or not ident or ident in labels.values() or first not in positions or second not in positions:
            raise ValueError('Unknown or repeated precedence requirement')
        name='requirement_'+str(index)
        solver.assert_and_track(positions[first]<positions[second],z3.Bool(name))
        labels[name]=ident
    status=solver.check()
    if status==z3.unsat:
        return {'status':'inconsistent','conflicting_requirements':sorted(labels[str(v)] for v in solver.unsat_core())}
    if status!=z3.sat:return {'status':'unknown'}
    model=solver.model()
    order=sorted(tasks,key=lambda task:(model.eval(positions[task]).as_long(),tasks.index(task)))
    return {'status':'consistent','feasible_order':order}
