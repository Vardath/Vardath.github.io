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

    def test_profile_registries_agree(self):
        from deepthort_local.intelligence_mode_identity import ROOTS
        from deepthort_local.intelligence_mode_receipts import SOURCES
        self.assertEqual(set(fixtures.MODES),set(ROOTS))
        self.assertEqual(set(SOURCES),set(ROOTS))
        with patch.object(fixtures,'calendar') as calendar, patch.object(fixtures,'cron') as cron, patch.object(fixtures,'structural') as structural:
            for mode in ('--calendar-recurrence','--cron-recurrence','--structural-source'):
                self.assertEqual(fixtures.run_fixture(mode)['status'],'passed')
            calendar.assert_called_once_with()
            cron.assert_called_once_with()
            structural.assert_called_once_with()

    def test_calendar_and_cron_disagreement_rejected(self):
        with patch('deepthort_local.intelligence_calendar.solve',return_value={'next_due_utc':0}):
            with self.assertRaisesRegex(RuntimeError,'disagrees'):fixtures.run_fixture('--calendar-recurrence')
        with patch('deepthort_local.intelligence_cron.solve',return_value={'next_due_utc':0}):
            with self.assertRaisesRegex(RuntimeError,'disagrees'):fixtures.run_fixture('--cron-recurrence')
