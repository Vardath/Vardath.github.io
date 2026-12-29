"""Typed Boolean constraints; local PySAT and independent Z3 comparison."""
from importlib.metadata import version

def validate(variables,clauses,query):
    if not isinstance(variables,list) or not variables or any(not isinstance(v,str) or not v or not v.isprintable() for v in variables) or len(set(variables))!=len(variables):
        raise ValueError('Expected unique named Boolean variables')
    if not isinstance(query,str) or query not in variables or not isinstance(clauses,list):
        raise ValueError('Expected clauses and a known query')
    known=set(variables)
    for clause in clauses:
        if not isinstance(clause,list):raise ValueError('Expected clause list')
        for literal in clause:
            if (not isinstance(literal,dict) or set(literal)!={'atom','negated'} or
                not isinstance(literal['atom'],str) or literal['atom'] not in known or type(literal['negated']) is not bool):
                raise ValueError('Invalid typed Boolean literal')

def satisfies(variables,clauses,query,model,positive):
    validate(variables,clauses,query)
    return (isinstance(model,dict) and set(model)==set(variables)
            and all(type(v) is bool for v in model.values()) and model[query] is positive
            and all(any(model[literal['atom']] != literal['negated'] for literal in clause) for clause in clauses))

def solve(variables,clauses,query):
    from pysat.solvers import Minisat22
    import z3
    if any(version(name)!=pin for name,pin in {'python-sat':'1.8.dev30','six':'1.17.0','z3-solver':'4.16.0.0'}.items()):
        raise RuntimeError('Unexpected Boolean solver dependency version')
    validate(variables,clauses,query)
    ids={name:i+1 for i,name in enumerate(variables)}
    encoded=[[(-1 if lit['negated'] else 1)*ids[lit['atom']] for lit in clause] for clause in clauses]
    symbols={name:z3.Bool('v'+str(i)) for name,i in ids.items()}
    independent=z3.Solver()
    for clause in clauses:
        independent.add(z3.Or(*[z3.Not(symbols[lit['atom']]) if lit['negated'] else symbols[lit['atom']] for lit in clause]))
    answers={}
    # Declare otherwise unconstrained variables via tautologies. This ensures
    # the solver returns a complete assignment even for an empty conjunction.
    with Minisat22(bootstrap_with=encoded+[[i,-i] for i in ids.values()]) as solver:
        for key,positive in [('with_query',True),('without_query',False)]:
            signed=ids[query] if positive else -ids[query]
            found=solver.solve(assumptions=[signed])
            other=independent.check(symbols[query] if positive else z3.Not(symbols[query]))
            if other not in (z3.sat,z3.unsat) or type(found) is not bool or found!=(other==z3.sat):
                raise RuntimeError('Boolean solvers disagree or did not complete')
            if not found:answers[key]=None;continue
            raw=solver.get_model()
            if not isinstance(raw,list):raise RuntimeError('Missing SAT witness')
            truth=set(raw)
            model={}
            for name,i in ids.items():
                if (i in truth)==(-i in truth):raise RuntimeError('Incomplete SAT witness')
                model[name]=i in truth
            if not satisfies(variables,clauses,query,model,positive):
                raise RuntimeError('SAT witness failed direct evaluation')
            answers[key]=model
    return {'witnesses':answers,'cross_checked_with_z3':True}

def checked_result(variables,clauses,query,result):
    validate(variables,clauses,query)
    if (not isinstance(result,dict) or set(result)!={'witnesses','cross_checked_with_z3'}
            or result['cross_checked_with_z3'] is not True or not isinstance(result['witnesses'],dict)
            or set(result['witnesses'])!={'with_query','without_query'}):
        raise ValueError('Invalid solver result')
    witnesses=result['witnesses']
    for key,positive in [('with_query',True),('without_query',False)]:
        if witnesses[key] is not None and not satisfies(variables,clauses,query,witnesses[key],positive):
            raise ValueError('Invalid Boolean witness')
    yes=witnesses['with_query'] is not None;no=witnesses['without_query'] is not None
    status='contingent' if yes and no else 'entailed' if yes else 'negation_entailed' if no else 'inconsistent'
    return {'status':status,'query':query,'witnesses':witnesses,
            'witnesses_independently_checked':True,'cross_checked_with_z3':True,
            'formal_unsat_certificate_verified':False,'claims_verified':False,'authority':False}
