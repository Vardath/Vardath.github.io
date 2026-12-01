"""Parse supplied definite logic specifications with Lark, not executable code."""
import json
import re
from importlib.metadata import version
from .rule_reasoning import validated_names, expected_deduction

GRAMMAR=r'''
start: fact | rule | query
fact: "fact" atom
rule: "if" atom ("and" atom)* "then" atom
query: "query" atom
atom: ESCAPED_STRING
%import common.ESCAPED_STRING
%import common.WS_INLINE
%ignore WS_INLINE
'''

def statements(text):
    if not isinstance(text,str) or not text.strip():
        raise ValueError('Expected a nonempty logic specification')
    return [line.strip() for line in text.splitlines() if line.strip()]

def assemble(rows):
    facts=[];rules=[];queries=[]
    for kind,atoms in rows:
        if kind=='fact' and len(atoms)==1:facts.extend(atoms)
        elif kind=='rule' and len(atoms)>=2:rules.append({'if':atoms[:-1],'then':atoms[-1]})
        elif kind=='query' and len(atoms)==1:queries.extend(atoms)
        else:raise ValueError('Invalid logic statement')
    if len(queries)!=1:raise ValueError('Exactly one query required')
    validated_names(facts,rules,queries[0])
    return {'facts':facts,'rules':rules,'query':queries[0]}

def independent_parse(text):
    """Host-side exact lexical verification of the fixed line grammar."""
    atom=r'"(?:[^"\\\r\n]|\\.)*"'
    rows=[]
    for line in statements(text):
        single=re.fullmatch(r'(fact|query)[ \t]+('+atom+r')',line)
        if single:
            rows.append((single[1],[json.loads(single[2])]))
            continue
        if not re.fullmatch(r'if[ \t]+'+atom+r'(?:[ \t]+and[ \t]+'+atom+r')*[ \t]+then[ \t]+'+atom,line):
            raise ValueError('Invalid fact, rule or query syntax')
        rows.append(('rule',[json.loads(v) for v in re.findall(atom,line)]))
    return assemble(rows)

def parse(text):
    from lark import Lark, Transformer
    from lark.exceptions import LarkError
    if version('lark')!='1.3.1':raise RuntimeError('Unexpected grammar library version')
    # Independent host parser requires keyword separators, rejects duplicates,
    # and preserves exact proposition identity including spaces and escapes.
    expected=independent_parse(text)
    class Read(Transformer):
        def atom(self,children):return json.loads(str(children[0]))
        def fact(self,children):return ('fact',children)
        def rule(self,children):return ('rule',children)
        def query(self,children):return ('query',children)
        def start(self,children):return children[0]
    parser=Lark(GRAMMAR,parser='lalr',transformer=Read())
    try:actual=assemble([parser.parse(line) for line in statements(text)])
    except LarkError as exc:raise ValueError('Invalid logic grammar') from exc
    if actual!=expected:raise RuntimeError('Independent grammar verification disagrees')
    return actual

def infer(text):
    from .rule_reasoning import deduce
    parsed=parse(text)
    return {'parsed':parsed,'deduction':deduce(**parsed)}

def expected_inference(text):
    parsed=independent_parse(text)
    return {'parsed':parsed,'deduction':expected_deduction(**parsed)}
