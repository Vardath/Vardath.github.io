"""Definite rule inference via ProbLog using typed propositions, never raw Prolog."""
from importlib.metadata import version

def validated_names(facts,rules,query):
    def ident(v):return isinstance(v,str) and bool(v) and len(v)<=200 and v.isprintable()
    if not isinstance(facts,list) or not all(ident(x) for x in facts) or len(set(facts))!=len(facts):
        raise ValueError('Unique proposition facts required')
    if not isinstance(rules,list) or not ident(query):raise ValueError('Expected rules and query')
    names=set(facts)|{query}
    for rule in rules:
        if not isinstance(rule,dict) or set(rule)!={'if','then'} or not isinstance(rule['if'],list) or not rule['if'] or not all(ident(x) for x in rule['if']) or not ident(rule['then']):
            raise ValueError('Expected positive antecedents and conclusion')
        names.update(rule['if']);names.add(rule['then'])
    return names

def deduce(facts,rules,query):
    from problog.engine import DefaultEngine
    from problog.logic import Term
    from problog.program import PrologString
    if version('problog')!='2.2.10':raise RuntimeError('Unexpected rule library version')
    names=validated_names(facts,rules,query)
    atoms={name:'p'+str(i) for i,name in enumerate(sorted(names))}
    lines=[atoms[x]+'.' for x in facts]
    lines.extend(atoms[r['then']]+' :- '+', '.join(atoms[x] for x in r['if'])+'.' for r in rules)
    lines.extend(atom+' :- fail.' for atom in atoms.values())
    engine=DefaultEngine()
    program=engine.prepare(PrologString('\n'.join(lines)))
    found=bool(engine.query(program,Term(atoms[query])))
    result=expected_deduction(facts,rules,query)
    if found!=(result['status']=='entailed'):raise RuntimeError('Rule inference disagreement')
    return result

def expected_deduction(facts,rules,query):
    """Independent typed least-fixed-point calculation, no external import."""
    validated_names(facts,rules,query)
    closure=set(facts);trace=[]
    changed=True
    while changed:
        changed=False
        for i,r in enumerate(rules):
            if r['then'] not in closure and set(r['if'])<=closure:
                closure.add(r['then']);trace.append({'rule':i,'conclusion':r['then']});changed=True
    return {'status':'entailed' if query in closure else 'not_entailed','query':query,
            'derived':sorted(closure-set(facts)),'trace':trace,
            'verified_against_supplied_rules':True,
            'claims_verified':False,'authority':False}
