"""Local observational PC discovery. Edges are hypotheses, not causal proof."""
import math
from importlib.metadata import version
from .intelligence_bayesian import IDENT

VERSION='0.1.4.8'
ASSUMPTIONS=['independent observations','linear Gaussian conditional-independence model',
             'causal Markov and faithfulness assumptions','no unmeasured confounding or selection bias']

def validate(spec):
    if not isinstance(spec,dict) or set(spec)!={'variables','rows','alpha'}:
        raise ValueError('Expected variables, numerical observations and alpha')
    names=spec['variables'];rows=spec['rows'];alpha=spec['alpha']
    if (not isinstance(names,list) or not 2<=len(names)<=12
            or any(not isinstance(n,str) or not IDENT.fullmatch(n) for n in names)
            or len(set(names))!=len(names)):
        raise ValueError('Expected 2–12 unique variable names')
    if type(alpha) not in (int,float) or not math.isfinite(alpha) or not 0<alpha<1:
        raise ValueError('Expected significance level between zero and one')
    if not isinstance(rows,list) or not max(30,len(names)+5)<=len(rows)<=10000:
        raise ValueError('Expected 30–10000 complete observations')
    if any(not isinstance(row,list) or len(row)!=len(names) for row in rows):
        raise ValueError('Observation width differs from variable list')
    for row in rows:
        for v in row:
            if type(v) not in (float,int) or abs(v)>1e100 or not math.isfinite(v):
                raise ValueError('Observations must be finite numbers')
    if any(all(row[i]==rows[0][i] for row in rows) for i in range(len(names))):
        raise ValueError('Constant variables cannot be tested')
    return names,rows,float(alpha)

def checked(spec,receipt):
    names,rows,alpha=validate(spec)
    if not isinstance(receipt,dict) or set(receipt)!={'matrix'}:
        raise ValueError('Expected native endpoint matrix')
    matrix=receipt['matrix'];n=len(names)
    if not isinstance(matrix,list) or len(matrix)!=n or any(not isinstance(r,list) or len(r)!=n for r in matrix):
        raise ValueError('Incorrect endpoint matrix dimensions')
    if any(type(v) is not int or v not in (-1,0,1) for row in matrix for v in row):
        raise ValueError('Unsupported endpoint marker')
    edges=[]
    for i in range(n):
        if matrix[i][i]!=0:raise ValueError('Unexpected self-edge')
        for j in range(i+1,n):
            pair=(matrix[i][j],matrix[j][i])
            if pair==(0,0):continue
            if pair==(-1,1):kind='directed_hypothesis'
            elif pair==(1,-1):kind='directed_hypothesis'
            elif pair==(-1,-1):kind='unoriented'
            elif pair==(1,1):kind='bidirected_conflict'
            else:raise ValueError('Inconsistent edge endpoints')
            a,b=(names[j],names[i]) if pair==(1,-1) else (names[i],names[j])
            edges.append({'source':a,'target':b,'kind':kind})
    return {'status':'observational_hypotheses','algorithm':'PC-stable/Fisher-Z',
            'variables':list(names),'observations':len(rows),'alpha':alpha,'edges':edges,
            'assumptions':list(ASSUMPTIONS),'causal_claim_verified':False,
            'intervention_effect_estimated':False,'authority':False}

def solve(spec):
    names,rows,alpha=validate(spec)
    if version('causal-learn')!=VERSION:raise RuntimeError('Unexpected causal-learn version')
    import numpy as np
    from causallearn.search.ConstraintBased.PC import pc
    data=np.asarray(rows,dtype=float)
    corr=np.corrcoef(data,rowvar=False)
    if not np.isfinite(corr).all() or np.linalg.matrix_rank(corr)<len(names):
        raise ValueError('Singular observation correlation matrix')
    graph=pc(data,alpha=alpha,indep_test='fisherz',stable=True,show_progress=False,verbose=False)
    receipt={'matrix':graph.G.graph.tolist()}
    checked(spec,receipt)
    return receipt
