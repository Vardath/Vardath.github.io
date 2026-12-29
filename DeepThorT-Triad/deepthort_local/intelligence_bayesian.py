"""Binary Bayesian evidence updates over an explicitly supplied DAG.

Exact enumeration independently verifies the native inference. No causal
intervention, learned probabilities, or claim that the model is true.
"""
from fractions import Fraction
from graphlib import TopologicalSorter,CycleError
from importlib.metadata import version
from itertools import product
import math
import re

VERSION='3.3.2'
IDENT=re.compile(r'[A-Za-z][A-Za-z0-9_]{0,63}\Z')
PROB=re.compile(r'(?:[0-9]+(?:\.[0-9]+)?|[0-9]+/[1-9][0-9]*)\Z')

def validate(spec):
    if not isinstance(spec,dict) or set(spec)!={'nodes','evidence','query'}:
        raise ValueError('Expected Bayesian nodes, binary evidence and query name')
    nodes=spec['nodes']
    if not isinstance(nodes,list) or not 1<=len(nodes)<=12:
        raise ValueError('Exact independent enumeration supports 1–12 binary nodes')
    model={}
    for row in nodes:
        if not isinstance(row,dict) or set(row)!={'name','parents','p_true'}:
            raise ValueError('Expected named node, ordered parents and probability table')
        name=row['name'];parents=row['parents'];table=row['p_true']
        if not isinstance(name,str) or not IDENT.fullmatch(name) or name in model:
            raise ValueError('Invalid or duplicate Bayesian node')
        if (not isinstance(parents,list) or any(not isinstance(q,str) or not IDENT.fullmatch(q) for q in parents)
                or len(set(parents))!=len(parents) or name in parents or len(parents)>11):
            raise ValueError('Invalid ordered parents')
        if not isinstance(table,list) or len(table)!=2**len(parents):
            raise ValueError('Probability table must cover each binary parent assignment')
        values=[]
        for value in table:
            if not isinstance(value,str) or len(value)>32 or not PROB.fullmatch(value):
                raise ValueError('Use explicit rational probability strings')
            q=Fraction(value)
            if not 0<=q<=1:raise ValueError('Probability outside unit interval')
            values.append(q)
        model[name]=(parents,values)
    if any(parent not in model for parents,_ in model.values() for parent in parents):
        raise ValueError('Unknown parent')
    try:order=list(TopologicalSorter({name:parents for name,(parents,_) in model.items()}).static_order())
    except CycleError:raise ValueError('Bayesian graph contains a cycle') from None
    evidence=spec['evidence'];query=spec['query']
    if (not isinstance(query,str) or query not in model or not isinstance(evidence,dict)
            or any(k not in model or type(v) is not int or v not in (0,1) for k,v in evidence.items())):
        raise ValueError('Expected known query and binary integer evidence')
    return model,order,evidence,query

def exact(spec):
    model,order,evidence,query=validate(spec)
    unknown=[name for name in order if name not in evidence]
    numerator=denominator=Fraction(0)
    for states in product((0,1),repeat=len(unknown)):
        assignment={**evidence,**dict(zip(unknown,states))}
        mass=Fraction(1)
        for name in order:
            parents,values=model[name];index=0
            for parent in parents:index=2*index+assignment[parent]
            p=values[index]
            mass*=p if assignment[name] else 1-p
            if not mass:break
        denominator+=mass
        if assignment[query]:numerator+=mass
    return None if not denominator else numerator/denominator

def checked(spec,receipt):
    expected=exact(spec)
    if expected is None:
        if receipt!={'status':'impossible_evidence'}:raise ValueError('Evidence has zero probability')
        return {'status':'impossible_evidence','posterior':None,'assumptions_only':True,'authority':False}
    if not isinstance(receipt,dict) or set(receipt)!={'status','posterior'} or receipt['status']!='conditional':
        raise ValueError('Invalid Bayesian inference receipt')
    observed=receipt['posterior']
    if (type(observed) not in (float,int) or not math.isfinite(observed) or not 0<=observed<=1
            or not math.isclose(observed,float(expected),rel_tol=1e-9,abs_tol=1e-12)):
        raise ValueError('Native Bayesian inference disagrees with exact enumeration')
    return {'status':'conditional','posterior':str(expected),'independent_exact_check':True,
            'assumptions_only':True,'causal_claim_verified':False,'authority':False}

