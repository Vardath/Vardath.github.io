"""Continuation must preserve earlier order and use precisely the first setup."""
import unittest
from pathlib import Path
from ci_secondary_provision import ROLES,BROKER_ROLES

class ContinuationTests(unittest.TestCase):
    def test_continuation_is_ordered_and_hashed(self):
        workflow=Path(__file__).resolve().parents[2]/'.github/workflows/cobble-original-setup.yml'
        main,continuation=workflow.read_text().split('  continue-installed-capability-tests:\n')
        self.assertIn('needs: clean-setup-and-boot',continuation)
        self.assertNotIn('if: always()',continuation)
        self.assertEqual(main.count('name: Cobble-original-test-only-exact-setup-handoff'),3)
        self.assertIn('exact-duration-local-song:',main)
        self.assertIn('native-browser-player-authoring:',main)
        self.assertIn('seconds: [180, 480, 1200]',main)
        self.assertEqual(continuation.count('name: Cobble-original-test-only-exact-setup-handoff'),1)
        self.assertIn('Cobble-Setup.exe',main)
        self.assertIn('retention-days: 1',main)
        self.assertIn('Get-FileHash -LiteralPath $setup -Algorithm SHA256',continuation)
        self.assertIn('Provision exact continuation roles under the existing resource caps',continuation)
        self.assertEqual(ROLES,('janus','implementation','sentinel'))
        previous=0
        for marker in ('Verify contrasting scene drafts','Independently audit the actual scene drafts',
                     'Install and exercise original desktop document','Verify installed native creative instrument',
                     'Verify installed native unfamiliar tool','Verify installed native planner creates playable Godot grid',
                     'Verify installed native instrument design','Verify installed native acoustic bank'):
            current=continuation.index(marker)
            self.assertGreater(current,previous)
            previous=current
    def test_focused_acceptance_preserves_final_gate(self):
        folder=Path(__file__).resolve().parents[2]/'.github/workflows'
        complete=(folder/'cobble-original-setup.yml').read_text()
        focused=(folder/'cobble-original-focused-capabilities.yml').read_text()
        final_header,full_jobs=complete.split('\njobs:\n',1)
        self.assertIn('DeepThorT-Triad/ci/full-capability-acceptance.json',final_header)
        self.assertIn('workflow_dispatch:',final_header)
        self.assertNotIn('chat_action_router.py',final_header)
        self.assertIn('Verify installed Windows composer reaches capped Gemma and displays exact MIDI',full_jobs)
        self.assertIn('Verify the website phonetics benchmark',full_jobs)
        focus_header,focus_jobs=focused.split('\njobs:\n',1)
        self.assertIn('DeepThorT-Triad/ci/focused-capability-acceptance.json',focus_header)
        self.assertNotIn('Verify installed Windows composer reaches capped Gemma and displays exact MIDI',focus_jobs)
        self.assertNotIn('Verify the website phonetics benchmark',focus_jobs)
        self.assertIn('affected-broker-and-new-receptionist:',focus_jobs)
        self.assertEqual(BROKER_ROLES,(*ROLES,'receptionist','memory'))
        self.assertIn('--full-broker',focus_jobs)
        self.assertIn("foreach ($order in @('long-term-first'))",focus_jobs)
        self.assertIn('offscreen_subject_recall_verified',focus_jobs)
        self.assertIn('useful_memory_reopen_and_native_selector_verified',focus_jobs)
        self.assertIn('actual_parallel_inference_observed',focus_jobs)
        original_continuation=full_jobs.split('  continue-installed-capability-tests:\n',1)[1]
        focused_continuation=focus_jobs.split('  new-installed-capabilities:\n',1)[1]
        self.assertEqual(focused_continuation,original_continuation.replace(
            'needs: clean-setup-and-boot','needs: build-focused-installer',1))
    def test_requested_provision_scope_survives_capped_child_launch(self):
        from unittest.mock import patch
        from tempfile import TemporaryDirectory
        from ci_secondary_provision import main
        import sys
        with TemporaryDirectory() as d:
            build=Path(d)/'build.json';proof=Path(d)/'proof.json'
            for flags in ([],['--full-broker'],['--scene-review-only']):
                with patch.object(sys,'argv',['ci_secondary_provision.py',str(build),str(proof),*flags]), \
                        patch('ci_secondary_provision.hosted_paths',return_value=({},build,proof)), \
                        patch('deepthort_local.win_cpu_cap.run_capped',return_value=0) as run:
                    with self.assertRaises(SystemExit) as exited:main()
                    self.assertEqual(exited.exception.code,0)
                    child=run.call_args.args[0]
                    self.assertIn('--capped',child)
                    self.assertEqual([flag for flag in ('--full-broker','--scene-review-only') if flag in child],flags)
                    self.assertTrue(run.call_args.kwargs['fixed_ram_ceiling'])

if __name__=='__main__':unittest.main()
