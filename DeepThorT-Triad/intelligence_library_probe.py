"""Exercise actual installed external libraries before writing readiness receipt."""
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
def smoke():
    from importlib.metadata import version
    from gepa.optimize_anything import optimize_anything,GEPAConfig,EngineConfig,ReflectionConfig
    from deepthort_local.symbolic_reasoning import examine
    assert version('gepa')=='0.1.4'
    assert version('z3-solver')=='4.16.0.0'
    # Real library execution; deterministic fixture callback, no cloud.
    seen=[]
    def evaluate(candidate,example):
        seen.append(candidate['instruction'])
        return (1.0 if candidate['instruction']=='improved' else 0.0),{'feedback':'Use improved'}
    def propose(candidate,dataset,components):
        return {name:'improved' for name in components}
    def no_cloud(prompt):
        raise AssertionError('Unexpected external reflection')
    output=optimize_anything(seed_candidate={'instruction':'baseline'},evaluator=evaluate,
        dataset=[{'input':'training'}],valset=[{'input':'validation'}],
        config=GEPAConfig(engine=EngineConfig(max_metric_calls=12,parallel=False,use_cloudpickle=False),
            reflection=ReflectionConfig(reflection_lm=no_cloud,custom_candidate_proposer=propose,reflection_minibatch_size=1)))
    if output.best_candidate!={'instruction':'improved'} or 'improved' not in seen:
        raise RuntimeError('GEPA did not exercise candidate improvement')
    value=examine(['A','B','C'],[('R1','A','B'),('R2','B','C'),('R3','C','A')])
    if value!={'status':'inconsistent','conflicting_requirements':['R1','R2','R3']}:
        raise RuntimeError('Z3 exact contradiction probe failed')
    value=examine(['A','B','C'],[('R1','A','B'),('R2','B','C')])
    if value!={'status':'consistent','feasible_order':['A','B','C']}:
        raise RuntimeError('Z3 exact feasible precedence probe failed')
    print('GEPA optimizer and Z3 symbolic solver executed successfully',flush=True)
def main():
    import json
    args=sys.argv[1:]
    if args==['--smoke']:
        smoke();return
    if args==['--symbolic']:
        from deepthort_local.symbolic_reasoning import examine
        data=json.load(sys.stdin)
        print(json.dumps(examine(data['tasks'],data['requirements'])),flush=True);return
    if len(args)==3 and args[0]=='--evaluate':
        from deepthort_local.triad_job import verify_root_cap
        from deepthort_local.intelligence_evaluation import broker_evaluate
        verify_root_cap()
        folder=Path(args[2]).resolve(strict=True)
        result=broker_evaluate(args[1],folder)
        target=folder/'evaluation.json'
        with target.open('x',encoding='utf-8') as out:json.dump(result,out,ensure_ascii=False,indent=2)
        return
    raise SystemExit('Use --smoke, --symbolic or --evaluate ROLE FOLDER')
if __name__=='__main__':main()
