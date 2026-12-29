import json
import tempfile
import unittest
from pathlib import Path
from deepthort_local.scientific_computing import calculate,review,execute
SYSTEM={'operation':'solve_linear_system','matrix':[['2','1'],['1','-1']],'rhs':['7','2']}
INTEGRAL={'operation':'integrate_polynomial','coefficients':['1','2','3'],'lower':'0','upper':'2'}
class ScientificTests(unittest.TestCase):
    def test_exact_system_and_pivot(self):
        r=calculate(SYSTEM);self.assertEqual([v['exact'] for v in r['solution']],['3','1'])
        self.assertTrue(r['substitution_verified'])
        r=calculate(dict(SYSTEM,matrix=[['0','1'],['1','0']],rhs=['5','2']))
        self.assertEqual([v['exact'] for v in r['solution']],['2','5'])
    def test_singular_and_inconsistent(self):
        r=calculate(dict(SYSTEM,matrix=[['1','2'],['2','4']],rhs=['3','6']))
        self.assertEqual(r['status'],'non_unique');self.assertIsNone(r['solution'])
        self.assertEqual(calculate(dict(SYSTEM,matrix=[['1','2'],['2','4']],rhs=['3','7']))['status'],'inconsistent')
    def test_polynomial_and_reversed_bounds(self):
        r=calculate(INTEGRAL);self.assertEqual(r['integral']['exact'],'14')
        self.assertTrue(r['independent_evaluation_verified'])
        self.assertEqual(calculate(dict(INTEGRAL,lower='2',upper='0'))['integral']['exact'],'-14')
    def test_source_guard_and_exact_output(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);(root/'spec.json').write_text(json.dumps(SYSTEM),encoding='utf-8')
            plan,_=review(root,'spec.json','result.json')
            self.assertEqual(execute(root,plan)['result_status'],'unique')
            self.assertEqual(json.loads((root/'result.json').read_text()),calculate(SYSTEM))
            plan,_=review(root,'spec.json','later.json')
            (root/'spec.json').write_text(json.dumps(INTEGRAL),encoding='utf-8')
            with self.assertRaises(ValueError):execute(root,plan)
            self.assertFalse((root/'later.json').exists())

    def test_ill_conditioned_observation_does_not_discard_exact_solution(self):
        from unittest.mock import patch
        from deepthort_local.intelligence_numerical import compare,CONDITION_THRESHOLD
        system=dict(SYSTEM,matrix=[['1','0'],['0','1/1000000000000']],
                    rhs=['1','1/1000000000000'])
        for receipt,state in (
                ({'status':'ill_conditioned','condition_number_2':1e12},'ill_conditioned'),
                ({'status':'ill_conditioned','condition_number_2':None},'ill_conditioned'),
                ({'status':'numerical_solver_failed'},'numerical_solver_failed'),
                ({'status':'ill_conditioned','condition_number_2':1.},'invalid_receipt'),
                ({'status':'ill_conditioned','condition_number_2':True},'invalid_receipt'),
                ({'status':'ill_conditioned','condition_number_2':float('inf')},'invalid_receipt')):
            with patch('deepthort_local.intelligence_runtime.invoke',return_value=receipt) as invoke:
                result=calculate(system)
                self.assertEqual(result['numerical_comparison'],state)
                self.assertEqual(result['status'],'unique')
                self.assertEqual([v['exact'] for v in result['solution']],['1','1'])
                self.assertTrue(result['substitution_verified'])
                invoke.assert_called_once_with('--scientific-linear-check',
                    {'matrix':system['matrix'],'rhs':system['rhs']},timeout=10)
        self.assertEqual(compare(['1'],{'status':'ill_conditioned',
            'condition_number_2':CONDITION_THRESHOLD}),'ill_conditioned')

    def test_numerical_comparison_preserves_exact_result(self):
        from unittest.mock import patch
        from deepthort_local.intelligence_numerical import compare
        for receipt,status in (({'values':[3.,1.]},'verified'),
                               ({'values':[4.,1.]},'disagreement'),
                               ({'values':[True,1.]},'invalid_receipt'),
                               ({'values':[3.,float('nan')]},'invalid_receipt'),
                               ({'values':[3.]},'invalid_receipt')):
            with patch('deepthort_local.intelligence_runtime.invoke',return_value=receipt) as invoke:
                result=calculate(SYSTEM)
                self.assertEqual(result['numerical_comparison'],status)
                self.assertEqual([v['exact'] for v in result['solution']],['3','1'])
                self.assertTrue(result['substitution_verified'])
                invoke.assert_called_once_with('--scientific-linear-check',
                    {'matrix':SYSTEM['matrix'],'rhs':SYSTEM['rhs']},timeout=10)
        with patch('deepthort_local.intelligence_runtime.invoke',side_effect=ValueError('missing')):
            self.assertEqual(calculate(SYSTEM)['numerical_comparison'],'unavailable')
        with patch('deepthort_local.intelligence_runtime.invoke') as invoke:
            self.assertEqual(calculate(dict(SYSTEM,matrix=[['1','2'],['2','4']],rhs=['3','6']))['numerical_comparison'],'not_applicable')
            invoke.assert_not_called()
        self.assertEqual(compare(['1/3'],{'values':[1/3]}),'verified')
