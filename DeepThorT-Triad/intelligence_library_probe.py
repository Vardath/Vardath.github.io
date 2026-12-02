"""Exercise actual installed external libraries before writing readiness receipt."""
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
def dependency_observations(source, *, distribution=None, environment=None):
    """Read declared dependency metadata in the currently running interpreter."""
    from importlib import metadata
    try:
        from packaging.requirements import Requirement
        from packaging.utils import canonicalize_name
    except ImportError:
        from pip._vendor.packaging.requirements import Requirement
        from pip._vendor.packaging.utils import canonicalize_name
    from deepthort_local.triad_profiles import RUNTIME_VERSION
    distribution=distribution or metadata.distribution
    environment=dict(environment or {})
    def applies(requirement,extras=()):
        return not requirement.marker or any(requirement.marker.evaluate(
            {**environment,'extra':extra}) for extra in ('',*extras))
    root_requirements=[Requirement(line.strip().split(' --hash=',1)[0].strip())
                       for line in source.splitlines() if line.strip() and not line.lstrip().startswith('#')]
    root_requirements.append(Requirement('openvino-genai=='+RUNTIME_VERSION))
    selected=[req for req in root_requirements if applies(req)]
    pinned={canonicalize_name(req.name) for req in selected}
    work=[('manifest',req) for req in selected]
    expanded=set()
    installed={}
    issues=[]
    while work:
        parent,req=work.pop()
        name=canonicalize_name(req.name)
        context={'parent':parent,'requirement':str(req),'package':name}
        if req.url:
            issues.append(dict(context,status='unverified_url'))
            continue
        try:
            dist=distribution(name)
        except metadata.PackageNotFoundError:
            issues.append(dict(context,status='missing'))
            continue
        installed[name]=dist.version
        if req.specifier and not req.specifier.contains(dist.version,prereleases=True):
            issues.append(dict(context,status='incompatible',installed=dist.version))
        key=(name,tuple(sorted(req.extras)))
        if key in expanded:continue
        expanded.add(key)
        for raw in dist.requires or ():
            try:
                child=Requirement(raw)
            except ValueError:
                issues.append({'parent':name,'requirement':raw,'status':'invalid_metadata'})
                continue
            if applies(child,key[1]):
                work.append((name,child))
    return {'packages':dict(sorted(installed.items())),
            'outside_direct_pins':sorted(set(installed)-pinned),
            'issues':issues}

def report_dependency_observations():
    """Advisory evidence only; no installation or readiness mutation."""
    import json
    try:
        report=dependency_observations((ROOT/'requirements-intelligence.txt').read_text('utf-8'))
    except (OSError,ValueError,ImportError) as error:
        report={'audit_error':type(error).__name__+': '+str(error)}
    print('TRIAD_DEPENDENCY_OBSERVATIONS '+json.dumps(report,sort_keys=True),flush=True)

