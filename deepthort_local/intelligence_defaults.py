"""Propositional normal answer-set reasoning, with independent witness checks."""
from importlib.metadata import version

def validate(facts,rules,query):
    def atom(v):return isinstance(v,str) and bool(v) and v.isprintable()
    def atoms(v):return isinstance(v,list) and all(atom(x) for x in v) and len(set(v))==len(v)
    if not atoms(facts) or not atom(query) or not isinstance(rules,list):
        raise ValueError('Expected unique facts, rules and query')
    names=set(facts)|{query}
    for row in rules:
        if (not isinstance(row,dict) or set(row)!={'then','if','unless'}
                or (row['then'] is not None and not atom(row['then']))
                or not atoms(row['if']) or not atoms(row['unless'])):
            raise ValueError('Expected typed normal rule or null-head constraint')
        names.update(row['if']);names.update(row['unless'])
        if row['then'] is not None:names.add(row['then'])
    return names

def stable_witness(facts,rules,query,witness,positive):
    """Verify a normal stable model by least fixed point of its reduct."""
    known=validate(facts,rules,query)
    if not isinstance(witness,list) or any(not isinstance(a,str) or a not in known for a in witness) or len(set(witness))!=len(witness):
        return False
    model=set(witness)
    if (query in model)!=positive:return False
    reduct=[r for r in rules if not model.intersection(r['unless'])]
    closure=set(facts)
    while True:
        expanded=closure|{r['then'] for r in reduct if r['then'] is not None and set(r['if'])<=closure}
        if expanded==closure:break
        closure=expanded
    if closure!=model:return False
    return not any(r['then'] is None and set(r['if'])<=closure for r in reduct)

def solve(facts,rules,query):
    """Run two constrained local solver searches, no executable input strings."""
    import clingo
    if any(version(k)!=v for k,v in {'clingo':'5.8.2','cffi':'1.17.1','pycparser':'2.22'}.items()):
        raise RuntimeError('Unexpected answer-set dependency version')
    names=validate(facts,rules,query)
    symbols={name:'p'+str(i) for i,name in enumerate(sorted(names))}
    original={v:k for k,v in symbols.items()}
    lines=[symbols[a]+'.' for a in facts]
    for r in rules:
        body=[symbols[a] for a in r['if']]+['not '+symbols[a] for a in r['unless']]
        head=symbols[r['then']] if r['then'] is not None else ''
        lines.append(head+(' :- '+', '.join(body) if body else ('' if head else ':-'))+'.')
    program='\n'.join(lines)
    def search(positive):
        control=clingo.Control(['--models=1','--parallel-mode=1','--warn=none'])
        constraint=':- '+('not ' if positive else '')+symbols[query]+'.'
        control.add('base',[],program+'\n'+constraint)
        control.ground([('base',[])])
        found=[]
        def witness(model):
            found.append(sorted(original[str(s)] for s in model.symbols(atoms=True)))
        result=control.solve(on_model=witness)
        if result.satisfiable and len(found)==1:
            if not stable_witness(facts,rules,query,found[0],positive):
                raise RuntimeError('Stable model witness failed verification')
            return found[0]
        if result.unsatisfiable and not found:return None
        raise RuntimeError('Answer-set search incomplete')
    return {'with_query':search(True),'without_query':search(False)}

def checked_result(facts,rules,query,result):
    validate(facts,rules,query)
    if not isinstance(result,dict) or set(result)!={'with_query','without_query'}:
        raise ValueError('Invalid answer-set result')
    for key,positive in [('with_query',True),('without_query',False)]:
        if result[key] is not None and not stable_witness(facts,rules,query,result[key],positive):
            raise ValueError('Invalid stable-model witness')
    yes=result['with_query'] is not None
    no=result['without_query'] is not None
    status='contingent' if yes and no else 'necessary_in_solver_models' if yes else 'absent_in_solver_models' if no else 'solver_reports_no_stable_model'
    return {'status':status,'query':query,'witnesses':result,
            'witnesses_independently_verified':True,'absence_independently_proven':False,
            'claims_verified':False,'authority':False}