def solve(spec):
    model,order,evidence,query=validate(spec)
    if version('pyagrum')!=VERSION:raise RuntimeError('Unexpected pyAgrum version')
    import pyagrum as gum
    if exact(spec) is None:return {'status':'impossible_evidence'}
    bn=gum.BayesNet('DeepThorTriad explicit binary model')
    for name in order:bn.add(gum.LabelizedVariable(name,name,2))
    for name in order:
        parents,table=model[name]
        for parent in parents:bn.addArc(parent,name)
        for i,states in enumerate(product((0,1),repeat=len(parents))):
            prob=float(table[i]);row=[1-prob,prob]
            if parents:bn.cpt(name)[dict(zip(parents,states))]=row
            else:bn.cpt(name).fillWith(row)
    infer=gum.LazyPropagation(bn)
    infer.setEvidence(evidence)
    infer.makeInference()
    receipt={'status':'conditional','posterior':float(infer.posterior(query).tolist()[1])}
    checked(spec,receipt)
    return receipt


PGMPY_VERSION='1.1.2'

def pgmpy_probability_rows(table):
    """Translate explicit P(true) entries to ordered binary CPD rows.

    The last parent varies fastest, matching the existing exact enumerator.
    Keep this mapping independently testable before native provisioning.
    """
    return [[float(1-p) for p in table],[float(p) for p in table]]

def solve_pgmpy(spec):
    """Local variable-elimination comparator with exact rational verification."""
    model,order,evidence,query=validate(spec)
    expected=exact(spec)
    if expected is None:return {'status':'impossible_evidence'}
    if version('pgmpy')!=PGMPY_VERSION:raise RuntimeError('Unexpected pgmpy version')
    from pgmpy.models import DiscreteBayesianNetwork
    from pgmpy.factors.discrete import TabularCPD
    from pgmpy.inference import VariableElimination
    bn=DiscreteBayesianNetwork()
    bn.add_nodes_from(order)
    bn.add_edges_from((parent,name) for name in order for parent in model[name][0])
    for name in order:
        parents,table=model[name]
        kwargs={'evidence':parents,'evidence_card':[2]*len(parents)} if parents else {}
        bn.add_cpds(TabularCPD(name,2,pgmpy_probability_rows(table),**kwargs))
    if not bn.check_model():raise ValueError('Invalid native pgmpy model')
    if query in evidence:
        posterior=float(evidence[query])
    else:
        factor=VariableElimination(bn).query([query],evidence=evidence,show_progress=False)
        posterior=float(factor.values[1])
    receipt={'status':'conditional','posterior':posterior}
    checked(spec,receipt)
    return receipt


def checked_backends(spec,receipt):
    """Both native results must independently agree with the exact reference."""
    if not isinstance(receipt,dict) or set(receipt)!={'pyagrum','pgmpy'}:
        raise ValueError('Missing independent Bayesian backend receipts')
    primary=checked(spec,receipt['pyagrum'])
    secondary=checked(spec,receipt['pgmpy'])
    if primary!=secondary:raise ValueError('Bayesian backends disagree')
    return dict(primary,verified_backends=['pyAgrum','pgmpy'] if primary['status']=='conditional' else [],
                independent_exact_check=True)

def solve_backends(spec):
    """Use the existing local route; never infer probabilities or causal facts."""
    receipt={'pyagrum':solve(spec),'pgmpy':solve_pgmpy(spec)}
    checked_backends(spec,receipt)
    return receipt
