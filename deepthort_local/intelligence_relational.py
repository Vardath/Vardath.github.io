"""Finite relational joins using miniKanren; exact host-side set comparison."""
from importlib.metadata import version
from .intelligence_unification import variable

def literal(value):
    return isinstance(value,str) and bool(value) and value.isprintable()

def validate(relations,goals,select):
    if not isinstance(relations,dict) or not relations or not isinstance(goals,list) or not goals:
        raise ValueError('Expected named finite relations and conjunctive goals')
    arities={}
    for name,rows in relations.items():
        if not literal(name) or not isinstance(rows,list):
            raise ValueError('Invalid relation')
        arity=None
        for row in rows:
            if not isinstance(row,list) or not row or any(not literal(v) for v in row):
                raise ValueError('Expected nonempty literal fact tuples')
            if arity is None:arity=len(row)
            if len(row)!=arity:raise ValueError('Inconsistent relation arity')
        arities[name]=arity
    variables=set()
    for goal in goals:
        if not isinstance(goal,dict) or set(goal)!={'relation','terms'} or not literal(goal['relation']) or goal['relation'] not in relations:
            raise ValueError('Unknown relation or invalid goal')
        terms=goal['terms'];arity=arities[goal['relation']]
        if not isinstance(terms,list) or not terms or (arity is not None and len(terms)!=arity):
            raise ValueError('Invalid goal arity')
        if arity is None:arities[goal['relation']]=len(terms)
        for term in terms:
            if variable(term):variables.add(term['var'])
            elif not literal(term):raise ValueError('Invalid goal term')
    if (not isinstance(select,list) or not select or any(not literal(v) or v not in variables for v in select)
            or len(set(select))!=len(select)):
        raise ValueError('Select unique bound variable names')
    return variables

def expected(relations,goals,select):
    """Independent finite natural join, including repeated variables."""
    validate(relations,goals,select)
    bindings=[{}]
    for goal in goals:
        next_bindings=[]
        seen=set()
        for bound in bindings:
            for row in relations[goal['relation']]:
                candidate=dict(bound)
                for term,value in zip(goal['terms'],row):
                    if variable(term):
                        name=term['var']
                        if name in candidate and candidate[name]!=value:break
                        candidate[name]=value
                    elif term!=value:break
                else:
                    identity=tuple(sorted(candidate.items()))
                    if identity not in seen:
                        seen.add(identity);next_bindings.append(candidate)
        bindings=next_bindings
    return {'columns':select,'rows':[list(r) for r in sorted({tuple(b[v] for v in select) for b in bindings})]}

def solve(relations,goals,select):
    from kanren import Relation,facts,run,var
    pins={'miniKanren':'1.0.5','cons':'0.4.7','etuples':'0.3.10','logical-unification':'0.4.7',
          'multipledispatch':'1.0.0','toolz':'1.0.0','typing-extensions':'4.15.0'}
    if any(version(k)!=v for k,v in pins.items()):
        raise RuntimeError('Unexpected relational dependency version')
    names=validate(relations,goals,select)
    if any(not relations[g['relation']] for g in goals):return {'columns':select,'rows':[]}
    variables={name:var(name) for name in names}
    tables={name:Relation() for name in relations}
    for name,rows in relations.items():
        if rows:facts(tables[name],*(tuple(row) for row in rows))
    queries=[tables[g['relation']](*(variables[t['var']] if variable(t) else t for t in g['terms'])) for g in goals]
    rows=run(0,tuple(variables[n] for n in select),*queries)
    if any(not isinstance(row,tuple) or len(row)!=len(select) or any(not literal(v) for v in row) for row in rows):
        raise RuntimeError('Unexpected unresolved relational answer')
    return {'columns':select,'rows':[list(row) for row in sorted(set(rows))]}
