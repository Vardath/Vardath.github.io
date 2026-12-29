import unittest
from types import SimpleNamespace
from ci_native_desktop_capabilities import SUITES,verify_artifacts,verify_suite_result,verify_interrupted_work


class DesktopCapabilityGateTests(unittest.TestCase):
    def test_actual_probe_set_required(self):
        good=lambda:{'status':'passed'}
        probes=dict(documents=good,scheduled_recovery=good,diagnostics_archive=good)
        self.assertEqual(verify_artifacts(probes),sorted(probes))
        for broken in ({'documents':good},dict(probes,documents=lambda:{'status':'blocked'})):
            with self.assertRaises(RuntimeError):verify_artifacts(broken)

    def test_real_killed_process_preserves_completed_sources_and_original_job(self):
        from ci_native_interrupted_work import exercise
        proof=verify_interrupted_work(exercise())
        self.assertEqual(proof['actual_process_terminations'],3)
        self.assertEqual(proof['actual_independent_test_count'],1)
        for key,bad in [('actual_process_terminations',0),('same_original_job',False),
                        ('external_edit_refused',False),('exact_hashes_and_mtimes_preserved',False),
                        ('model_inference_verified',True),('whole_release_verified',True)]:
            with self.assertRaises(RuntimeError):verify_interrupted_work(dict(proof,**{key:bad}))
    def test_skip_failure_empty_and_expected_failure_cannot_pass(self):
        values=dict(testsRun=30,skipped=[],expectedFailures=[],unexpectedSuccesses=[],wasSuccessful=lambda:True)
        self.assertEqual(verify_suite_result(SimpleNamespace(**values)),30)
        for bad in (dict(testsRun=0),dict(skipped=[1]),dict(expectedFailures=[1]),
                    dict(unexpectedSuccesses=[1]),dict(wasSuccessful=lambda:False)):
            with self.assertRaises(RuntimeError):verify_suite_result(SimpleNamespace(**(values|bad)))
        self.assertIn('test_pdf_visual_quality_ability',SUITES)
