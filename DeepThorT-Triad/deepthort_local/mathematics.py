"""Exact bounded rational arithmetic and verified one-variable linear equations."""
from __future__ import annotations
import argparse
from fractions import Fraction
import json
from pathlib import Path
import re
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from deepthort_local import typed_project_tool as guard

SCHEMA='janus-mathematics-v1'
NUMBER=re.compile(r'[+-]?(?:[0-9]+(?:\.[0-9]+)?|[0-9]+/[1-9][0-9]*)\Z')
def number(text):
    if not isinstance(text,str) or len(text)>80 or not NUMBER.fullmatch(text):
        raise ValueError('Use exact integer, decimal or fraction strings')
    return bounded(Fraction(text))
def bounded(n):
    if n.numerator.bit_length()>2048 or n.denominator.bit_length()>2048:
        raise ValueError('Rational result exceeds bit budget')
    return n
def form(node,trace,depth=0):
    if depth>16 or len(trace)>=512 or not isinstance(node,dict):
        raise ValueError('Expression exceeds structural budget')
    if set(node)=={'number'}:a,b=Fraction(0),number(node['number'])
    elif node=={'variable':'x'}:a,b=Fraction(1),Fraction(0)
    elif set(node)=={'op','args'} and node['op'] in ('add','subtract','multiply','divide'):
        args=node['args']
        if not isinstance(args,list) or len(args)!=2:raise ValueError('Binary operation requires two arguments')
        c,d=form(args[0],trace,depth+1);e,f=form(args[1],trace,depth+1)
        if node['op']=='add':a,b=c+e,d+f
        elif node['op']=='subtract':a,b=c-e,d-f
        elif node['op']=='multiply':
            if c and e:raise ValueError('Nonlinear multiplication unsupported')
            a,b=c*f+e*d,d*f
        else:
            if e or not f:raise ValueError('Division by zero or variable denominator')
            a,b=c/f,d/f
    else:raise ValueError('Unsupported typed expression')
    a,b=bounded(a),bounded(b)
    if len(trace)>=512:raise ValueError('Expression exceeds node budget')
    trace.append({'coefficient':str(a),'constant':str(b)})
    return a,b
def direct(node,x):
    if 'number' in node:return number(node['number'])
    if 'variable' in node:return x
    a,b=(direct(n,x) for n in node['args'])
    op=node['op']
    return bounded(a+b if op=='add' else a-b if op=='subtract' else a*b if op=='multiply' else a/b)
def calculate(spec):
    if not isinstance(spec,dict):raise ValueError('Expected typed math request')
    if set(spec)=={'linear_system'}:
        return linear_system(spec['linear_system'])
    if set(spec)=={'rule_query'}:
        return rule_query(spec['rule_query'])
    if set(spec)=={'rule_text'}:
        return rule_text(spec['rule_text'])
    if set(spec)=={'unification_query'}:
        return unification_query(spec['unification_query'])
    if set(spec)=={'default_logic'}:
        return default_logic(spec['default_logic'])
    if set(spec)=={'boolean_constraints'}:
        return boolean_constraints(spec['boolean_constraints'])
    if set(spec)=={'relational_query'}:
        return relational_query(spec['relational_query'])
    if set(spec)=={'datalog_query'}:
        return datalog_query(spec['datalog_query'])
    if set(spec)=={'action_plan'}:
        return action_plan(spec['action_plan'])
    if set(spec)=={'bayesian_query'}:
        return bayesian_query(spec['bayesian_query'])
    if set(spec)=={'causal_adjustment'}:
        from deepthort_local.intelligence_causal import evaluate_adjustment
        return {'kind':'causal_adjustment','library':'graph reference','result':evaluate_adjustment(spec['causal_adjustment'])}
    if set(spec)=={'causal_discovery'}:
        return causal_discovery(spec['causal_discovery'])
    if set(spec)=={'resource_simulation'}:
        return resource_simulation(spec['resource_simulation'])
    if set(spec)=={'unit_conversion'}:
        return unit_conversion(spec['unit_conversion'])
    trace=[]
    if set(spec)=={'expression'}:
        a,b=form(spec['expression'],trace)
        if a or direct(spec['expression'],Fraction(0))!=b:raise ValueError('Expected constant expression')
        # A cancelled variable is still not a valid constant-only arithmetic request.
        if '"variable"' in json.dumps(spec):raise ValueError('Use equation mode for variables')
        return {'kind':'exact_arithmetic','result':str(b),'steps':trace,'verified':True}
    if set(spec)!={'left','right'}:raise ValueError('Expected expression or left/right equation')
    a,b=form(spec['left'],trace);c,d=form(spec['right'],trace)
    slope=bounded(a-c);constant=bounded(d-b)
    if not slope:
        return {'kind':'linear_equation','solution':'all_rationals' if not constant else 'none',
                'coefficient':str(slope),'constant':str(constant),'steps':trace,'verified':True}
    x=bounded(constant/slope)
    l=direct(spec['left'],x);r=direct(spec['right'],x)
    if l!=r:raise ValueError('Independent substitution failed')
    return {'kind':'linear_equation','solution':str(x),'left_at_solution':str(l),'right_at_solution':str(r),
            'coefficient':str(slope),'constant':str(constant),'steps':trace,'verified':True}
