"""Exact variable binding against supplied ground relational terms.

Variables are data, never Python expressions, inferred facts or authority.
"""
import re
from importlib.metadata import version

def variable(term):
    return isinstance(term,dict) and set(term)=={'var'} and isinstance(term['var'],str) and bool(re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',term['var']))

def validate(pattern,ground):
    if not isinstance(pattern,list) or not isinstance(ground,list):
        raise ValueError('Expected pattern and ground term lists')
    names=set()
    pending=[(pattern,True),(ground,False)]
    while pending:
        term,allow_vars=pending.pop()
        if isinstance(term,list):
            pending.extend((child,allow_vars) for child in term)
        elif isinstance(term,str):
            if not term or not term.isprintable():raise ValueError('Expected nonempty printable literal')
        elif allow_vars and variable(term):names.add(term['var'])
        else:raise ValueError('Only literal strings, nested lists and explicit pattern variables are supported')
    return names

def expected(pattern,ground):
    """Independent structural matching, repeated variable equality."""
    validate(pattern,ground)
    bindings={}
    pending=[(pattern,ground)]
    while pending:
        left,right=pending.pop()
        if variable(left):
            name=left['var']
            if name in bindings and bindings[name]!=right:
                return {'status':'no_match','bindings':{}}
            bindings[name]=right
        elif isinstance(left,list):
            if not isinstance(right,list) or len(left)!=len(right):
                return {'status':'no_match','bindings':{}}
            pending.extend(zip(left,right))
        elif left!=right:return {'status':'no_match','bindings':{}}
    return {'status':'matched','bindings':bindings}

def bind(pattern,ground):
    from unification import unify,var,reify
    pins={'logical-unification':'0.4.7','multipledispatch':'1.0.0','toolz':'1.0.0'}
    if any(version(k)!=v for k,v in pins.items()):
        raise RuntimeError('Unexpected unification dependency version')
    names=validate(pattern,ground)
    variables={name:var(name) for name in names}
    def encode(term):
        if variable(term):return variables[term['var']]
        if isinstance(term,list):return tuple(encode(t) for t in term)
        return term
    def decode(term):
        if isinstance(term,tuple):return [decode(t) for t in term]
        if isinstance(term,str):return term
        raise ValueError('Unresolved or unexpected term')
    substitutions=unify(encode(pattern),encode(ground))
    if substitutions is False:return {'status':'no_match','bindings':{}}
    return {'status':'matched','bindings':{name:decode(reify(v,substitutions)) for name,v in variables.items()}}