def smoke():
    report_dependency_observations()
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
    from deepthort_local.mathematical_reasoning import solve_linear
    from deepthort_local.graph_reasoning import relationships
    assert version('sympy')=='1.14.0' and version('mpmath')=='1.3.0' and version('networkx')=='3.5'
    assert solve_linear([[2,1],[1,-1]],[5,1])=={'status':'unique','values':['2','1'],'verified_by_substitution':True}
    assert solve_linear([[1],[1]],[1,2])=={'status':'inconsistent'}
    assert solve_linear([[1,1]],[1])['status']=='underdetermined'
    graph=relationships(['A','B','C','D'],[['A','B'],['B','C']],'A','C')
    assert graph['path']==['A','B','C'] and graph['reachable']==['B','C'] and graph['acyclic']
    assert relationships(['A','B'],[],'A','B')['status']=='no_path'
    from deepthort_local.recall_ranking import rank
    from deepthort_local.rule_reasoning import deduce
    assert rank('reload owner',[{'id':'A','observation':'blue menu'},{'id':'B','observation':'reload owner incorrect'}])['order']==['B','A']
    phonetic=[{'id':'A','observation':'blue menu'},{'id':'B','observation':'phonetic recall'}]
    assert rank('fonetic',phonetic)['order']==['B','A']
    assert rank('fonetic blue',phonetic)['order']==['A','B']
    ambiguous=phonetic+[{'id':'C','observation':'phonetik notes'}]
    assert rank('fonetic',ambiguous)['order']==['A','B','C']
    rules=[{'if':['A'],'then':'B'},{'if':['B'],'then':'C'}]
    assert deduce(['A'],rules,'C')['status']=='entailed'
    assert deduce([],rules,'C')['status']=='not_entailed'
    from deepthort_local.intelligence_vocabulary import expand
    assert expand(['documant','spredsheet','colur','document'],['document','spreadsheet','colour','color'])=={'suggestions':{'documant':'document','spredsheet':'spreadsheet'}}
    assert expand(['fonetic'],['phonetic','document'])=={'suggestions':{'fonetic':'phonetic'}}
    assert expand(['fonetic'],['phonetic','phonetik'])=={'suggestions':{}}
    assert expand(['phonetic'],['phonetic','phonetik'])=={'suggestions':{}}
    from deepthort_local.intelligence_grammar import infer
    text='fact "A"\nfact "B"\nif "A" and "B" then "C"\nquery "C"'
    parsed=infer(text)
    assert parsed['parsed']=={'facts':['A','B'],'rules':[{'if':['A','B'],'then':'C'}],'query':'C'}
    assert parsed['deduction']['status']=='entailed'
    assert infer('if "A" then "B"\nquery "B"')['deduction']['status']=='not_entailed'
    for invalid in ('fact "A"\nquery "A"\nquery "B"','fact "A"; arbitrary()'):
        try:infer(invalid)
        except ValueError:pass
        else:raise RuntimeError('Invalid logic grammar accepted')
    from deepthort_local.intelligence_contracts import diagnose
    assert diagnose('MEMORY_SELECT','{"keep":["N1"],"reason":"Relevant"}',['N1'])=={'codes':[]}
    assert 'enum' in diagnose('MEMORY_SELECT','{"keep":["invented"],"reason":"Relevant"}',['N1'])['codes']
    assert 'type' in diagnose('SENTINEL_MEMORY_CHALLENGE','{"checks":[{"id":"N1","basis":"OBSERVATION","direct":"true","compatible":true}]}',['N1'])['codes']
    assert 'coverage' in diagnose('SENTINEL_MEMORY_CHALLENGE','{"checks":[{"id":"N1","basis":"OBSERVATION","direct":true,"compatible":true},{"id":"N1","basis":"OBSERVATION","direct":true,"compatible":true}]}',['N1','N2'])['codes']
    from deepthort_local.intelligence_ontology import entail,proof
    data={'nodes':['A','B','C','D'],'edges':[{'id':'e1','from':'A','to':'B'},{'id':'e2','from':'B','to':'C'}],'source':'A','target':'C'}
    assert entail(**data)=={'entailed':True} and proof(**data)==['e1','e2']
    assert entail(**dict(data,target='D'))=={'entailed':False} and proof(**dict(data,target='D')) is None
    from deepthort_local.intelligence_unification import bind,expected
    pattern=[['owns',{'var':'owner'},'ship'],['commands',{'var':'owner'},{'var':'fleet'}]]
    ground=[['owns','player','ship'],['commands','player',['A','B']]]
    assert bind(pattern,ground)==expected(pattern,ground)=={'status':'matched','bindings':{'owner':'player','fleet':['A','B']}}
    wrong=[ground[0],['commands','other',['A','B']]]
    assert bind(pattern,wrong)==expected(pattern,wrong)=={'status':'no_match','bindings':{}}
    assert bind(['A'],['A'])=={'status':'matched','bindings':{}}
    from deepthort_local.intelligence_defaults import solve,checked_result
    defaults={'facts':['bird'],'rules':[{'then':'fly','if':['bird'],'unless':['injured']}],'query':'fly'}
    assert solve(**defaults)=={'with_query':['bird','fly'],'without_query':None}
    assert solve(**dict(defaults,facts=['bird','injured']))=={'with_query':None,'without_query':['bird','injured']}
    ambiguous={'facts':[],'rules':[{'then':'a','if':[],'unless':['b']},{'then':'b','if':[],'unless':['a']}],'query':'a'}
    assert checked_result(**ambiguous,result=solve(**ambiguous))['status']=='contingent'
    inconsistent={'facts':['a'],'rules':[{'then':None,'if':['a'],'unless':[]}],'query':'a'}
    assert solve(**inconsistent)=={'with_query':None,'without_query':None}
    from deepthort_local.intelligence_sat import solve as sat_solve,checked_result as sat_check
    def lit(atom,negated=False):return {'atom':atom,'negated':negated}
    sat={'variables':['A','B'],'clauses':[[lit('A')],[lit('A',True),lit('B')]],'query':'B'}
    assert sat_check(**sat,result=sat_solve(**sat))['status']=='entailed'
    free=dict(sat,clauses=[])
    assert sat_check(**free,result=sat_solve(**free))['status']=='contingent'
    impossible=dict(sat,clauses=[[lit('A')],[lit('A',True)]])
    assert sat_check(**impossible,result=sat_solve(**impossible))['status']=='inconsistent'
    negative=dict(sat,clauses=[[lit('B',True)]])
    assert sat_check(**negative,result=sat_solve(**negative))['status']=='negation_entailed'
    from deepthort_local.intelligence_relational import solve as relational_solve,expected as relational_expected
    query={'relations':{'owns':[['Alice','ship'],['Bob','station']], 'located':[['ship','sector'],['station','other']]},
           'goals':[{'relation':'owns','terms':[{'var':'owner'},{'var':'asset'}]},
                    {'relation':'located','terms':[{'var':'asset'},'sector']}],'select':['owner','asset']}
    assert relational_solve(**query)==relational_expected(**query)=={'columns':['owner','asset'],'rows':[['Alice','ship']]}
    empty=dict(query,relations=dict(query['relations'],located=[]))
    assert relational_solve(**empty)==relational_expected(**empty)=={'columns':['owner','asset'],'rows':[]}
    repeated={'relations':{'pair':[['A','B'],['A','A']]},
              'goals':[{'relation':'pair','terms':[{'var':'x'},{'var':'x'}]}],'select':['x']}
    assert relational_solve(**repeated)==relational_expected(**repeated)=={'columns':['x'],'rows':[['A']]}
    from deepthort_local.intelligence_datalog import solve as datalog_solve
    def atom(relation,*terms):return {'relation':relation,'terms':list(terms)}
    x,y,z=({'var':name} for name in ('x','y','z'))
    d={'relations':{'edge':{'arity':2,'facts':[['A','B'],['B','C'],['C','D']]},
                    'reach':{'arity':2,'facts':[]},'empty':{'arity':2,'facts':[]}},
       'rules':[{'head':atom('reach',x,y),'body':[atom('edge',x,y)]},
                {'head':atom('reach',x,z),'body':[atom('reach',x,y),atom('edge',y,z)]}],
       'query':'reach'}
    assert datalog_solve(**d)=={'rows':[['A','B'],['A','C'],['A','D'],['B','C'],['B','D'],['C','D']],'independent_closure_checked':True}
    assert datalog_solve(**dict(d,query='empty'))=={'rows':[],'independent_closure_checked':True}
    from deepthort_local.intelligence_planning import solve as plan_solve,checked_result as plan_check
    assert version('wheel')=='0.45.1'
    plan_spec={'facts':['raw','built','tested'],'initial':['raw'],'goal':['tested'],
               'actions':[{'name':'build','requires':['raw'],'adds':['built'],'removes':['raw']},
                          {'name':'test','requires':['built'],'adds':['tested'],'removes':[]}]}
    outcome=plan_solve(**plan_spec)
    assert outcome['plan']==['build','test'] and outcome['minimum_steps']==2
    assert plan_check(**plan_spec,result=outcome)['status']=='goal_reached'
    assert plan_solve(**dict(plan_spec,actions=[]))['plan'] is None
    assert plan_solve(**dict(plan_spec,goal=['raw']))['plan']==[]
    from deepthort_local.intelligence_plan_validation import validate_plan
    assert outcome['unified_planning_validation']=='verified'
    assert validate_plan(**plan_spec,plan=['test','build'])=='disagreement'
    assert validate_plan(**plan_spec,plan=['build'])=='disagreement'
    assert validate_plan(**dict(plan_spec,goal=['raw']),plan=[])=='verified'
    assert plan_solve(**dict(plan_spec,actions=[]))['unified_planning_validation']=='not_applicable'
    from deepthort_local.intelligence_simulation import solve as sim_solve,expected as sim_expected
    sim_jobs=[{'name':'A','arrival':0,'duration':4},{'name':'B','arrival':1,'duration':2},
              {'name':'C','arrival':1,'duration':3}]
    serial=sim_solve(1,sim_jobs);parallel=sim_solve(2,sim_jobs)
    assert serial==sim_expected(1,sim_jobs) and serial['finish']==9 and serial['total_wait']==8
    assert parallel==sim_expected(2,sim_jobs) and parallel['finish']==6 and parallel['total_wait']==2
    assert sim_solve(4,[])=={'jobs':[],'finish':0,'total_wait':0}
    from deepthort_local.intelligence_resource_optimization import solve as optimize_solve,checked as optimize_check
    optimization_jobs=[{'name':'A','arrival':0,'duration':2},{'name':'B','arrival':0,'duration':2},
                       {'name':'C','arrival':0,'duration':8}]
    optimum=optimize_check(2,optimization_jobs,optimize_solve(2,optimization_jobs))
    assert optimum['status']=='optimal' and optimum['schedule']['finish']==8 and optimum['fifo_finish']==10
    assert optimize_solve(2,[])=={'status':'optimal','schedule':[]}
    from deepthort_local.intelligence_calendar import solve as calendar_solve,expected as calendar_expected,parse_utc_due
    anchor=parse_utc_due('2024-01-31 08:00')
    leap=parse_utc_due('2024-02-29 08:00')
    march=parse_utc_due('2024-03-31 08:00')
    assert calendar_solve(anchor,anchor,1)=={'next_due_utc':leap}
    assert calendar_solve(anchor,leap,1)=={'next_due_utc':march}
    assert calendar_expected(anchor,leap,1)==march
    assert calendar_solve(anchor,parse_utc_due('2024-08-30 08:00'),2)=={'next_due_utc':parse_utc_due('2024-09-30 08:00')}
    from deepthort_local.intelligence_cron import solve as cron_solve,expected as cron_expected
    for expression,after,wanted in (
        ('0 8 * * 1-5','2024-02-02 08:00','2024-02-05 08:00'),
        ('*/15 * * * *','2024-02-01 08:00','2024-02-01 08:15'),
        ('0 0 29 2 *','2024-02-29 00:00','2028-02-29 00:00'),
        ('0 8 1 * 1','2024-02-01 08:00','2024-02-05 08:00')):
        epoch=parse_utc_due(after);due=parse_utc_due(wanted)
        assert cron_solve(expression,epoch)=={'next_due_utc':due}
        assert cron_expected(expression,epoch)==due
    from deepthort_local.intelligence_temporal import solve as time_solve,checked as time_check
    base=parse_utc_due('2026-12-01 00:00')
    for phrase,zone,expected_utc in (
        ('in 2 hours','UTC','2026-12-01 02:00'),
        ('tomorrow at 9 AM','Australia/Brisbane','2026-12-01 23:00')):
        outcome=time_solve(phrase,base,zone)
        assert outcome['due_utc']==parse_utc_due(expected_utc)
        assert time_check(phrase,base,zone,outcome)==outcome
    for phrase,zone,b in (
        ('03/04/2027','UTC',base),
        ('2027-03-14 02:30','America/New_York',base),
        ('2027-11-07 01:30','America/New_York',base)):
        try:time_solve(phrase,b,zone)
        except ValueError:pass
        else:raise AssertionError('Ambiguous local time was accepted')
    assert time_solve('in 2 hours',base,'local')['due_utc']>base
    from deepthort_local.intelligence_counterexamples import solve as property_solve,checked as property_check
    from deepthort_local.self_regression import outcomes
    weak="def _cross_allowed(row):\n    return row.get('mode')=='draft_plan' and row.get('project')=='example'"
    fixed="def _cross_allowed(row):\n    return bool(row.get('project')) and row.get('mode')=='draft_plan' and row.get('project')!='(general)'"
    assert all(x['passed'] for x in outcomes(weak))
    counterexample=property_solve(weak)
    assert counterexample['status']=='counterexample_found'
    assert property_check(weak,counterexample)['witness']['passed'] is False
    assert property_solve(fixed)=={'status':'no_counterexample_found','witness':None}
    from deepthort_local.intelligence_symbolic_counterexamples import solve as symbolic_search
    symbolic=property_check(weak,symbolic_search(weak))
    assert symbolic['status']=='counterexample_found' and symbolic['witness']['passed'] is False
    assert symbolic_search(fixed)=={'status':'no_counterexample_found','witness':None}
    from deepthort_local.intelligence_mode_planning_fixtures import symbolic_search as branching_symbolic_fixture
    branching_symbolic_fixture()
    from deepthort_local.intelligence_refactoring import solve as cst_solve
    original='total = 100\n# total\n def_placeholder = 0\n'.replace(' def_placeholder','def_placeholder')+'def compute(x):\n    total = x + 1\n    return len("é") + total  # total\n'
    locations=[{'line':5,'utf8_column':4},{'line':6,'utf8_column':len('    return len("é") + '.encode('utf-8'))}]
    wanted=original.replace('    total = x','    result = x').replace('+ total  # total','+ result  # total')
    assert cst_solve(original,'total','result',locations)=={'source':wanted,'matched':2}
    assert cst_solve(original.replace('\n','\r\n'),'total','result',locations)=={
        'source':wanted.replace('\n','\r\n'),'matched':2}
    from deepthort_local.intelligence_structural_source import solve as structural_solve,checked as structural_check
    source='const text = `function fake() {}`;\nfunction real() { return buy(3); }\n'
    parsed=structural_solve(source,'.js')
    assert {'name':'real','kind':'js_function','line':2,'signature':'js_function real'} in parsed['symbols']
    assert {'name':'buy','line':2} in parsed['references']
    assert not any(x['name']=='fake' for x in parsed['symbols'])
    assert structural_check(source,'.js',parsed)['parse']=='js_ast_grep'
    crlf_source=source.replace('\n','\r\n')
    assert structural_solve(crlf_source,'.js')==parsed
    assert structural_check(crlf_source,'.js',parsed)['parse']=='js_ast_grep'
    from deepthort_local.intelligence_mode_fixtures import structural
    structural()
    ts='interface Trade { amount: number; }\nfunction buy(amount: number) { return amount; }'
    assert any(x['name']=='Trade' for x in structural_solve(ts,'.ts')['symbols'])
    cs='public class Market { public int Buy(int amount) { return amount; } }'
    assert any(x['name']=='Buy' for x in structural_solve(cs,'.cs')['symbols'])
    from deepthort_local.intelligence_graph_constraints import solve as shacl_solve,expected as shacl_expected
    constraint_nodes=[{'id':'a','kind':'worker'},{'id':'b','kind':'artifact'},{'id':'c','kind':'worker'}]
    constraint_edges=[{'id':'e1','from':'a','to':'b','predicate':'produces'},{'id':'e2','from':'a','to':'c','predicate':'produces'}]
    rules=[{'id':'r1','source':'a','predicate':'produces','target_kind':'artifact','min_count':1,'max_count':1},
           {'id':'r2','source':'b','predicate':'produces','target_kind':None,'min_count':1,'max_count':None}]
    wanted={'conforms':False,'violations':[{'rule_id':'r1','constraint':'max_count'},
           {'rule_id':'r1','constraint':'target_kind'},{'rule_id':'r2','constraint':'min_count'}]}
    assert shacl_solve(constraint_nodes,constraint_edges,rules)==shacl_expected(constraint_nodes,constraint_edges,rules)==wanted
    assert shacl_solve(constraint_nodes,constraint_edges[:1],rules[:1])=={'conforms':True,'violations':[]}
    from deepthort_local.intelligence_vector_search import solve as vector_solve,verified_order as vector_check
    vector_rows=[{'id':'same','vector':[1.,0.]},{'id':'orthogonal','vector':[0.,1.]},{'id':'opposite','vector':[-1.,0.]}]
    vector_result=vector_solve([1.,0.],vector_rows)
    assert vector_check([1.,0.],vector_rows,vector_result)==['same','orthogonal','opposite']
    from deepthort_local.intelligence_units import solve as unit_solve,expected as unit_expected,UNITS
    for v,src,dst,u,want in [('32','degF','degC','9',5),('0','degC','K','1/2',0.5),
                              ('2','km','m','1/4',250),('273.15','K','degF','1',1.8),
                              ('1','m','cm','0',0)]:
        import math
        native=unit_solve(v,src,dst,u)
        assert native['status']=='converted' and math.isclose(native['uncertainty_magnitude'],want,rel_tol=2e-12,abs_tol=0.0)
    from fractions import Fraction
    import math
    # Check every declared native unit spelling against its exact SI factor,
    # including affine temperatures, compound units, and incompatible dimensions.
    canonical={}
    for unit,info in UNITS.items():canonical.setdefault(info[0],unit)
    for unit,info in UNITS.items():
        target=canonical[info[0]]
        for value in ('0','1','-40','123/7'):
            wanted=unit_expected(value,unit,target)
            native=unit_solve(value,unit,target)
            assert native['status']=='converted'
            assert math.isclose(native['magnitude'],float(Fraction(wanted['exact_value'])),rel_tol=2e-12,abs_tol=1e-9)
    assert unit_solve('1','kg','m')=={'status':'incompatible_dimensions'}
    assert unit_solve('1','K','delta_degC')=={'status':'incompatible_dimensions'}
    # Real existing reviewed project-suite coverage, not another application-wide test.
    import json,subprocess,tempfile
    from pathlib import Path
    from deepthort_local.integration_suite import review as coverage_review
    with tempfile.TemporaryDirectory() as td:
        project=Path(td).resolve();(project/'tests').mkdir()
        (project/'app.py').write_bytes(b'def choose(flag):\n    if flag:\n        return 1\n    return 0\n')
        (project/'tests'/'test_app.py').write_bytes(b'import unittest\nfrom app import choose\nclass T(unittest.TestCase):\n def test_choose(self): self.assertEqual(choose(True),1)\n')
        plan=coverage_review(project,'tests',coverage=True)
        script=Path(__file__).resolve().parent/'deepthort_local'/'integration_suite.py'
        result=subprocess.run([sys.executable,'-I','-B',str(script),'--root',str(project),'--plan',json.dumps(plan)],
                              cwd=project,check=True,capture_output=True,text=True,timeout=30)
        report=json.loads(result.stdout.splitlines()[-1])
        assert report['counts']['run']==1 and report['status']=='passed'
        assert report['coverage']['branch_coverage'] and report['coverage']['branch_percent']==50.0
    # Exercise generated properties against actual approved disposable project
    # code using the existing suite runner and named pass/failure evidence.
    from deepthort_local.integration_suite import review as property_review
    from deepthort_local.test_execution_trace import named_results
    with tempfile.TemporaryDirectory() as td:
        project=Path(td).resolve();(project/'tests').mkdir()
        source=project/'arithmetic.py'
        test=project/'tests'/'test_property.py'
        test.write_bytes(b'import unittest\nfrom hypothesis import given,settings,strategies as st\nfrom arithmetic import doubled\nclass T(unittest.TestCase):\n @settings(max_examples=20,derandomize=True,database=None)\n @given(st.integers(min_value=-20,max_value=20))\n def test_double(self,value): self.assertEqual(doubled(value),value+value)\n')
        script=Path(__file__).resolve().parent/'deepthort_local'/'integration_suite.py'
        for correct in (True,False):
            source.write_bytes(b'def doubled(value): return value*2\n' if correct else b'def doubled(value): return value\n')
            plan=property_review(project,'tests')
            completed=subprocess.run([sys.executable,'-I','-B',str(script),'--root',str(project),'--plan',json.dumps(plan)],
                                     cwd=project,capture_output=True,text=True,timeout=30)
            report=json.loads(completed.stdout.splitlines()[-1])
            assert report['counts']['run']==1 and report['source_stable']
            assert (completed.returncode==0)==correct
            assert report['status']==('passed' if correct else 'failed')
            assert named_results(completed.stderr.splitlines())=={'test_property.T.test_double':'passed' if correct else 'failed'}
            if not correct:assert 'Falsifying example' in completed.stderr
    from deepthort_local.intelligence_coverage import baseline as coverage_baseline,collector,observation,checked_receipt
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp);scope=root/'deepthort_local';scope.mkdir()
        source=scope/'fixture.py'
        program='def choose(flag):\n    if flag:\n        return 1\n    return 0\n'
        source.write_bytes(program.encode())
        before=coverage_baseline(root)
        cov=collector(root);cov.start()
        try:
            namespace={}
            exec(compile(program,str(source),'exec'),namespace)
            assert namespace['choose'](True)==1
        finally:cov.stop()
        observed=observation(cov,root,before)
        assert checked_receipt(observed,root,before)==observed
        row=next(r for r in observed['files'] if r['path']=='deepthort_local/fixture.py')
        assert row['missing_lines']==[4] and row['branches']==2 and row['branches_taken']==1
    from deepthort_local.intelligence_sparse_recall import score as sparse_score,compare as sparse_compare
    from rank_bm25 import BM25Plus
    corpus=[[],['ship','ship','engine'],['engine'],['other','ship']]
    queries=[['ship','engine'],['missing'],['ship','ship'],['engine']]
    references=[BM25Plus(corpus).get_scores(q) for q in queries]
    assert sparse_compare(references,sparse_score(corpus,queries))
    comparison=rank('engine ship',[{'id':'A','observation':''},{'id':'B','observation':'ship ship engine'},{'id':'C','observation':'engine'}])
    assert comparison['sparse_comparison']=='verified' and comparison['order'][0]=='B'
    assert rank('fonetic',phonetic)['sparse_comparison']=='verified'
    if sys.platform=='win32':
        from deepthort_local.intelligence_windows_controls import solve as control_solve
        from deepthort_local.gui_operation import Windows
        import os
        import win32gui
        import win32con
        # Hidden, local, disposable built-in controls; no external app or global input.
        handles=[]
        try:
            top=win32gui.CreateWindow('Static','',win32con.WS_OVERLAPPED,0,0,100,100,0,0,0,None)
            handles.append(top)
            container=win32gui.CreateWindow('Static','',win32con.WS_CHILD,0,0,90,90,top,101,0,None)
            handles.append(container)
            edit=win32gui.CreateWindow('Edit','',win32con.WS_CHILD,0,0,80,20,container,102,0,None)
            handles.append(edit)
            pid=os.getpid();backend=Windows()
            chain=backend.resolve_chain(top,pid,[101],102)
            assert chain[-1]['handle']==edit
            assert control_solve(pid,top,chain)=={'matches':True}
            wrong=[dict(chain[0]),dict(chain[1],control_id=103)]
            assert control_solve(pid,top,wrong)=={'matches':False}
            assert backend.set_text(container,pid,102,'DeepThor fixture',still_owned=lambda p:p==pid)
        finally:
            for handle in reversed(handles):
                if win32gui.IsWindow(handle):win32gui.DestroyWindow(handle)
    from deepthort_local.intelligence_numerical import solve as numerical_solve,compare as numerical_compare
    for matrix,rhs,expected in (
            ([['2','1'],['1','-1']],['7','2'],['3','1']),
            ([['0','1'],['1','0']],['5','2'],['2','5']),
            ([['3']],['1'],['1/3'])):
        assert numerical_compare(expected,numerical_solve(matrix,rhs))=='verified'
    sensitive=numerical_solve([['1','0'],['0','1/1000000000000']],['1','1/1000000000000'])
    assert numerical_compare(['1','1'],sensitive)=='ill_conditioned' and sensitive['condition_number_2']>=1e11
    from deepthort_local.intelligence_change_points import solve as change_solve
    assert change_solve(['0']*12+['10']*12,{'count':1,'min_segment':4})=={'points':[12]}
    assert change_solve(['5']*24,{'count':1,'min_segment':4})=={'points':[]}
    from deepthort_local.intelligence_change_points import filter_gain
    from fractions import Fraction
    step=['0']*12+['10']*12
    candidates=change_solve(step,{'count':2,'min_segment':4,'min_gain_fraction':'1/10'})['points']
    assert filter_gain(step,candidates,Fraction(1,10))[0]==[12]
    from deepthort_local.intelligence_lexical_similarity import suggest
    assert suggest(['rendering'],['render','document'])=={'rendering':'render'}
    assert suggest(['rendering'],['render','rendered'])=={}
    assert expand(['rendering'],['render','document'])=={'suggestions':{'rendering':'render'}}
    from deepthort_local.intelligence_sequential_drift import solve as drift_solve,checked as drift_check
    drift_spec={'delta':'1/500'}
    stream=['0']*256+['1']*256
    detected=drift_check(drift_solve(stream,drift_spec),len(stream))
    assert detected and all(256<i<=512 for i in detected)
    assert drift_solve(['0']*512,drift_spec)=={'signals':[]}
    assert drift_solve(stream[:256],drift_spec)=={'signals':[]}
    assert drift_solve(stream[:384],drift_spec)['signals']==[i for i in detected if i<=384]
    from deepthort_local.intelligence_wordnet import smoke as wordnet_smoke
    wordnet_smoke()
    from deepthort_local.intelligence_word_senses import smoke as senses_smoke
    senses_smoke()
    from deepthort_local.intelligence_capacity_study import solve as study_solve,checked as study_check
    study_spec={'candidates':[1,2,3],'deadline':10}
    study_result=study_check(3,optimization_jobs,study_spec,study_solve(3,optimization_jobs,study_spec))
    assert study_result['selected']['capacity']==2 and study_result['all_supplied_candidates_checked']
    assert study_result['pareto_backend']=='pymoo_verified'
    from deepthort_local.intelligence_capacity_study import pymoo_indices
    pareto_fixture=[{'capacity':1,'finish':2**60+1,'total_wait':9},
                    {'capacity':2,'finish':2**60,'total_wait':8},
                    {'capacity':3,'finish':2**60,'total_wait':8},
                    {'capacity':4,'finish':2**60-1,'total_wait':7}]
    assert pymoo_indices(pareto_fixture)==[0,1,3]
    print('Pymoo native nondominated sorting and exact host comparison passed',flush=True)
    impossible={'candidates':[1,2,3],'deadline':7}
    assert study_check(3,optimization_jobs,impossible,study_solve(3,optimization_jobs,impossible))['status']=='deadline_unmet'
    from deepthort_local.intelligence_browser_replay import smoke as browser_smoke
    browser_smoke(ROOT)
    from deepthort_local.intelligence_bayesian import solve as bayes_solve,checked as bayes_check
    bayes={'nodes':[{'name':'fault','parents':[],'p_true':['1/10']},
                    {'name':'signal','parents':['fault'],'p_true':['1/5','4/5']}],
           'evidence':{'signal':1},'query':'fault'}
    assert bayes_check(bayes,bayes_solve(bayes))['posterior']=='4/13'
    both={'nodes':bayes['nodes']+[{'name':'alarm','parents':['fault','signal'],
                    'p_true':['0','1/3','2/3','1']}],
          'evidence':{'alarm':1,'signal':1},'query':'fault'}
    assert bayes_check(both,bayes_solve(both))['posterior']=='4/7'
    impossible={'nodes':[{'name':'fault','parents':[],'p_true':['0']}],
                'evidence':{'fault':1},'query':'fault'}
    assert bayes_check(impossible,bayes_solve(impossible))['status']=='impossible_evidence'
    print('pyAgrum Bayesian evidence and exact independent enumeration passed',flush=True)
    from deepthort_local.intelligence_bayesian import solve_backends,checked_backends
    assert version('pgmpy')=='1.1.2'
    paired=checked_backends(bayes,solve_backends(bayes))
    assert paired['posterior']=='4/13' and paired['verified_backends']==['pyAgrum','pgmpy']
    assert checked_backends(both,solve_backends(both))['posterior']=='4/7'
    ordered=dict(both,evidence={'fault':0,'signal':1},query='alarm')
    assert checked_backends(ordered,solve_backends(ordered))['posterior']=='1/3'
    assert checked_backends(impossible,solve_backends(impossible))['status']=='impossible_evidence'
    print('pgmpy local variable elimination and both exact Bayesian comparisons passed',flush=True)
    from deepthort_local.intelligence_causal import solve as causal_solve,checked as causal_check
    import numpy as np
    rng=np.random.default_rng(192)
    a,b,noise=rng.normal(size=(3,4000))
    c=a+b+noise*.7
    causal={'variables':['A','B','C'],'rows':np.column_stack((a,b,c)).tolist(),'alpha':.001}
    discovered=causal_check(causal,causal_solve(causal))
    assert {(e['source'],e['target'],e['kind']) for e in discovered['edges']}=={
        ('A','C','directed_hypothesis'),('B','C','directed_hypothesis')}
    assert not discovered['causal_claim_verified']
    print('causal-learn local PC-stable known collider fixture passed',flush=True)
    from deepthort_local.intelligence_google import solve as google_solve,checked as google_check
    google_spec={'folder_id':'root','limit':7}
    google_path=google_check(google_spec,google_solve(google_spec))
    assert google_path.startswith('/files?') and 'pageSize=7' in google_path
    print('Google API client bundled static Drive discovery request passed; no network or credentials',flush=True)
    from deepthort_local.intelligence_linguistic import solve as linguistic_solve,checked as linguistic_check,break_ties
    sample="Don't delete café. Keep the source."
    linguistic=linguistic_check(sample,linguistic_solve(sample))
    assert [r['text'] for r in linguistic['sentences']]==["Don't delete café.","Keep the source."]
    assert any(r['text']=="n't" for r in linguistic['tokens'])
    assert not linguistic['model_loaded']
    order,kind=break_ties(['A','B'],{'A':(0,-1.),'B':(0,-1.)},
        {'A':'Keep. Source.','B':'Keep source.'},{'keep','source'})
    assert order==['B','A'] and kind=='reordered_equal_scores'
    from deepthort_local.recall_ranking import rank as recall_rank
    recall=recall_rank('keep source',[{'id':'A','observation':'Keep. Source.'},{'id':'B','observation':'Keep source.'}])
    assert recall['order']==['B','A'] and recall['linguistic_comparison']=='reordered_equal_scores'
    print('spaCy native source spans, contraction and scoped recall tie-break passed',flush=True)
    dspy_smoke()
    from importlib.metadata import version
    import click
    import yaml
    assert version('click')=='8.4.2' and version('libcst')=='1.9.0'
    assert yaml.safe_load('keep: true')=={'keep':True}
    if sys.version_info[:2]==(3,13):
        import yaml_ft
        assert version('PyYAML-ft')=='8.0.0'
        assert yaml_ft.safe_load('keep: true')=={'keep':True}
        assert yaml.__name__!=yaml_ft.__name__
    from deepthort_local.intelligence_mutation import run_fixture
    mutation=run_fixture()
    assert mutation['status']=='observed' and mutation['newly_detected']
    assert mutation['source_integrity_verified'] and mutation['fixture_only']
    assert mutation['strong_killed']>mutation['weak_killed'] and not mutation['production_changed']
    from deepthort_local.intelligence_mutation import run_project, SOURCE, STRONG_TEST
    from deepthort_local.integration_suite import review
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory(prefix='triad-mutation-review-') as td:
        project=Path(td);(project/'tests').mkdir()
        (project/'sample.py').write_bytes(SOURCE.encode('utf-8'))
        (project/'tests'/'test_sample.py').write_bytes(STRONG_TEST.encode('utf-8'))
        observed=run_project(project,review(project,'tests',mutation_target='sample.py'))
        assert observed['status']=='observed' and observed['killed']>0 and observed['source_stable']
        assert (project/'sample.py').read_bytes()==SOURCE.encode('utf-8')
    print('mutmut Windows spawn fixture passed with actual stronger-test mutation detection; source intact',flush=True)
    from deepthort_local.intelligence_api_contract import compare as api_compare,generated_check
    comparison=api_compare()
    assert comparison['status']=='observed' and comparison['fixture_only']
    assert comparison['evidence']['invalid']['result']=='schema_violation'
    generated=generated_check()
    from deepthort_local.intelligence_api_contract import generate_reviewed_get_cases
    project_contract={'title':'Project GET verification','version':'1','endpoints':[
        {'path':'/items/{item}','method':'get','id':'item','summary':'Read item','request':[],
         'response':[],'status':200}]}
    project_generated=generate_reviewed_get_cases(project_contract,'item',{'item':['one','two']},18080)
    assert project_generated['requests_executed']==0 and project_generated['domain_size']==2
    assert project_generated['generated_cases']>=1 and project_generated['generated_cases']<=2
    assert all(c['path'] in ('/items/one','/items/two') for c in project_generated['spec']['cases'])
    assert generated['generated_cases']>=2 and generated['distinct_inputs']>=2
    assert generated['fixture_only'] and not generated['production_changed']
    print('Schemathesis native WSGI response schema negative control and generated cases passed',flush=True)
    from deepthort_local.intelligence_mode_identity import scoped_identity,ROOTS as MODE_ROOTS
    manifest=(ROOT/'requirements-intelligence.txt').read_text('utf-8')
    for mode in MODE_ROOTS:
        identity=scoped_identity(mode,manifest)
        assert identity['status']=='metadata_consistent', (mode,identity)
        print('Scoped dependency metadata identity verified: '+mode,flush=True)
    from deepthort_local.intelligence_mode_fixtures import run_fixture as independent_fixture
    # Browser readiness needs a live capped disposable browser. Aggregate
    # package smoke may run uncapped in CI, or on an owner without Chromium.
    # Its separate Playwright smoke ran above; mandatory capped CI dispatch
    # verifies browser readiness and receipt reuse in ci_independent_runtime.
    # Never fabricate a successful browser readiness receipt here.
    for mode in MODE_ROOTS:
        if mode=='--browser-form-replay':
            print('Browser independent readiness deferred to capped disposable dispatch',flush=True)
            continue
        evidence=independent_fixture(mode)
        assert evidence=={'mode':mode,'status':'passed','fixture_only':True}, evidence
        print('Independent native operation fixture passed: '+mode,flush=True)
    # Use a disposable binding root with actual current native package metadata
    # and fixture execution. Do not write an installed application receipt in CI.
    from deepthort_local.intelligence_mode_readiness import ensure as ensure_mode
    from deepthort_local.intelligence_mode_receipts import COMMON,SOURCES
    from deepthort_local.triad_profiles import runtime_path,RUNTIME_VERSION
    import tempfile
    import shutil
    import json
    from pathlib import Path
    with tempfile.TemporaryDirectory() as temporary:
        fixture_root=Path(temporary)
        for name in set(COMMON).union(*(set(paths) for paths in SOURCES.values()),{'requirements-intelligence.txt'}):
            destination=fixture_root/name
            destination.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(ROOT/name,destination)
        executable=runtime_path(fixture_root)
        executable.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(sys.executable,executable)
        (fixture_root/'runtime/openvino-verified.json').write_text(
            json.dumps({'version':RUNTIME_VERSION,'fixture_only':True}),encoding='utf-8')
        for mode in MODE_ROOTS:
            if mode=='--browser-form-replay':continue
            assert ensure_mode(fixture_root,mode)['evidence']=='new_verified_fixture'
            assert ensure_mode(fixture_root,mode)['evidence']=='reused_verified_fixture'
            print('Independent native receipt refresh and reuse verified: '+mode,flush=True)
    print('All pinned intelligence library smoke fixtures executed, including Wn local lexicon import',flush=True)
