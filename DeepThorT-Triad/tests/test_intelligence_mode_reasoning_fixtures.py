import unittest
from unittest.mock import patch
from deepthort_local import intelligence_mode_reasoning_fixtures as fixtures

class ReasoningProfileTests(unittest.TestCase):
    def test_profile_selection_is_exact_and_isolated(self):
        names=('unification','boolean','relational','datalog','temporal','simulation')
        from contextlib import ExitStack
        with ExitStack() as stack:
            mocks=[stack.enter_context(patch.object(fixtures,name)) for name in names]
            for mode,mock in zip(fixtures.PROFILES,mocks):
                self.assertEqual(fixtures.run_fixture(mode),{'mode':mode,'status':'passed','fixture_only':True})
                mock.assert_called_once_with()
            for mock in mocks:mock.assert_called_once_with()
            with self.assertRaises(ValueError):fixtures.run_fixture('--not-registered')
    def test_wrong_native_unification_rejected(self):
        with patch('deepthort_local.intelligence_unification.bind',return_value={'status':'no_match','bindings':{}}):
            with self.assertRaisesRegex(RuntimeError,'disagrees'):fixtures.run_fixture('--unification')
    def test_wrong_simulation_rejected(self):
        with patch('deepthort_local.intelligence_simulation.solve',return_value={'jobs':[],'finish':0,'total_wait':0}):
            with self.assertRaisesRegex(RuntimeError,'disagrees'):fixtures.run_fixture('--resource-simulation')
    def test_missing_library_never_reports_success(self):
        with patch.object(fixtures,'datalog',side_effect=ImportError('native missing')):
            with self.assertRaises(ImportError):fixtures.run_fixture('--datalog-query')
