"""Continuation must preserve earlier order and use precisely the first setup."""
import unittest
from pathlib import Path
from ci_secondary_provision import ROLES,BROKER_ROLES

class ContinuationTests(unittest.TestCase):
    def test_continuation_is_ordered_and_hashed(self):
        workflow=Path(__file__).resolve().parents[2]/'.github/workflows/cobble-original-setup.yml'
        main,continuation=workflow.read_text().split('  continue-installed-capability-tests:\n',1)
        # Isolate the exact ordered continuation from subsequent independent jobs.
        import re
        continuation=re.split(r'^  [a-z][a-z0-9-]+:\s*$',continuation,maxsplit=1,flags=re.M)[0]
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
        import re
        original_continuation=re.split(r'^  [a-z][a-z0-9-]+:\s*$',full_jobs.split('  continue-installed-capability-tests:\n',1)[1],maxsplit=1,flags=re.M)[0]
        focused_continuation=focus_jobs.split('  new-installed-capabilities:\n',1)[1]
        from ci_focused_continuation import expected_continuation
        self.assertEqual(focused_continuation,expected_continuation(original_continuation))
        self.assertNotIn('outputs.new_cases',original_continuation)
        self.assertNotIn('desktop_deps_only',original_continuation)
        from ci_focused_continuation import scope_broker_steps, cache_steps
        import re
        broker=focus_jobs.split('  affected-broker-and-new-receptionist:\n',1)[1].split('  exact-duration-local-song:\n',1)[0]
        restore,save=cache_steps('broker')
        self.assertIn(restore,broker)
        self.assertIn(save,broker)
        broker_without_cache=broker.replace(restore,'').replace(save,'').replace("        env:\n          COBBLE_CI_MODEL_CACHE: '1'\n",'')
        unscoped=re.sub(r"^        id: broker_[0-9]+\n",'',broker_without_cache,flags=re.M)
        unscoped=re.sub(r"^        if: \$\{\{ always\(\) && !cancelled\(\).*outputs.broker_cases.*\}\}\n",'',unscoped,flags=re.M)
        unscoped=re.sub(r"^        if: \$\{\{ failure\(\) && .*outputs.broker_cases.*\}\}\n",'        if: failure()\n',unscoped,flags=re.M)
        self.assertEqual(broker,scope_broker_steps(unscoped))
        video=broker.split('id: broker_10\n',1)[0].rstrip().splitlines()[-1]
        self.assertIn('always() && !cancelled()',video)
        self.assertNotIn('broker_06.outcome',video)
        self.assertNotIn('broker_07.outcome',video)
        self.assertIn("broker_04.outcome == 'success'",video)
        speech=broker.split('id: broker_13\n',1)[0].rstrip().splitlines()[-1]
        self.assertIn("broker_10.outcome == 'success'",speech)
        self.assertIn("broker_12.outcome == 'success'",speech)
        self.assertNotIn('continue-on-error:',broker)
        self.assertNotIn('outputs.broker_cases',full_jobs)
    def test_requested_provision_scope_survives_capped_child_launch(self):
        from unittest.mock import patch
        from tempfile import TemporaryDirectory
        from ci_secondary_provision import main
        import sys
        with TemporaryDirectory() as d:
            build=Path(d)/'build.json';proof=Path(d)/'proof.json'
            for flags in ([],['--full-broker'],['--scene-review-only'],['--planner-only'],['--writer-planner-only']):
                with patch.object(sys,'argv',['ci_secondary_provision.py',str(build),str(proof),*flags]), \
                        patch('ci_secondary_provision.hosted_paths',return_value=({},build,proof)), \
                        patch('deepthort_local.win_cpu_cap.run_capped',return_value=0) as run:
                    with self.assertRaises(SystemExit) as exited:main()
                    self.assertEqual(exited.exception.code,0)
                    child=run.call_args.args[0]
                    self.assertIn('--capped',child)
                    self.assertEqual([flag for flag in ('--full-broker','--scene-review-only','--planner-only','--writer-planner-only') if flag in child],flags)
                    self.assertTrue(run.call_args.kwargs['fixed_ram_ceiling'])

    def test_provision_progress_streams_only_complete_fixed_stage_markers(self):
        from tempfile import TemporaryDirectory
        from ci_secondary_provision import progress_observer
        with TemporaryDirectory() as d:
            path=Path(d)/'progress.txt';seen=[]
            observe=progress_observer(path,seen.append)
            observe(None,0,False)
            self.assertEqual(seen,[])
            path.write_bytes(b'starting runtime\ncompleted run')
            observe(None,0,False)
            self.assertEqual(seen,['Native provisioning: starting runtime'])
            with path.open('ab') as f:
                f.write(b'time\r\nstarting janus\nunknown prompt content\n')
            observe(None,0,False)
            observe(None,0,True)
            self.assertEqual(seen,['Native provisioning: starting runtime',
                'Native provisioning: completed runtime','Native provisioning: starting janus'])
            path.write_bytes(b'x'*4097)
            observe(None,0,True)
            self.assertEqual(len(seen),3)

    def test_text_provision_roles_and_receipt_are_exact(self):
        from unittest.mock import patch
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace
        from ci_secondary_provision import provision
        import json
        from deepthort_local.triad_profiles import ALL_PROFILES
        record=dict(source_commit='a'*40,source_tree='b'*40,setup_sha256='c'*64)
        for mode,roles,label in [('writer_planner_only',('janus','implementation'),'writer-planner'),('planner_only',('janus',),'planner-only')]:
            with TemporaryDirectory() as d:
                proof=Path(d)/'proof.json'
                with patch('deepthort_local.triad_job.verify_root_cap'), \
                     patch('ci_secondary_provision.subprocess.run',return_value=SimpleNamespace(returncode=0)) as run, \
                     patch('deepthort_local.intelligence_plugins.installed',return_value=True), \
                     patch('deepthort_local.triad_profiles.installed_files',return_value=['pinned']), \
                     patch('deepthort_local.triad_profiles.smoke_verified',return_value=True) as smoke:
                    provision(record,proof,**{mode:True})
                    flags=[c.args[0][3:] for c in run.call_args_list]
                    self.assertEqual(flags,[['--runtime-only']]+[['--role',r] for r in roles])
                    self.assertEqual([c.args[0] for c in smoke.call_args_list],list(roles))
                result=json.loads(proof.read_text())
                self.assertEqual(result['scope'],'same-installer-'+label+'-prerequisites')
                self.assertEqual(tuple(result['roles']),roles)
                self.assertEqual([result['roles'][r]['revision'] for r in roles],[ALL_PROFILES[r][2] for r in roles])
                self.assertFalse(result['whole_release_verified'])

    def test_provision_progress_does_not_mark_failed_role_complete(self):
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from types import SimpleNamespace
        from ci_secondary_provision import provision
        with TemporaryDirectory() as d:
            path=Path(d)/'proof.json';seen=[]
            with patch('deepthort_local.triad_job.verify_root_cap'), \
                 patch('ci_secondary_provision.subprocess.run',side_effect=[
                     SimpleNamespace(returncode=0),SimpleNamespace(returncode=1)]):
                with self.assertRaisesRegex(RuntimeError,'prerequisite failed'):
                    provision({},path,progress=seen.append)
            self.assertEqual(seen,['starting runtime','completed runtime','starting janus'])
            self.assertFalse(path.exists())

