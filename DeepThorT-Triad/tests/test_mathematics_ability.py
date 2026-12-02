import json
import tempfile
import unittest
from pathlib import Path
from deepthort_local.mathematics import calculate,review,execute
def n(x):return {'number':x}
def op(name,a,b):return {'op':name,'args':[a,b]}
X={'variable':'x'}
class MathTests(unittest.TestCase):
    def test_exact_arithmetic(self):
        r=calculate({'expression':op('add',n('0.1'),n('1/3'))})
        self.assertEqual(r['result'],'13/30')
    def test_equations(self):
        r=calculate({'left':op('add',op('multiply',n('3'),X),n('1')),'right':n('8')})
        self.assertEqual(r['solution'],'7/3');self.assertEqual(r['left_at_solution'],'8')
        self.assertEqual(calculate({'left':X,'right':X})['solution'],'all_rationals')
        self.assertEqual(calculate({'left':X,'right':op('add',X,n('1'))})['solution'],'none')
    def test_invalid_and_bounds(self):
        for spec in ({'expression':op('divide',n('1'),n('0'))},{'left':op('multiply',X,X),'right':n('4')},{'expression':n('1e5')},{'expression':X}):
            with self.assertRaises(ValueError):calculate(spec)
        deep=n('1')
        for _ in range(18):deep=op('add',deep,n('1'))
        with self.assertRaises(ValueError):calculate({'expression':deep})
    def test_simultaneous_equations_use_local_library_and_verify_result(self):
        from unittest.mock import patch
        spec={'linear_system':{'coefficients':[[2,1],[1,-1]],'constants':[5,1]}}
        good={'status':'unique','values':['2','1'],'verified_by_substitution':True}
        with patch('deepthort_local.intelligence_runtime.invoke',return_value=good) as run:
            result=calculate(spec)
            self.assertTrue(result['independent_substitution_verified'])
            run.assert_called_once_with('--mathematical',spec['linear_system'])
        with patch('deepthort_local.intelligence_runtime.invoke',return_value=dict(good,values=['3','1'])):
            with self.assertRaisesRegex(ValueError,'independent substitution'):
                calculate(spec)
        with self.assertRaises(ValueError):
            calculate({'linear_system':{'coefficients':[['arbitrary code']],'constants':[1]}})
    def test_rule_deduction_uses_local_backend_and_verifies_evidence(self):
        from unittest.mock import patch
        from deepthort_local.rule_reasoning import expected_deduction
        data={'facts':['A'],'rules':[{'if':['A'],'then':'B'},{'if':['B'],'then':'C'}],'query':'C'}
        expected=expected_deduction(**data)
        self.assertEqual(expected['status'],'entailed')
        self.assertEqual(expected['derived'],['B','C'])
        self.assertFalse(expected['claims_verified'])
        with patch('deepthort_local.intelligence_runtime.invoke',return_value=expected) as run:
            result=calculate({'rule_query':data})
            self.assertEqual(result['result'],expected)
            run.assert_called_once_with('--rules',data)
        with patch('deepthort_local.intelligence_runtime.invoke',return_value=dict(expected,status='not_entailed')):
            with self.assertRaisesRegex(ValueError,'independent verification'):
                calculate({'rule_query':data})
        self.assertEqual(expected_deduction([],data['rules'],'C')['status'],'not_entailed')
        with self.assertRaises(ValueError):
            calculate({'rule_query':dict(data,rules=[{'raw':'arbitrary'}])})
    def test_text_logic_preserves_names_and_verifies_native_result(self):
        from unittest.mock import patch
        from deepthort_local.intelligence_grammar import expected_inference
        text='fact "owner player"\nfact "ready"\nif "owner player" and "ready" then "valid"\nquery "valid"'
        expected=expected_inference(text)
        self.assertEqual(expected['parsed']['facts'],['owner player','ready'])
        self.assertEqual(expected['deduction']['status'],'entailed')
        with patch('deepthort_local.intelligence_runtime.invoke',return_value=expected) as run:
            result=calculate({'rule_text':text})
            self.assertEqual(result['result'],expected)
            run.assert_called_once_with('--rule-text',{'text':text})
        wrong=dict(expected,parsed=dict(expected['parsed'],query='other'))
        with patch('deepthort_local.intelligence_runtime.invoke',return_value=wrong):
            with self.assertRaisesRegex(ValueError,'independent verification'):
                calculate({'rule_text':text})
        for bad in ('fact "A"\nquery "A"\nquery "B"','fact "A"; exec()','fact "A"\nfact "A"\nquery "A"','query "A"\nunknown "B"'):
            with self.assertRaises(ValueError):calculate({'rule_text':bad})

    def test_unification_consistency_and_independent_evidence(self):
        from unittest.mock import patch
        from deepthort_local.intelligence_unification import expected
        spec={'pattern':[['owns',{'var':'owner'},'ship'],['commands',{'var':'owner'},{'var':'fleet'}]],
              'ground':[['owns','player','ship'],['commands','player',['A','B']]]}
        good={'status':'matched','bindings':{'owner':'player','fleet':['A','B']}}
        self.assertEqual(expected(**spec),good)
        with patch('deepthort_local.intelligence_runtime.invoke',return_value=good) as run:
            result=calculate({'unification_query':spec})
            self.assertEqual(result['result'],good)
            self.assertFalse(result['claims_verified'])
            self.assertFalse(result['authority'])
            run.assert_called_once_with('--unification',spec)
        with patch('deepthort_local.intelligence_runtime.invoke',return_value={'status':'matched','bindings':{'owner':'wrong'}}):
            with self.assertRaisesRegex(ValueError,'independent binding'):calculate({'unification_query':spec})
        bad=dict(spec,ground=[spec['ground'][0],['commands','other',['A','B']]])
        self.assertEqual(expected(**bad),{'status':'no_match','bindings':{}})
        for invalid in (dict(spec,ground=[{'var':'x'}]),dict(spec,pattern=[{'eval':'code'}])):
            with self.assertRaises(ValueError):calculate({'unification_query':invalid})

    def test_default_logic_witnesses_and_revisable_conclusions(self):
        from unittest.mock import patch
        from deepthort_local.intelligence_defaults import stable_witness,checked_result
        spec={'facts':['bird'],'rules':[{'then':'fly','if':['bird'],'unless':['injured']}],'query':'fly'}
        good={'with_query':['bird','fly'],'without_query':None}
        with patch('deepthort_local.intelligence_runtime.invoke',return_value=good) as run:
            r=calculate({'default_logic':spec})['result']
            self.assertEqual(r['status'],'necessary_in_solver_models')
            self.assertFalse(r['absence_independently_proven'])
            self.assertFalse(r['authority'])
            run.assert_called_once_with('--default-logic',spec)
        revised=dict(spec,facts=['bird','injured'])
        self.assertFalse(stable_witness(**revised,witness=['bird','injured','fly'],positive=True))
        self.assertTrue(stable_witness(**revised,witness=['bird','injured'],positive=False))
        with patch('deepthort_local.intelligence_runtime.invoke',return_value={'with_query':['bird'],'without_query':None}):
            with self.assertRaisesRegex(ValueError,'stable-model'):calculate({'default_logic':spec})
        alternatives={'facts':[],'rules':[{'then':'a','if':[],'unless':['b']},{'then':'b','if':[],'unless':['a']}],'query':'a'}
        self.assertEqual(checked_result(**alternatives,result={'with_query':['a'],'without_query':['b']})['status'],'contingent')
        with self.assertRaises(ValueError):calculate({'default_logic':dict(spec,rules=[{'raw':'arbitrary'}])})

    def test_boolean_constraints_check_exact_witness_and_cross_check(self):
        from unittest.mock import patch
        from deepthort_local.intelligence_sat import checked_result
        spec={'variables':['A','B'],'clauses':[[{'atom':'A','negated':False}],
              [{'atom':'A','negated':True},{'atom':'B','negated':False}]],'query':'B'}
        good={'witnesses':{'with_query':{'A':True,'B':True},'without_query':None},'cross_checked_with_z3':True}
        with patch('deepthort_local.intelligence_runtime.invoke',return_value=good) as run:
            result=calculate({'boolean_constraints':spec})['result']
            self.assertEqual(result['status'],'entailed')
            self.assertFalse(result['formal_unsat_certificate_verified'])
            self.assertFalse(result['authority'])
            run.assert_called_once_with('--boolean-constraints',spec)
        bad=dict(good,witnesses={'with_query':{'A':False,'B':True},'without_query':None})
        with patch('deepthort_local.intelligence_runtime.invoke',return_value=bad):
            with self.assertRaisesRegex(ValueError,'Boolean witness'):calculate({'boolean_constraints':spec})
        with self.assertRaises(ValueError):checked_result(**spec,result=dict(good,cross_checked_with_z3=False))
        with self.assertRaises(ValueError):calculate({'boolean_constraints':dict(spec,clauses=[[{'atom':'unknown','negated':False}]])})

    def test_relational_query_join_and_exact_bindings(self):
        from unittest.mock import patch
        from deepthort_local.intelligence_relational import expected
        spec={'relations':{'owns':[['A','ship'],['B','station']], 'located':[['ship','sector'],['station','other']]},
              'goals':[{'relation':'owns','terms':[{'var':'owner'},{'var':'asset'}]},
                       {'relation':'located','terms':[{'var':'asset'},'sector']}],'select':['owner','asset']}
        good={'columns':['owner','asset'],'rows':[['A','ship']]}
        self.assertEqual(expected(**spec),good)
        with patch('deepthort_local.intelligence_runtime.invoke',return_value=good) as run:
            r=calculate({'relational_query':spec})
            self.assertEqual(r['result'],good)
            self.assertFalse(r['authority'])
            run.assert_called_once_with('--relational-query',spec)
        with patch('deepthort_local.intelligence_runtime.invoke',return_value=dict(good,rows=[])):
            with self.assertRaisesRegex(ValueError,'independent join'):calculate({'relational_query':spec})
        self.assertEqual(expected(**dict(spec,relations=dict(spec['relations'],located=[])))['rows'],[])
        for invalid in (dict(spec,select=['unbound']),dict(spec,goals=[{'relation':'owns','terms':[{'eval':'arbitrary'}]}])):
            with self.assertRaises(ValueError):calculate({'relational_query':invalid})

    def test_recursive_datalog_positive_closure_and_typed_contract(self):
        from unittest.mock import patch
        from deepthort_local.intelligence_datalog import expected
        def atom(name,*terms):return {'relation':name,'terms':list(terms)}
        x,y,z=({'var':n} for n in ('x','y','z'))
        spec={'relations':{'edge':{'arity':2,'facts':[['A','B'],['B','C']]},'reach':{'arity':2,'facts':[]}},
              'rules':[{'head':atom('reach',x,y),'body':[atom('edge',x,y)]},
                       {'head':atom('reach',x,z),'body':[atom('reach',x,y),atom('edge',y,z)]}],
              'query':'reach'}
        good={'rows':[['A','B'],['A','C'],['B','C']],'independent_closure_checked':True}
        self.assertEqual(expected(**spec),{'rows':good['rows']})
        with patch('deepthort_local.intelligence_runtime.invoke',return_value=good) as run:
            result=calculate({'datalog_query':spec})['result']
            self.assertEqual(result['rows'],good['rows'])
            self.assertFalse(result['authority'])
            self.assertFalse(result['claims_verified'])
            run.assert_called_once_with('--datalog-query',spec)
        with patch('deepthort_local.intelligence_runtime.invoke',return_value=dict(good,rows=[['A','invented']])):
            with self.assertRaisesRegex(ValueError,'derived tuple'):calculate({'datalog_query':spec})
        for bad in (dict(spec,rules=[{'head':atom('reach',x,z),'body':[atom('edge',x,y)]}]),
                    dict(spec,query='unknown')):
            with self.assertRaises(ValueError):calculate({'datalog_query':bad})

    def test_optional_unified_planning_evidence_preserves_independent_replay(self):
        from unittest.mock import patch
        from deepthort_local.intelligence_planning import checked_result
        from deepthort_local.intelligence_plan_validation import observe
        spec={'facts':['raw','built'],'initial':['raw'],'goal':['built'],
              'actions':[{'name':'build','requires':['raw'],'adds':['built'],'removes':['raw']}]}
        good={'plan':['build'],'final_facts':['built'],'minimum_steps':1,'independent_distance_checked':True}
        for state in ('verified','unavailable'):
            result=checked_result(**spec,result=dict(good,unified_planning_validation=state))
            self.assertEqual(result['unified_planning_validation'],state)
            self.assertFalse(result['authority'])
        for state in ('disagreement','not_applicable','invented',None,[]):
            with self.assertRaises(ValueError):checked_result(**spec,result=dict(good,unified_planning_validation=state))
        with self.assertRaises(ValueError):checked_result(**spec,result=dict(good,plan=[],minimum_steps=0,unified_planning_validation='verified'))
        with patch('deepthort_local.intelligence_plan_validation.validate_plan',side_effect=ImportError):
            self.assertEqual(observe(**spec,plan=['build']),'unavailable')
        with patch('deepthort_local.intelligence_plan_validation.validate_plan') as validate:
            self.assertEqual(observe(**spec,plan=None),'not_applicable')
            validate.assert_not_called()

    def test_typed_action_planning_and_independent_replay(self):
        from unittest.mock import patch
        from deepthort_local.intelligence_planning import validate,distance
        spec={'facts':['raw','built','tested'],'initial':['raw'],'goal':['tested'],
              'actions':[{'name':'build','requires':['raw'],'adds':['built'],'removes':['raw']},
                         {'name':'test','requires':['built'],'adds':['tested'],'removes':[]}]}
        self.assertEqual(distance(spec['initial'],spec['goal'],validate(**spec)),2)
        self.assertIsNone(distance(spec['initial'],spec['goal'],{}))
        good={'plan':['build','test'],'final_facts':['built','tested'],'minimum_steps':2,
              'independent_distance_checked':True}
        with patch('deepthort_local.intelligence_runtime.invoke',return_value=good) as run:
            result=calculate({'action_plan':spec})['result']
            self.assertEqual(result['status'],'goal_reached')
            self.assertFalse(result['authority'])
            self.assertFalse(result['claims_verified'])
            run.assert_called_once_with('--action-plan',spec)
        with patch('deepthort_local.intelligence_runtime.invoke',return_value=dict(good,plan=['test','build'])):
            with self.assertRaisesRegex(ValueError,'prerequisite'):calculate({'action_plan':spec})
        with patch('deepthort_local.intelligence_runtime.invoke',return_value=dict(good,final_facts=['invented'])):
            with self.assertRaisesRegex(ValueError,'Final state'):calculate({'action_plan':spec})
        with self.assertRaises(ValueError):validate(**dict(spec,goal=['undeclared']))

    def test_resource_simulation_fifo_and_independent_schedule(self):
        from unittest.mock import patch
        from deepthort_local.intelligence_simulation import expected
        jobs=[{'name':'A','arrival':0,'duration':4},{'name':'B','arrival':1,'duration':2},
              {'name':'C','arrival':1,'duration':3}]
        spec={'capacity':2,'jobs':jobs}
        good=expected(**spec)
        self.assertEqual((good['finish'],good['total_wait']),(6,2))
        self.assertEqual(expected(1,jobs)['finish'],9)
        with patch('deepthort_local.intelligence_runtime.invoke',return_value=good) as run:
            result=calculate({'resource_simulation':spec})['result']
            self.assertTrue(result['assumptions_only'])
            self.assertFalse(result['authority'])
            run.assert_called_once_with('--resource-simulation',spec)
        with patch('deepthort_local.intelligence_runtime.invoke',return_value=dict(good,finish=1)):
            with self.assertRaisesRegex(ValueError,'independent FIFO'):calculate({'resource_simulation':spec})
        with self.assertRaises(ValueError):expected(0,jobs)
        with self.assertRaises(ValueError):expected(1,jobs+jobs)

    def test_optional_resource_optimization_and_independent_feasibility(self):
        from unittest.mock import patch
        from deepthort_local.intelligence_simulation import expected
        from deepthort_local.intelligence_resource_optimization import checked
        jobs=[{'name':'A','arrival':0,'duration':2},{'name':'B','arrival':0,'duration':2},
              {'name':'C','arrival':0,'duration':8}]
        scenario={'capacity':2,'jobs':jobs}
        baseline=expected(**scenario)
        rows=[{'name':'A','start':0,'end':2,'wait':0},{'name':'B','start':2,'end':4,'wait':2},
              {'name':'C','start':0,'end':8,'wait':0}]
        receipt={'status':'optimal','schedule':rows}
        with patch('deepthort_local.intelligence_runtime.invoke',side_effect=[baseline,receipt]) as run:
            result=calculate({'resource_simulation':dict(scenario,optimize=True)})['result']
            self.assertEqual(result['finish'],10)
            self.assertEqual(result['optimization']['schedule']['finish'],8)
            self.assertFalse(result['optimization']['authority'])
            self.assertFalse(result['optimization']['independent_optimality_verified'])
            self.assertEqual(run.call_count,2)
        bad=[dict(rows[0]),dict(rows[1],start=0,end=2,wait=0),dict(rows[2])]
        with self.assertRaises(ValueError):checked(**scenario,receipt=dict(receipt,schedule=bad))
        with self.assertRaises(ValueError):checked(**scenario,receipt=dict(receipt,schedule=rows[:2]))
        with patch('deepthort_local.intelligence_runtime.invoke',side_effect=[baseline,ValueError('missing')]):
            result=calculate({'resource_simulation':dict(scenario,optimize=True)})['result']
            self.assertEqual(result['optimization']['status'],'unavailable')
            self.assertEqual(result['finish'],10)
        with self.assertRaises(ValueError):calculate({'resource_simulation':dict(scenario,optimize='yes')})

    def test_capacity_study_pareto_reference_and_prepared_native_comparator(self):
        from deepthort_local.intelligence_capacity_study import pareto_indices,pymoo_indices
        rows=[{'capacity':1,'finish':2**60+1,'total_wait':9},
              {'capacity':2,'finish':2**60,'total_wait':8},
              {'capacity':3,'finish':2**60,'total_wait':8},
              {'capacity':4,'finish':2**60-1,'total_wait':7}]
        self.assertEqual(pareto_indices(rows),[0,1,3])
        def compare(ranked):
            self.assertEqual(ranked,[[0,2,2],[1,1,1],[2,1,1],[3,0,0]])
            return [3,0,1]
        self.assertEqual(pymoo_indices(rows,sorter=compare),[0,1,3])
        for invalid in ([0,1,2,3],[0,1],[0,0,1,3]):
            with self.assertRaisesRegex(ValueError,'disagrees'):
                pymoo_indices(rows,sorter=lambda _values:invalid)
        self.assertEqual(pareto_indices([]),[])
        with self.assertRaises(ValueError):
            pareto_indices([{'capacity':1,'finish':True,'total_wait':0}])

    def test_bayesian_query_checks_native_posterior_and_supplied_assumptions(self):
        from unittest.mock import patch
        from deepthort_local.intelligence_bayesian import checked,checked_backends,exact,validate
        from fractions import Fraction
        spec={'nodes':[{'name':'fault','parents':[],'p_true':['1/10']},
                       {'name':'signal','parents':['fault'],'p_true':['1/5','4/5']}],
              'evidence':{'signal':1},'query':'fault'}
        self.assertEqual(exact(spec),Fraction(4,13))
        native={'status':'conditional','posterior':4/13}
        paired={'pyagrum':native,'pgmpy':native}
        with patch('deepthort_local.intelligence_runtime.invoke',return_value=paired) as run:
            result=calculate({'bayesian_query':spec})['result']
            self.assertEqual(result['posterior'],'4/13')
            self.assertEqual(result['verified_backends'],['pyAgrum','pgmpy'])
            self.assertTrue(result['assumptions_only'])
            self.assertFalse(result['causal_claim_verified'])
            run.assert_called_once_with('--bayesian-query',spec)
        with self.assertRaisesRegex(ValueError,'disagrees'):
            checked(spec,{'status':'conditional','posterior':0.99})
        with self.assertRaisesRegex(ValueError,'disagrees'):
            checked_backends(spec,dict(paired,pgmpy={'status':'conditional','posterior':.99}))
        with self.assertRaisesRegex(ValueError,'Missing independent'):
            checked_backends(spec,{'pyagrum':native})
        with self.assertRaises(ValueError):validate(dict(spec,evidence={'signal':True}))
        with self.assertRaises(ValueError):validate(dict(spec,nodes=[{'name':'fault','parents':['signal'],'p_true':['0','1']},spec['nodes'][1]]))
        with self.assertRaises(ValueError):validate(dict(spec,nodes=[dict(spec['nodes'][0],p_true=['2']),spec['nodes'][1]]))
        impossible={'nodes':[{'name':'fault','parents':[],'p_true':['0']}],
                    'evidence':{'fault':1},'query':'fault'}
        self.assertIsNone(exact(impossible))
        self.assertEqual(checked(impossible,{'status':'impossible_evidence'})['status'],'impossible_evidence')
        zero={'status':'impossible_evidence'}
        self.assertEqual(checked_backends(impossible,{'pyagrum':zero,'pgmpy':zero})['verified_backends'],[])

    def test_causal_discovery_validates_endpoint_receipt_without_claiming_proof(self):
        from unittest.mock import patch
        from deepthort_local.intelligence_causal import validate,checked
        spec={'variables':['A','B','C'],'rows':[[i,i%3,(i*7)%11] for i in range(30)],'alpha':.05}
        matrix=[[0,0,-1],[0,0,-1],[1,1,0]]
        with patch('deepthort_local.intelligence_runtime.invoke',return_value={'matrix':matrix}) as run:
            result=calculate({'causal_discovery':spec})['result']
            self.assertEqual(len(result['edges']),2)
            self.assertEqual(result['edges'][0],{'source':'A','target':'C','kind':'directed_hypothesis'})
            self.assertFalse(result['causal_claim_verified'])
            self.assertFalse(result['intervention_effect_estimated'])
            run.assert_called_once_with('--causal-discovery',spec)
        self.assertEqual(checked(spec,{'matrix':[[0,-1,0],[-1,0,0],[0,0,0]]})['edges'][0]['kind'],'unoriented')
        with self.assertRaises(ValueError):checked(spec,{'matrix':[[0,0,-1],[0,0,0],[0,0,0]]})
        with self.assertRaises(ValueError):validate(dict(spec,rows=[[1,2,3]]*30))
        with self.assertRaises(ValueError):validate(dict(spec,alpha=True))

    def test_dowhy_prepared_independent_backdoor_criterion(self):
        from deepthort_local.intelligence_causal import reference_backdoor,checked_adjustment
        spec={'nodes':['T','Y','C','M'],'edges':[['C','T'],['C','Y'],['T','M'],['M','Y']],
              'observed':['T','Y','C','M'],'treatment':'T','outcome':'Y','adjust':['C']}
        self.assertTrue(reference_backdoor(spec))
        routed=calculate({'causal_adjustment':spec})['result']
        self.assertEqual(routed['status'],'valid_adjustment')
        self.assertEqual(routed['backend'],'ancestral_moral_graph')
        self.assertFalse(routed['independent_native_check'])
        self.assertFalse(routed['effect_estimated'])
        self.assertEqual(calculate({'causal_adjustment':dict(spec,adjust=[])})['result']['status'],'invalid_adjustment')
        result=checked_adjustment(spec,{'valid':True})
        self.assertTrue(result['assumed_graph_only'])
        self.assertFalse(result['effect_estimated'])
        self.assertFalse(reference_backdoor(dict(spec,adjust=[])))
        self.assertFalse(reference_backdoor(dict(spec,adjust=['C','M'])))
        with self.assertRaisesRegex(ValueError,'disagrees'):
            checked_adjustment(spec,{'valid':False})
        hidden=dict(spec,observed=['T','Y','M'],adjust=[])
        self.assertFalse(reference_backdoor(hidden))
        collider={'nodes':['T','Y','A','B','C'],'edges':[['A','T'],['A','C'],['B','C'],['B','Y']],
                  'observed':['T','Y','A','B','C'],'treatment':'T','outcome':'Y','adjust':[]}
        self.assertTrue(reference_backdoor(collider))
        self.assertFalse(reference_backdoor(dict(collider,adjust=['C'])))
        with self.assertRaises(ValueError):reference_backdoor(dict(spec,edges=spec['edges']+[['Y','C']]))

    def test_pgmpy_prepared_binary_cpd_order_and_impossible_evidence(self):
        from fractions import Fraction
        from unittest.mock import patch
        from deepthort_local.intelligence_bayesian import pgmpy_probability_rows,solve_pgmpy
        table=[Fraction(0),Fraction(1,4),Fraction(3,4),Fraction(1)]
        self.assertEqual(pgmpy_probability_rows(table),[[1.,.75,.25,0.],[0.,.25,.75,1.]])
        impossible={'nodes':[{'name':'fault','parents':[],'p_true':['0']}],
                    'evidence':{'fault':1},'query':'fault'}
        with patch('deepthort_local.intelligence_bayesian.version') as version:
            self.assertEqual(solve_pgmpy(impossible),{'status':'impossible_evidence'})
            version.assert_not_called()
        with patch('deepthort_local.intelligence_bayesian.version',return_value='unexpected'):
            with self.assertRaisesRegex(RuntimeError,'Unexpected pgmpy'):
                solve_pgmpy(dict(impossible,evidence={}))

    def test_optional_capacity_study_uses_exact_deadline_and_candidate_replay(self):
        from unittest.mock import patch
        from deepthort_local.intelligence_capacity_study import checked,measurements,parameters
        from deepthort_local.intelligence_simulation import expected
        jobs=[{'name':'A','arrival':0,'duration':2},{'name':'B','arrival':0,'duration':2},
              {'name':'C','arrival':0,'duration':8}]
        scenario={'capacity':3,'jobs':jobs}
        study={'candidates':[3,1,2],'deadline':10}
        receipt={'trials':[measurements(c,jobs) for c in (1,2,3)]}
        with patch('deepthort_local.intelligence_runtime.invoke',side_effect=[expected(3,jobs),receipt]) as run:
            result=calculate({'resource_simulation':dict(scenario,capacity_study=study)})['result']
            self.assertEqual(result['capacity_study']['selected']['capacity'],2)
            self.assertFalse(result['capacity_study']['authority'])
            self.assertEqual(result['capacity_study']['pareto_backend'],'exact_reference')
            self.assertEqual(result['capacity_study']['pareto_objectives'],['capacity','finish','total_wait'])
            self.assertEqual(result['capacity_study']['pareto_front'],receipt['trials'])
            self.assertEqual(run.call_args.args[0],'--capacity-study')
        native=dict(receipt,pareto_indices=[0,1,2])
        self.assertEqual(checked(**scenario,spec=study,receipt=native)['pareto_backend'],'pymoo_verified')
        with self.assertRaisesRegex(ValueError,'Native Pareto front'):
            checked(**scenario,spec=study,receipt=dict(receipt,pareto_indices=[0,2]))
        with self.assertRaisesRegex(ValueError,'Native Pareto front'):
            checked(**scenario,spec=study,receipt=dict(receipt,pareto_indices=[False,1,2]))
        self.assertEqual(checked(**scenario,spec=dict(study,deadline=7),receipt=receipt)['status'],'deadline_unmet')
        with self.assertRaises(ValueError):checked(**scenario,spec=study,receipt={'trials':receipt['trials'][:-1]})
        with self.assertRaises(ValueError):checked(**scenario,spec=study,receipt={'trials':[dict(receipt['trials'][0],finish=0),*receipt['trials'][1:]]})
        for invalid in ([0],[4],[2,2],[True]):
            with self.assertRaises(ValueError):parameters(**scenario,spec=dict(study,candidates=invalid))
        with patch('deepthort_local.intelligence_runtime.invoke',side_effect=[expected(3,jobs),ValueError('missing')]):
            result=calculate({'resource_simulation':dict(scenario,capacity_study=study)})['result']
            self.assertEqual(result['capacity_study']['status'],'unavailable')
            self.assertEqual(result['finish'],8)

    def test_native_units_exact_rational_and_incompatible_dimensions(self):
        from unittest.mock import patch
        from deepthort_local.intelligence_units import expected
        spec={'value':'72','source':'km/h','target':'m/s'}
        with patch('deepthort_local.intelligence_runtime.invoke',return_value={'status':'converted','magnitude':20.}) as run:
            result=calculate({'unit_conversion':spec})['result']
            self.assertEqual(result['exact_value'],'20')
            self.assertTrue(result['independent_rational_check'])
            self.assertFalse(result['physical_feasibility_verified'])
            run.assert_called_once_with('--unit-conversion',spec)
        self.assertEqual(expected('32','degF','degC')['exact_value'],'0')
        self.assertEqual(expected('0','degC','K')['exact_value'],'5463/20')
        self.assertEqual(expected('9','delta_degF','delta_degC')['exact_value'],'5')
        with patch('deepthort_local.intelligence_runtime.invoke',return_value={'status':'converted','magnitude':21.}):
            with self.assertRaisesRegex(ValueError,'independent rational'):calculate({'unit_conversion':spec})
        with patch('deepthort_local.intelligence_runtime.invoke',return_value={'status':'incompatible_dimensions'}):
            self.assertEqual(calculate({'unit_conversion':dict(spec,source='kg')})['result']['status'],'incompatible_dimensions')
        with self.assertRaises(ValueError):expected('1','arbitrary expression','m')

    def test_unit_uncertainty_is_exact_scale_not_temperature_offset(self):
        from unittest.mock import patch
        from deepthort_local.intelligence_units import expected
        for v,src,dst,u,want,unit in (
                ('32','degF','degC','9','5','delta_degC'),
                ('0','degC','K','1/2','1/2','K'),
                ('273.15','K','degF','1','9/5','delta_degF'),
                ('2','km','m','1/4','250','m'),
                ('1','m','cm','0','0','cm')):
            result=expected(v,src,dst,u)
            self.assertEqual(result['exact_uncertainty'],want)
            self.assertEqual(result['uncertainty_unit'],unit)
        spec={'value':'32','source':'degF','target':'degC','uncertainty':'9'}
        with patch('deepthort_local.intelligence_runtime.invoke',return_value={
                'status':'converted','magnitude':0.,'uncertainty_magnitude':5.}) as run:
            result=calculate({'unit_conversion':spec})['result']
            self.assertEqual(result['exact_uncertainty'],'5')
            run.assert_called_once_with('--unit-conversion',spec)
        for wrong in (False,-5.,0.,float('nan'),273.15):
            with patch('deepthort_local.intelligence_runtime.invoke',return_value={
                    'status':'converted','magnitude':0.,'uncertainty_magnitude':wrong}):
                with self.assertRaisesRegex(ValueError,'uncertainty'):
                    calculate({'unit_conversion':spec})
        with patch('deepthort_local.intelligence_runtime.invoke') as run:
            for bad in ('-1',None,True,'NaN'):
                with self.assertRaises(ValueError):
                    calculate({'unit_conversion':dict(spec,uncertainty=bad)})
            run.assert_not_called()
        self.assertEqual(expected('1','kg','m','1')['status'],'incompatible_dimensions')
        self.assertEqual(expected('1','K','delta_degC','1')['status'],'incompatible_dimensions')

    def test_review_publish_and_stale(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();src=root/'math.json';src.write_text(json.dumps({'expression':n('2/3')}))
            plan,preview=review(root,'math.json','out.json');execute(root,plan)
            self.assertEqual(json.loads((root/'out.json').read_text()),preview['exact_result'])
            (root/'out.json').unlink();src.write_text(json.dumps({'expression':n('5')}))
            with self.assertRaises(ValueError):execute(root,plan)
            self.assertFalse((root/'out.json').exists())

    def test_unique_additive_planning_handles_wide_domains_without_exponential_replay(self):
        from deepthort_local.intelligence_planning import validate,distance,checked_result
        facts=['f'+str(i) for i in range(100)]
        actions=[{'name':'a'+str(i),'requires':[],'adds':[f],'removes':[]} for i,f in enumerate(facts)]
        operators=validate(facts,[],facts,actions)
        self.assertEqual(distance([],facts,operators),100)
        result={'plan':['a'+str(i) for i in range(100)],'final_facts':sorted(facts),
                'minimum_steps':100,'independent_distance_checked':True}
        self.assertEqual(checked_result(facts,[],facts,actions,result)['status'],'goal_reached')
        with self.assertRaises(ValueError):
            checked_result(facts,[],facts,actions,dict(result,plan=None,final_facts=None,minimum_steps=None))