def linear_system(spec):
    """Use SymPy, then independently verify any claimed unique solution."""
    if not isinstance(spec,dict) or set(spec)!={'coefficients','constants'}:
        raise ValueError('Expected coefficients and constants')
    rows=spec['coefficients'];constants=spec['constants']
    if not isinstance(rows,list) or not 1<=len(rows)<=32 or not isinstance(rows[0],list) or not 1<=len(rows[0])<=32:
        raise ValueError('Invalid matrix dimensions')
    width=len(rows[0])
    if any(not isinstance(row,list) or len(row)!=width for row in rows) or not isinstance(constants,list) or len(constants)!=len(rows):
        raise ValueError('Invalid equation dimensions')
    def numeric(value):
        if type(value) is int and abs(value)<=10**12:return Fraction(value)
        if (isinstance(value,list) and len(value)==2 and all(type(v) is int and abs(v)<=10**12 for v in value)
                and value[1]!=0):return Fraction(*value)
        raise ValueError('Expected integer or rational coefficient data')
    a=[[numeric(v) for v in row] for row in rows];b=[numeric(v) for v in constants]
    from deepthort_local.intelligence_runtime import invoke
    result=invoke('--mathematical',spec)
    status=result.get('status')
    if status=='unique':
        if set(result)!={'status','values','verified_by_substitution'} or result['verified_by_substitution'] is not True:
            raise ValueError('Unverified symbolic result')
        values=result['values']
        if not isinstance(values,list) or len(values)!=width or any(not isinstance(v,str) or not NUMBER.fullmatch(v) or len(v)>1024 for v in values):
            raise ValueError('Invalid symbolic solution')
        x=[Fraction(v) for v in values]
        if any(sum(c*v for c,v in zip(row,x))!=target for row,target in zip(a,b)):
            raise ValueError('Symbolic solution failed independent substitution')
    elif status=='inconsistent':
        if set(result)!={'status'}:raise ValueError('Invalid inconsistent result')
    elif status=='underdetermined':
        if set(result)!={'status','rank','variables'} or result['variables']!=width or type(result['rank']) is not int or not 0<=result['rank']<width:
            raise ValueError('Invalid rank result')
    else:raise ValueError('Unrecognized symbolic result')
    return {'kind':'linear_system','library':'SymPy','result':result,
            'independent_substitution_verified':status=='unique'}

def rule_query(spec):
    """Use the actual ProbLog backend and verify its typed result independently."""
    if not isinstance(spec,dict) or set(spec)!={'facts','rules','query'}:
        raise ValueError('Expected facts, rules and query')
    from deepthort_local.rule_reasoning import expected_deduction
    from deepthort_local.intelligence_runtime import invoke
    expected=expected_deduction(**spec)
    actual=invoke('--rules',spec)
    if (not isinstance(actual,dict) or
            json.dumps(actual,sort_keys=True,allow_nan=False)!=json.dumps(expected,sort_keys=True,allow_nan=False)):
        raise ValueError('Rule deduction failed independent verification')
    return {'kind':'rule_deduction','library':'ProbLog','result':actual}

def rule_text(text):
    """Parse and infer in the native runtime, independently verify exact input."""
    from deepthort_local.intelligence_grammar import expected_inference
    from deepthort_local.intelligence_runtime import invoke
    expected=expected_inference(text)
    actual=invoke('--rule-text',{'text':text})
    if json.dumps(actual,sort_keys=True,allow_nan=False)!=json.dumps(expected,sort_keys=True,allow_nan=False):
        raise ValueError('Logic grammar or deduction failed independent verification')
    return {'kind':'rule_deduction','library':'Lark + ProbLog','result':actual}