class HostedModelIOTests(unittest.TestCase):
    def config(self,temp):
        return {'COBBLE_CI_FAST_MODEL_IO':'1','GITHUB_ACTIONS':'true',
                'RUNNER_ENVIRONMENT':'github-hosted','RUNNER_OS':'Windows',
                'RUNNER_TEMP':str(temp)}

    def test_explicit_hosted_root_and_environment_required(self):
        from tempfile import TemporaryDirectory
        from ci_hosted_model_download import require_hosted
        with TemporaryDirectory() as d:
            root=Path(d)/'installed';root.mkdir()
            env=self.config(d)
            require_hosted(root,env=env,platform='win32')
            for key,value in (('COBBLE_CI_FAST_MODEL_IO','0'),('GITHUB_ACTIONS','false'),
                              ('RUNNER_ENVIRONMENT','self-hosted'),('RUNNER_OS','Linux'),
                              ('RUNNER_TEMP','')):
                with self.assertRaises(RuntimeError):
                    require_hosted(root,env={**env,key:value},platform='win32')
            with self.assertRaises(RuntimeError):
                require_hosted(root,env=env,platform='linux')
            with self.assertRaises(RuntimeError):
                require_hosted(Path(d),env=env,platform='win32')
            with TemporaryDirectory() as outside:
                with self.assertRaises(RuntimeError):
                    require_hosted(Path(outside),env=env,platform='win32')

    def test_hosted_download_command_is_explicit_and_production_unchanged(self):
        from ci_hosted_model_download import download_command
        root=Path('installed')
        for env,script in (({},'download_model.py'),
                           ({'COBBLE_CI_FAST_MODEL_IO':'1'},'ci_hosted_model_download.py')):
            self.assertEqual(download_command(['--role','memory'],root=root,env=env,executable='python'),
                             ['python','-E',str(root/script),'--role','memory'])

    def test_hosted_override_does_not_skip_byte_digest_or_game_hook(self):
        import hashlib
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from ci_hosted_model_download import HostedTransferGate
        from deepthort_local.disk_gate import DiskGate
        from download_model import verify
        with TemporaryDirectory() as d:
            path=Path(d)/'weight.bin';payload=b'public fixture bytes';path.write_bytes(payload)
            expected={'size':len(payload),'digest':hashlib.sha256(payload).hexdigest()}
            gate=HostedTransferGate(bytes_per_second=3*1024**2)
            with patch.object(gate,'wait_for_non_game') as check, \
                    patch('deepthort_local.disk_gate.time.sleep') as sleep:
                self.assertTrue(verify(path,expected,gate))
                self.assertFalse(verify(path,{**expected,'digest':'0'*64},gate))
                self.assertEqual(check.call_count,2)
                sleep.assert_not_called()
                with self.assertRaises(ValueError):gate.pace(-1)
            normal=DiskGate(bytes_per_second=3*1024**2)
            with patch('deepthort_local.disk_gate.time.sleep') as sleep:
                normal.pace(1024)
                sleep.assert_called_once()

    def test_only_the_downloader_gate_is_temporarily_replaced(self):
        from unittest.mock import patch
        import download_model
        from ci_hosted_model_download import main,HostedTransferGate
        from deepthort_local.disk_gate import DiskGate
        def real_entry():
            self.assertIs(download_model.DiskGate,HostedTransferGate)
            from deepthort_local.disk_gate import DiskGate as shared
            self.assertIs(shared,DiskGate)
        with patch('ci_hosted_model_download.require_hosted'), \
                patch.object(download_model,'main',side_effect=real_entry) as run:
            main()
            run.assert_called_once_with()
        self.assertIs(download_model.DiskGate,DiskGate)

    def test_hosted_workflows_opt_in_without_changing_production_pacing(self):
        folder=Path(__file__).resolve().parents[2]/'.github/workflows'
        focused=(folder/'cobble-original-focused-capabilities.yml').read_text()
        final=(folder/'cobble-original-setup.yml').read_text()
        self.assertIn("COBBLE_CI_FAST_MODEL_IO: '1'",focused)
        self.assertIn("COBBLE_CI_FAST_MODEL_IO: '1'",final)
        self.assertIn("COBBLE_CI_MODEL_CACHE: '1'",final)
        from ci_focused_continuation import cache_steps
        restore,save=cache_steps('final')
        self.assertEqual(final.count(restore),4)
        self.assertEqual(final.count(save),1)
        self.assertIn('Restore pinned public desktop runtime and mobile dependency wheels',final)
        self.assertIn('Pinned mobile wheel download failed',final)
        self.assertIn('Unexpected desktop runtime digest',final)
        self.assertIn('--require-hashes',final)
        self.assertNotIn('continue-on-error:',final)

if __name__=='__main__':unittest.main()
