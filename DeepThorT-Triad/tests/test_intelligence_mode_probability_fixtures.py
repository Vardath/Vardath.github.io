import unittest
from unittest.mock import patch
from deepthort_local import intelligence_mode_probability_fixtures as fixtures

class ProbabilityProfileTests(unittest.TestCase):
    def test_exact_dispatch(self):
        from contextlib import ExitStack
        with ExitStack() as stack:
            mocks=[stack.enter_context(patch.object(fixtures,n)) for n in ('bayesian','causal','capacity','recall')]
            for mode in fixtures.PROFILES:
                self.assertEqual(fixtures.run_fixture(mode),{'mode':mode,'status':'passed','fixture_only':True})
            for mock in mocks:mock.assert_called_once_with()
            with self.assertRaises(ValueError):fixtures.run_fixture('--unknown')
    def test_wrong_bayesian_result(self):
        with patch('deepthort_local.intelligence_bayesian.solve_backends',return_value={'pyagrum':{'status':'conditional','posterior':0.0},'pgmpy':{'status':'conditional','posterior':0.0}}):
            with self.assertRaisesRegex(ValueError,'disagrees'):fixtures.bayesian()
    def test_wrong_causal_graph(self):
        spec={'variables':['A','B','C'],'rows':[[i,i+1,i+2] for i in range(30)],'alpha':.001}
        self.assertFalse(fixtures.causal_result(spec,{'matrix':[[0,0,0],[0,0,0],[0,0,0]]}))
    def test_wrong_capacity_receipt(self):
        with patch('deepthort_local.intelligence_capacity_study.solve',return_value={'trials':[]}):
            with self.assertRaisesRegex(ValueError,'Incomplete'):fixtures.capacity()
    def test_wrong_recall_order(self):
        with patch('deepthort_local.recall_ranking.rank',return_value={'order':['invented'],'sparse_comparison':'verified'}):
            with self.assertRaisesRegex(RuntimeError,'disagrees'):fixtures.recall()
    def test_optional_recall_backend_is_not_required(self):
        with patch('deepthort_local.recall_ranking.rank',side_effect=[{'order':order,'sparse_comparison':'unavailable'} for order in (['B','A'],['A','B'],['A','B','C'],['A','B'])]):
            fixtures.recall()