def unification_query(spec):
    """Use actual local unification and verify every returned binding."""
    if not isinstance(spec,dict) or set(spec)!={'pattern','ground'}:
        raise ValueError('Expected pattern and ground lists')
    from deepthort_local.intelligence_unification import expected
    from deepthort_local.intelligence_runtime import invoke
    verified=expected(**spec)
    actual=invoke('--unification',spec)
    if json.dumps(actual,sort_keys=True,allow_nan=False)!=json.dumps(verified,sort_keys=True,allow_nan=False):
        raise ValueError('Unification failed independent binding verification')
    return {'kind':'unification','library':'logical-unification','result':actual,
            'claims_verified':False,'authority':False}

def default_logic(spec):
    """Conditional answer-set reasoning with independent stable-model witnesses."""
    if not isinstance(spec,dict) or set(spec)!={'facts','rules','query'}:
        raise ValueError('Expected facts, normal rules and query')
    from deepthort_local.intelligence_defaults import validate,checked_result
    from deepthort_local.intelligence_runtime import invoke
    validate(**spec)
    actual=invoke('--default-logic',spec)
    return {'kind':'default_logic','library':'Clingo','result':checked_result(**spec,result=actual)}

def boolean_constraints(spec):
    """Cross-check local SAT solvers and verify concrete witness assignments."""
    if not isinstance(spec,dict) or set(spec)!={'variables','clauses','query'}:
        raise ValueError('Expected variables, Boolean clauses and query')
    from deepthort_local.intelligence_sat import validate,checked_result
    from deepthort_local.intelligence_runtime import invoke
    validate(**spec)
    actual=invoke('--boolean-constraints',spec)
    return {'kind':'boolean_constraints','library':'PySAT + Z3','result':checked_result(**spec,result=actual)}

def relational_query(spec):
    """Verify complete finite relation joins against the independent host result."""
    if not isinstance(spec,dict) or set(spec)!={'relations','goals','select'}:
        raise ValueError('Expected relations, goals and selected variables')
    from deepthort_local.intelligence_relational import expected,validate
    from deepthort_local.intelligence_runtime import invoke
    validate(**spec)
    actual=invoke('--relational-query',spec)
    verified=expected(**spec)
    if json.dumps(actual,sort_keys=True,allow_nan=False)!=json.dumps(verified,sort_keys=True,allow_nan=False):
        raise ValueError('Relational query failed independent join verification')
    return {'kind':'relational_query','library':'miniKanren','result':actual,
            'claims_verified':False,'authority':False}

def datalog_query(spec):
    """Recursive positive relation rules checked in the capped native runtime."""
    if not isinstance(spec,dict) or set(spec)!={'relations','rules','query'}:
        raise ValueError('Expected declared relations, positive rules and query')
    from deepthort_local.intelligence_datalog import validate,checked_result
    from deepthort_local.intelligence_runtime import invoke
    validate(**spec)
    actual=invoke('--datalog-query',spec)
    return {'kind':'datalog_query','library':'pyDatalog','result':checked_result(**spec,result=actual)}

def action_plan(spec):
    """Plan against explicit preconditions/effects; never execute actions."""
    if not isinstance(spec,dict) or set(spec)!={'facts','initial','goal','actions'}:
        raise ValueError('Expected facts, initial state, goal and typed actions')
    from deepthort_local.intelligence_planning import validate,checked_result
    from deepthort_local.intelligence_runtime import invoke
    validate(**spec)
    actual=invoke('--action-plan',spec)
    return {'kind':'action_plan','library':'pyperplan','result':checked_result(**spec,result=actual)}

def bayesian_query(spec):
    """Conditional inference on supplied probabilities, not factual certainty."""
    from deepthort_local.intelligence_bayesian import validate,checked_backends
    from deepthort_local.intelligence_runtime import invoke
    validate(spec)
    actual=invoke('--bayesian-query',spec)
    return {'kind':'bayesian_query','library':'pyAgrum + pgmpy','result':checked_backends(spec,actual)}

def causal_discovery(spec):
    from deepthort_local.intelligence_causal import validate,checked
    from deepthort_local.intelligence_runtime import invoke
    validate(spec)
    return {'kind':'causal_discovery','library':'causal-learn',
            'result':checked(spec,invoke('--causal-discovery',spec))}

