import unittest
from unittest.mock import patch
from deepthort_local import intelligence_mode_logic_fixtures as fixtures

class LogicProfileTests(unittest.TestCase):
    def test_mode_selection_is_exact(self):
        from contextlib import ExitStack
        with ExitStack() as stack:
            mocks=[stack.enter_context(patch.object(fixtures,name)) for name in
                   ('rules','grammar','defaults','ontology','graph','vocabulary')]
            for mode in fixtures.PROFILES:
                self.assertEqual(fixtures.run_fixture(mode),{'mode':mode,'status':'passed','fixture_only':True})
            for mock in mocks:mock.assert_called_once_with()
            with self.assertRaises(ValueError):fixtures.run_fixture('--unknown')
    def test_wrong_graph_and_lexical_results_rejected(self):
        with patch('deepthort_local.intelligence_graph_constraints.solve',return_value={'conforms':True,'violations':[]}):
            with self.assertRaisesRegex(RuntimeError,'disagrees'):fixtures.run_fixture('--graph-constraints')
        with patch('deepthort_local.intelligence_vocabulary.expand',return_value={'suggestions':{}}):
            with self.assertRaisesRegex(RuntimeError,'disagrees'):fixtures.run_fixture('--fuzzy-vocabulary')
    def test_missing_package_does_not_claim_readiness(self):
        with patch.object(fixtures,'defaults',side_effect=ImportError('native missing')):
            with self.assertRaises(ImportError):fixtures.run_fixture('--default-logic')
