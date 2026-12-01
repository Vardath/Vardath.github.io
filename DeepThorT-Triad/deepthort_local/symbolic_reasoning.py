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


def cycle_evidence(graph,*,root=None,run=None):
    """Ask the installed private-runtime Z3 solver only after a detected cycle."""
    import json
    import subprocess
    from .triad_profiles import ROOT,runtime_path
    from .intelligence_plugins import installed
    from pathlib import Path
    root=Path(root or ROOT)
    if not installed(root) or len(graph)>1000:return ''
    edges=[(f'R{i}',before,after) for i,(before,after) in enumerate(
        (before,after) for after,dependencies in graph.items() for before in dependencies)]
    if not edges or len(edges)>10000:return ''
    try:
        # The desktop is already running under the shared root cap. Verify it
        # before starting the private interpreter; no global Python dependency.
        if run is None:
            from .triad_job import verify_root_cap
            verify_root_cap()
            run=subprocess.run
        result=run([str(runtime_path(root)),'-I',str(root/'intelligence_library_probe.py'),'--symbolic'],
            input=json.dumps({'tasks':list(graph),'requirements':edges}),text=True,
            capture_output=True,cwd=root,timeout=15,check=True)
        value=json.loads(result.stdout)
        labels=value.get('conflicting_requirements')
        mapping={r:(before,after) for r,before,after in edges}
        if value.get('status')!='inconsistent' or not isinstance(labels,list) or not labels or any(x not in mapping for x in labels):return ''
        if len(set(labels))!=len(labels):return ''
        # Verify the returned subset really is cyclic before exposing it as
        # evidence. Z3's unsat core cannot make a valid graph fail.
        nodes={x for label in labels for x in mapping[label]}
        outgoing={x:[] for x in nodes};indegree={x:0 for x in nodes}
        for label in labels:
            before,after=mapping[label];outgoing[before].append(after);indegree[after]+=1
        ready=[x for x in nodes if not indegree[x]];count=0
        while ready:
            node=ready.pop();count+=1
            for after in outgoing[node]:
                indegree[after]-=1
                if indegree[after]==0:ready.append(after)
        if count==len(nodes):return ''
        return ' Z3 identified contradictory declared precedence: '+json.dumps(
            [{'before':mapping[label][0],'after':mapping[label][1]} for label in sorted(labels)],ensure_ascii=False)+'.'
    except (OSError,RuntimeError,ValueError,TypeError,KeyError,subprocess.SubprocessError):
        return ''