def resource_simulation(spec):
    """Simulate resource contention using explicitly supplied timings."""
    if (not isinstance(spec,dict) or not {'capacity','jobs'}<=set(spec)
            or set(spec)-{'capacity','jobs','optimize','capacity_study'}
            or ('optimize' in spec and type(spec['optimize']) is not bool)):
        raise ValueError('Expected resource capacity and jobs, optional Boolean optimize and capacity study')
    from deepthort_local.intelligence_simulation import validate,checked_result
    from deepthort_local.intelligence_runtime import invoke
    scenario={k:spec[k] for k in ('capacity','jobs')}
    validate(**scenario)
    if 'capacity_study' in spec:
        from .intelligence_capacity_study import parameters
        parameters(**scenario,spec=spec['capacity_study'])
    actual=invoke('--resource-simulation',scenario)
    result=checked_result(**scenario,result=actual)
    if spec.get('optimize',False):
        from deepthort_local.intelligence_resource_optimization import observe
        result['optimization']=observe(**scenario)
    if 'capacity_study' in spec:
        from .intelligence_capacity_study import observe as study
        result['capacity_study']=study(**scenario,spec=spec['capacity_study'])
    return {'kind':'resource_simulation','library':'SimPy','result':result}

def unit_conversion(spec):
    if (not isinstance(spec,dict) or not {'value','source','target'}<=set(spec)
            or set(spec)-{'value','source','target','uncertainty'}
            or ('uncertainty' in spec and not isinstance(spec['uncertainty'],str))):
        raise ValueError('Expected rational value, source/target units and optional rational absolute uncertainty')
    from deepthort_local.intelligence_units import verified
    return {'kind':'unit_conversion','result':verified(**spec)}

def checked(spec):
    """Existing expression/left-right, linear_system, or rule_query.
    rule_query: {"facts":["A"],"rules":[{"if":["A"],"then":"B"}],"query":"B"}.
    rule_text: a string with one statement per line, e.g. fact "A",
    if "A" and "B" then "C", query "C" (one query, quoted names).
    unification_query: pattern and ground lists of literal strings/nested lists;
    only pattern may contain {"var":"name"}; repeated variables must agree.
    default_logic: facts, rules with then (literal or null constraint), if and unless lists, query.
    Default negation is absence in a stable model, not observed falsity.
    boolean_constraints: variables (names), clauses (AND of OR lists of
    {"atom":"name","negated":false} literals), query (known variable).
    relational_query: finite named relation tuple lists, conjunctive goals with
    relation and terms (strings or var objects), select (bound variable names).
    datalog_query: relations mapping names to arity/facts, rules with head and
    nonempty positive body (relation/terms atoms), query relation name.
    All head variables must occur in the positive body; no function terms.
    action_plan: facts, initial, goal (literal name lists), actions with name,
    requires, adds, removes (declared fact lists); supplied domain only.
    bayesian_query: nodes with name, ordered parents and p_true (rational strings
    ordered by binary parent assignment from all zeros to all ones), evidence
    mapping names to 0 or 1, query node name; explicit probability assumptions only.
    causal_adjustment: supplied DAG nodes, edges (ordered pairs), observed names,
    treatment, outcome and adjust (covariate names); backdoor graph check only.
    causal_discovery: variables (unique names), rows of complete numerical observations,
    alpha (significance level); PC-stable observational hypotheses only, not causal proof.
    resource_simulation: capacity (positive integer), jobs with unique name,
    arrival (nonnegative integer), duration (positive integer), FIFO model.
    unit_conversion: value (exact rational string), source and target unit IDs;
    SI, common imperial, compound speed/area/volume and absolute/delta temperature;
    optional uncertainty is a nonnegative exact absolute uncertainty in the source unit.
    No arbitrary code or assumed truth.
    """
    calculate(spec);return spec
def review(root,source,output,exclude=()):
    plan,spec=guard.review(root,source,output,exclude,schema=SCHEMA,checked=checked,output_suffix='.json')
    return plan,dict(spec,exact_result=calculate(spec))
def validate(root,plan):return guard.validate(root,plan,schema=SCHEMA,checked=checked,output_suffix='.json')
def execute(root,plan):
    spec,dst,_=validate(root,plan);result=calculate(spec)
    payload=(json.dumps(result,indent=2,sort_keys=True)+'\n').encode()
    sha=guard.publish(payload,dst,lambda:validate(root,plan))
    return {'schema':'janus-mathematics-result-v1','status':'exact_result_verified','output':plan['output'],'sha256':sha,'source_unchanged':True,'kind':result['kind']}
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--plan',required=True);a=p.parse_args()
    try:
        print(json.dumps(execute(a.root,json.loads(a.plan)),sort_keys=True),flush=True);return 0
    except Exception as e:
        print(json.dumps({'status':'blocked','error_type':type(e).__name__,'reason':'Invalid or unsupported bounded mathematical expression'}),flush=True);return 1
if __name__=='__main__':sys.exit(main())
