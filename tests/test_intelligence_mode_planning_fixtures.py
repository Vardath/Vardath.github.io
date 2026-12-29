import unittest
from unittest.mock import patch
from deepthort_local import intelligence_mode_planning_fixtures as fixtures

class PlanningProfileTests(unittest.TestCase):
    def test_exact_fixture_dispatch(self):
        from contextlib import ExitStack
        with ExitStack() as stack:
            mocks=[stack.enter_context(patch.object(fixtures,name)) for name in
                   ('planning','property_search','symbolic_search')]
            for mode in fixtures.PROFILES:
                self.assertEqual(fixtures.run_fixture(mode),{'mode':mode,'status':'passed','fixture_only':True})
            for mock in mocks:mock.assert_called_once_with()
            with self.assertRaises(ValueError):fixtures.run_fixture('--unknown')
    def test_wrong_plan_is_rejected(self):
        with patch('deepthort_local.intelligence_planning.solve',return_value={'plan':[],'minimum_steps':0}):
            with self.assertRaisesRegex(RuntimeError,'disagrees'):fixtures.run_fixture('--action-plan')
    def test_absent_counterexample_cannot_claim_success(self):
        with patch('deepthort_local.intelligence_counterexamples.solve',return_value={'status':'no_counterexample_found','witness':None}):
            with self.assertRaisesRegex(RuntimeError,'disagrees'):fixtures.run_fixture('--predicate-counterexample')
    def test_missing_symbolic_library_propagates_failure(self):
        with patch.object(fixtures,'symbolic_search',side_effect=ImportError('missing')):
            with self.assertRaises(ImportError):fixtures.run_fixture('--symbolic-counterexample')