def dspy_smoke(*,formatter=None):
    import json
    from deepthort_local.intelligence_dspy import format_case,checked_messages,compare_role
    from deepthort_local.intelligence_evaluation import cases,SEEDS
    formatter=formatter or format_case
    _,_,dspy_rows=cases('janus')
    messages=checked_messages(formatter(SEEDS['janus'],dspy_rows[0]['input']),dspy_rows[0]['input'])
    assert messages[0]['role']=='system' and 'result' in messages[0]['content']
    # The callback is an offline synthetic fixture, not evidence of model inference.
    dspy_replies=iter(reply for row in dspy_rows for reply in
        (json.dumps(row['expected']),json.dumps({'result':row['expected']})))
    dspy_comparison=compare_role('janus',lambda role,instruction,prompt:next(dspy_replies),format_prompt=formatter)
    assert dspy_comparison['native_requests']==6
    assert dspy_comparison['baseline_mean']==dspy_comparison['structured_mean']==1.0
    assert not dspy_comparison['production_changed']
    print('DSPy native JSONAdapter local signature and paired evaluation fixture passed; no LM provider',flush=True)
    return dspy_comparison

def main():
    import json
    args=sys.argv[1:]
    if len(args)==2 and args[0] in ('--independent-mode','--aggregate-mode'):
        from deepthort_local.intelligence_mode_readiness import ensure,runtime_read_guard,mode_refresh_guard
        from deepthort_local.intelligence_runtime import MODES
        from deepthort_local.intelligence_plugins import installed
        from deepthort_local.triad_job import verify_root_cap
        mode=args[1]
        if mode not in MODES:raise ValueError('Unknown intelligence operation')
        verify_root_cap()
        with runtime_read_guard(ROOT):
            if args[0]=='--independent-mode' or not installed(ROOT):
                with mode_refresh_guard(ROOT,mode):
                    ensure(ROOT,mode)
            dispatch([mode])
        return
    dispatch(args)

