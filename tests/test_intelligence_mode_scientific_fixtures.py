import unittest
from unittest.mock import patch
from deepthort_local import intelligence_mode_scientific_fixtures as fixtures

class ScientificProfileTests(unittest.TestCase):
    def test_exact_profile_dispatch(self):
        from contextlib import ExitStack
        with ExitStack() as stack:
            mocks=[stack.enter_context(patch.object(fixtures,n)) for n in ('numerical','change_points','drift','optimization')]
            for mode in fixtures.PROFILES:
                self.assertEqual(fixtures.run_fixture(mode),{'mode':mode,'status':'passed','fixture_only':True})
            for mock in mocks:mock.assert_called_once_with()
            with self.assertRaises(ValueError):fixtures.run_fixture('--unknown')
    def test_wrong_numerical_result_rejected(self):
        with patch('deepthort_local.intelligence_numerical.solve',return_value={'values':[0.0,0.0]}):
            with self.assertRaisesRegex(RuntimeError,'disagrees'):fixtures.run_fixture('--scientific-linear-check')
    def test_missing_change_point_rejected(self):
        with patch('deepthort_local.intelligence_change_points.solve',return_value={'points':[]}):
            with self.assertRaisesRegex(RuntimeError,'disagrees'):fixtures.run_fixture('--change-points')
    def test_no_drift_evidence_rejected(self):
        with patch('deepthort_local.intelligence_sequential_drift.solve',return_value={'signals':[]}):
            with self.assertRaisesRegex(RuntimeError,'disagrees'):fixtures.run_fixture('--sequential-drift')
