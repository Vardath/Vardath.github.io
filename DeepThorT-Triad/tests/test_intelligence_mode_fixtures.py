import unittest
from unittest.mock import patch
from deepthort_local import intelligence_mode_fixtures as fixtures

class IndependentFixtureTests(unittest.TestCase):
    def test_selection_runs_only_exact_mode(self):
        with patch.object(fixtures,'refactoring') as refactoring, \
             patch.object(fixtures,'units') as units, \
             patch.object(fixtures,'vectors') as vectors, \
             patch.object(fixtures,'google') as google:
            self.assertEqual(fixtures.run_fixture('--vector-search'),
                             {'mode':'--vector-search','status':'passed','fixture_only':True})
            vectors.assert_called_once_with()
            for other in (refactoring,units,google):other.assert_not_called()
            with self.assertRaises(ValueError):fixtures.run_fixture('--unknown')
    def test_failure_not_reported_as_success(self):
        with patch.object(fixtures,'units',side_effect=RuntimeError('missing native package')):
            with self.assertRaisesRegex(RuntimeError,'missing native package'):
                fixtures.run_fixture('--unit-conversion')
    def test_unit_fixture_checks_actual_result(self):
        with patch('deepthort_local.intelligence_units.solve',return_value={'status':'converted','magnitude':1}):
            with self.assertRaisesRegex(RuntimeError,'disagrees'):
                fixtures.run_fixture('--unit-conversion')
    def test_refactoring_fixture_rejects_wrong_source(self):
        with patch('deepthort_local.intelligence_refactoring.solve',return_value={'source':'wrong','matched':2}):
            with self.assertRaisesRegex(RuntimeError,'disagrees'):
                fixtures.run_fixture('--verify-refactoring')