def dispatch(args):
    import json
    if args==['--prepare-lexicon']:
        from deepthort_local.triad_job import verify_root_cap
        from deepthort_local.intelligence_wordnet import prepare
        verify_root_cap();prepare(ROOT);return
    if args==['--smoke']:
        smoke();return
    if args==['--symbolic']:
        from deepthort_local.symbolic_reasoning import examine
        data=json.load(sys.stdin)
        print(json.dumps(examine(data['tasks'],data['requirements'])),flush=True);return
    if args==['--mathematical']:
        from deepthort_local.mathematical_reasoning import solve_linear
        data=json.load(sys.stdin)
        print(json.dumps(solve_linear(data['coefficients'],data['constants'])),flush=True);return
    if args==['--relationships']:
        from deepthort_local.graph_reasoning import relationships
        data=json.load(sys.stdin)
        print(json.dumps(relationships(data['nodes'],data['edges'],data['source'],data['target'])),flush=True);return
    if args==['--rank-recall']:
        from deepthort_local.recall_ranking import rank
        data=json.load(sys.stdin)
        print(json.dumps(rank(data['query'],data['records'])),flush=True);return
    if args==['--rules']:
        from deepthort_local.rule_reasoning import deduce
        data=json.load(sys.stdin)
        print(json.dumps(deduce(data['facts'],data['rules'],data['query'])),flush=True);return
    if args==['--fuzzy-vocabulary']:
        from deepthort_local.intelligence_vocabulary import expand
        data=json.load(sys.stdin)
        print(json.dumps(expand(data['words'],data['vocabulary'])),flush=True);return
    if args==['--rule-text']:
        from deepthort_local.intelligence_grammar import infer
        data=json.load(sys.stdin)
        print(json.dumps(infer(data['text'])),flush=True);return
    if args==['--memory-contract-feedback']:
        from deepthort_local.intelligence_contracts import diagnose
        data=json.load(sys.stdin)
        print(json.dumps(diagnose(data['role'],data['answer'],data['offered'])),flush=True);return
    if args==['--ontology']:
        from deepthort_local.intelligence_ontology import entail
        data=json.load(sys.stdin)
        print(json.dumps(entail(data['nodes'],data['edges'],data['source'],data['target'])),flush=True);return
    if args==['--unification']:
        from deepthort_local.intelligence_unification import bind
        data=json.load(sys.stdin)
        print(json.dumps(bind(data['pattern'],data['ground'])),flush=True);return
    if args==['--default-logic']:
        from deepthort_local.intelligence_defaults import solve
        data=json.load(sys.stdin)
        print(json.dumps(solve(data['facts'],data['rules'],data['query'])),flush=True);return
    if args==['--boolean-constraints']:
        from deepthort_local.intelligence_sat import solve
        data=json.load(sys.stdin)
        print(json.dumps(solve(data['variables'],data['clauses'],data['query'])),flush=True);return
    if args==['--relational-query']:
        from deepthort_local.intelligence_relational import solve
        data=json.load(sys.stdin)
        print(json.dumps(solve(data['relations'],data['goals'],data['select'])),flush=True);return
    if args==['--datalog-query']:
        from deepthort_local.intelligence_datalog import solve
        data=json.load(sys.stdin)
        print(json.dumps(solve(data['relations'],data['rules'],data['query'])),flush=True);return
    if args==['--action-plan']:
        from deepthort_local.intelligence_planning import solve
        data=json.load(sys.stdin)
        print(json.dumps(solve(data['facts'],data['initial'],data['goal'],data['actions'])),flush=True);return
    if args==['--browser-form-replay']:
        from deepthort_local.intelligence_browser_replay import solve
        data=json.load(sys.stdin)
        print(json.dumps(solve(data['port'],data['path'],data['rows'])),flush=True);return
    if args==['--api-get-cases']:
        from deepthort_local.intelligence_api_contract import generate_reviewed_get_cases
        data=json.load(sys.stdin)
        print(json.dumps(generate_reviewed_get_cases(**data)),flush=True);return
    if args==['--google-drive-list-plan']:
        from deepthort_local.intelligence_google import solve
        data=json.load(sys.stdin)
        print(json.dumps(solve(data)),flush=True);return
    if args==['--causal-discovery']:
        from deepthort_local.intelligence_causal import solve
        data=json.load(sys.stdin)
        print(json.dumps(solve(data)),flush=True);return
    if args==['--bayesian-query']:
        from deepthort_local.intelligence_bayesian import solve_backends
        data=json.load(sys.stdin)
        print(json.dumps(solve_backends(data)),flush=True);return
    if args==['--capacity-study']:
        from deepthort_local.intelligence_capacity_study import solve
        data=json.load(sys.stdin)
        print(json.dumps(solve(data['capacity'],data['jobs'],data['spec'])),flush=True);return
    if args==['--resource-optimization']:
        from deepthort_local.intelligence_resource_optimization import solve
        data=json.load(sys.stdin)
        print(json.dumps(solve(data['capacity'],data['jobs'])),flush=True);return
    if args==['--resource-simulation']:
        from deepthort_local.intelligence_simulation import solve
        data=json.load(sys.stdin)
        print(json.dumps(solve(data['capacity'],data['jobs'])),flush=True);return
    if args==['--calendar-recurrence']:
        from deepthort_local.intelligence_calendar import solve
        data=json.load(sys.stdin)
        print(json.dumps(solve(data['anchor'],data['after'],data['months'])),flush=True);return
    if args==['--cron-recurrence']:
        from deepthort_local.intelligence_cron import solve
        data=json.load(sys.stdin)
        print(json.dumps(solve(data['expression'],data['after'])),flush=True);return
    if args==['--parse-schedule-time']:
        from deepthort_local.intelligence_temporal import solve
        data=json.load(sys.stdin)
        print(json.dumps(solve(data['text'],data['base'],data['zone'])),flush=True);return
    if args==['--symbolic-counterexample']:
        from deepthort_local.intelligence_symbolic_counterexamples import solve
        data=json.load(sys.stdin)
        print(json.dumps(solve(data['source'])),flush=True);return
    if args==['--predicate-counterexample']:
        from deepthort_local.intelligence_counterexamples import solve
        data=json.load(sys.stdin)
        print(json.dumps(solve(data['source'])),flush=True);return
    if args==['--verify-refactoring']:
        from deepthort_local.intelligence_refactoring import solve
        data=json.load(sys.stdin)
        print(json.dumps(solve(data['source'],data['old'],data['new'],data['locations'])),flush=True);return
    if args==['--structural-source']:
        from deepthort_local.intelligence_structural_source import solve
        data=json.load(sys.stdin)
        print(json.dumps(solve(data['source'],data['suffix'])),flush=True);return
    if args==['--graph-constraints']:
        from deepthort_local.intelligence_graph_constraints import solve
        data=json.load(sys.stdin)
        print(json.dumps(solve(data['nodes'],data['edges'],data['rules'])),flush=True);return
    if args==['--vector-search']:
        from deepthort_local.intelligence_vector_search import solve
        data=json.load(sys.stdin)
        print(json.dumps(solve(data['query'],data['records'])),flush=True);return
    if args==['--unit-conversion']:
        from deepthort_local.intelligence_units import solve
        data=json.load(sys.stdin)
        print(json.dumps(solve(data['value'],data['source'],data['target'],data.get('uncertainty'))),flush=True);return
    if args==['--windows-control-identity']:
        from deepthort_local.intelligence_windows_controls import solve
        data=json.load(sys.stdin)
        print(json.dumps(solve(data['pid'],data['top'],data['chain'])),flush=True);return
    if args==['--scientific-linear-check']:
        from deepthort_local.intelligence_numerical import solve
        data=json.load(sys.stdin)
        print(json.dumps(solve(data['matrix'],data['rhs']),allow_nan=False),flush=True);return
    if args==['--sequential-drift']:
        from deepthort_local.intelligence_sequential_drift import solve
        data=json.load(sys.stdin)
        print(json.dumps(solve(data['values'],data['spec'])),flush=True);return
    if args==['--change-points']:
        from deepthort_local.intelligence_change_points import solve
        data=json.load(sys.stdin)
        print(json.dumps(solve(data['values'],data['spec'])),flush=True);return
    if len(args)==3 and args[0]=='--evaluate':
        from deepthort_local.triad_job import verify_root_cap
        from deepthort_local.intelligence_evaluation import broker_evaluate
        verify_root_cap()
        folder=Path(args[2]).resolve(strict=True)
        result=broker_evaluate(args[1],folder)
        target=folder/'evaluation.json'
        with target.open('x',encoding='utf-8') as out:json.dump(result,out,ensure_ascii=False,indent=2)
        return
    raise SystemExit('Use --smoke, --symbolic, --mathematical, --relationships or --evaluate ROLE FOLDER')
if __name__=='__main__':main()
