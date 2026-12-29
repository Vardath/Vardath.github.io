"""CrossHair search over host-interpreted restricted predicates, never generated Python execution."""
import ast
from importlib.metadata import version
from typing import Optional
from .intelligence_counterexamples import witness,checked

def fixture(mode,project,has_mode,has_project):
    row={}
    if has_mode:row['mode']=mode
    if has_project:row['project']=project
    return row

def solve(source):
    from .self_regression import expression,evaluate
    expr=expression(source)
    if version('crosshair-tool')!='0.0.115' or version('z3-solver')!='4.16.0.0':
        raise RuntimeError('Unexpected symbolic search version')
    # Register the pinned library's symbolic types. Only host-owned
    # callables below are traced; the candidate remains a restricted AST.
    from crosshair import core_and_libs
    from crosshair.diff_behavior import diff_behavior
    from crosshair.fnutil import FunctionInfo
    from crosshair.options import DEFAULT_OPTIONS

    def candidate(mode:Optional[str],project:Optional[str],has_mode:bool,has_project:bool):
        return evaluate(expr,fixture(mode,project,has_mode,has_project))

    def oracle(mode:Optional[str],project:Optional[str],has_mode:bool,has_project:bool):
        row=fixture(mode,project,has_mode,has_project)
        return bool(row.get('project')) and row.get('mode')=='draft_plan' and row.get('project')!='(general)'

    diffs=diff_behavior(FunctionInfo.from_fn(candidate),FunctionInfo.from_fn(oracle),
        DEFAULT_OPTIONS.overlay(per_condition_timeout=8.,per_path_timeout=1.,max_iterations=100))
    if not isinstance(diffs,list):raise ValueError('Symbolic comparison unavailable')
    for diff in diffs:
        if set(diff.args)!={'mode','project','has_mode','has_project'}:continue
        try:
            args={k:ast.literal_eval(v) for k,v in diff.args.items()}
            if type(args['has_mode']) is not bool or type(args['has_project']) is not bool:continue
            if any(args[k] is not None and not isinstance(args[k],str) for k in ('mode','project')):continue
            observed=witness(source,fixture(**args))
        except (ValueError,SyntaxError,TypeError,KeyError):
            continue
        if not observed['passed']:
            return {'status':'counterexample_found','witness':observed}
    # A reported difference that cannot be reproduced is not evidence.
    if diffs:raise ValueError('No symbolic witness survived independent replay')
    return {'status':'no_counterexample_found','witness':None}

def search(source):
    from .intelligence_runtime import invoke
    try:
        return checked(source,invoke('--symbolic-counterexample',{'source':source},timeout=30))
    except (ValueError,OSError,RuntimeError,TypeError,KeyError):
        return {'status':'unavailable','witness':None,'exhaustive':False}
