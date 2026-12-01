"""Finite positive recursive Datalog, without raw program input.

Both engines execute within the existing capped intelligence subprocess.
Independent least-fixed-point evaluation checks completeness, not truth.
"""
from importlib.metadata import version
from .intelligence_relational import literal
from .intelligence_unification import variable

def validate(relations,rules,query):
    """Relations explicitly declare arity, including initially empty tables."""
    if not isinstance(relations,dict) or not relations or not isinstance(rules,list):
        raise ValueError('Expected declared relations and positive rules')
    if not isinstance(query,str) or query not in relations:
        raise ValueError('Unknown query relation')
    constants=set()
    for name,table in relations.items():
        if (not literal(name) or not isinstance(table,dict) or set(table)!={'arity','facts'}
                or type(table['arity']) is not int or table['arity']<1 or not isinstance(table['facts'],list)):
            raise ValueError('Expected relation arity and finite facts')
        for row in table['facts']:
            if not isinstance(row,list) or len(row)!=table['arity'] or any(not literal(v) for v in row):
                raise ValueError('Invalid fact tuple')
            constants.update(row)
    def atom(item):
        if (not isinstance(item,dict) or set(item)!={'relation','terms'}
                or not isinstance(item['relation'],str) or item['relation'] not in relations
                or not isinstance(item['terms'],list) or len(item['terms'])!=relations[item['relation']]['arity']):
            raise ValueError('Invalid rule atom')
        variables=set()
        for term in item['terms']:
            if variable(term):variables.add(term['var'])
            elif literal(term):constants.add(term)
            else:raise ValueError('Expected literal or explicit variable')
        return variables
    for rule in rules:
        if not isinstance(rule,dict) or set(rule)!={'head','body'} or not isinstance(rule['body'],list) or not rule['body']:
            raise ValueError('Expected nonempty positive body and one head')
        body=set()
        for item in rule['body']:body.update(atom(item))
        if not atom(rule['head'])<=body:
            raise ValueError('Every head variable must be bound in the positive body')
    return constants

def expected(relations,rules,query):
    """Independent monotonic closure over finite tuples, no external library."""
    validate(relations,rules,query)
    tables={name:{tuple(row) for row in table['facts']} for name,table in relations.items()}
    while True:
        additions={name:set() for name in tables}
        for rule in rules:
            bindings=[{}]
            for item in rule['body']:
                candidates={}
                for binding in bindings:
                    for row in tables[item['relation']]:
                        new=dict(binding)
                        for term,value in zip(item['terms'],row):
                            if variable(term):
                                name=term['var']
                                if name in new and new[name]!=value:break
                                new[name]=value
                            elif term!=value:break
                        else:candidates[tuple(sorted(new.items()))]=new
                bindings=list(candidates.values())
            head=rule['head']
            for binding in bindings:
                additions[head['relation']].add(tuple(binding[t['var']] if variable(t) else t for t in head['terms']))
        changed=False
        for name in tables:
            new=additions[name]-tables[name]
            if new:tables[name].update(new);changed=True
        if not changed:break
    return {'rows':[list(row) for row in sorted(tables[query])]}

def solve(relations,rules,query):
    from pyDatalog import pyDatalog
    if version('pyDatalog')!='0.22.5':raise RuntimeError('Unexpected Datalog version')
    constants=validate(relations,rules,query)
    predicates={name:'rel'+str(i) for i,name in enumerate(sorted(relations))}
    encoded={value:'c'+str(i) for i,value in enumerate(sorted(constants))}
    decoded={v:k for k,v in encoded.items()}
    def atom(item,names):
        def term(t):
            if variable(t):
                name=t['var']
                if name not in names:names[name]='V'+str(len(names))
                return names[name]
            return repr(encoded[t])
        return predicates[item['relation']]+'('+','.join(term(t) for t in item['terms'])+')'
    # Never pass original names or literal strings into the parser. Each
    # declared relation has a permanently false defining rule so an empty
    # relation can be queried even when there are no extensional facts.
    lines=[]
    for name,table in relations.items():
        variables=['Q'+str(i) for i in range(table['arity'])]
        body=['marker('+v+')' for v in variables]+["marker('impossible')"]
        lines.append(predicates[name]+'('+','.join(variables)+') <= ('+' & '.join(body)+')')
    for rule in rules:
        names={}
        head=atom(rule['head'],names)
        body=[atom(item,names) for item in rule['body']]
        lines.append(head+' <= ('+' & '.join(body)+')')
    pyDatalog.clear()
    try:
        pyDatalog.assert_fact('marker','sentinel')
        for name,table in relations.items():
            for row in table['facts']:pyDatalog.assert_fact(predicates[name],*(encoded[v] for v in row))
        pyDatalog.load('\n'.join(lines))
        terms=','.join('R'+str(i) for i in range(relations[query]['arity']))
        answer=pyDatalog.ask(predicates[query]+'('+terms+')')
        actual={'rows':[] if answer is None else [list(row) for row in sorted({tuple(decoded[v] for v in row) for row in answer.answers})]}
        if actual!=expected(relations,rules,query):raise RuntimeError('Datalog fixed-point disagreement')
        return {'rows':actual['rows'],'independent_closure_checked':True}
    finally:
        pyDatalog.clear()

def checked_result(relations,rules,query,result):
    constants=validate(relations,rules,query)
    if (not isinstance(result,dict) or set(result)!={'rows','independent_closure_checked'}
            or result['independent_closure_checked'] is not True or not isinstance(result['rows'],list)):
        raise ValueError('Missing independently checked Datalog result')
    rows=result['rows']
    if any(not isinstance(row,list) or len(row)!=relations[query]['arity']
           or any(not isinstance(v,str) or v not in constants for v in row) for row in rows):
        raise ValueError('Invalid derived tuple')
    if rows!=[list(row) for row in sorted(set(tuple(r) for r in rows))]:
        raise ValueError('Duplicate or unordered derived tuples')
    return {'rows':rows,'independent_closure_checked':True,'claims_verified':False,'authority':False}
