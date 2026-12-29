import json
import tempfile
import unittest
from pathlib import Path
from deepthort_local.creative_core import (
    create_midi, parse_score, midi, budget_ok, GIB, BUDGET, is_midi_request)
from deepthort_local.creative_profile import manifest, REVISION, FILES, MIN_BYTES, installed

SCORE={'bpm':100,'notes':[[60,480],[62,480],[64,480],[65,480]]}


class CreativeCoreTests(unittest.TestCase):
    def test_real_midi_file_from_scripted_worker(self):
        def generate(folder,cancelled,notify):
            req=json.loads((folder/'request.json').read_text('utf-8'))
            self.assertEqual(req['requester'],'janus')
            self.assertIn('ascending',req['brief'])
            return json.dumps(SCORE),42
        with tempfile.TemporaryDirectory() as tmp:
            folder,receipt=create_midi(root=tmp,requester='janus',scope='project:job:1',
                brief='Create ascending MIDI',generate=generate,accept=lambda s:s==SCORE)
            raw=(folder/'score.mid').read_bytes()
            self.assertEqual(raw[:14],bytes.fromhex('4d546864000000060000000101e0'))
            self.assertEqual(int.from_bytes(raw[18:22],'big'),len(raw)-22)
            self.assertIn(bytes.fromhex('00ff51030927c0'),raw)
            self.assertEqual(raw.count(bytes.fromhex('0080')),0)
            for p in (60,62,64,65):
                self.assertIn(bytes([0,0x90,p,80,0x83,0x60,0x80,p,0]),raw)
            self.assertFalse(receipt['native_inference_verified'])
            self.assertFalse(receipt['project_publication_authorized'])
            self.assertEqual(json.loads((folder/'receipt.json').read_text('utf-8')),receipt)

    def test_invalid_or_wrong_output_not_published(self):
        for answer in ('{"bpm":100,"bpm":90,"notes":[]}',json.dumps({'bpm':100,'notes':[[60,480]]*4})):
            with tempfile.TemporaryDirectory() as tmp:
                with self.assertRaises(ValueError):
                    create_midi(root=tmp,requester='user',scope='a',brief='MIDI',
                        generate=lambda *x:(answer,42),accept=lambda s:s==SCORE)
                folders=list((Path(tmp)/'state'/'creative-tasks').iterdir())
                self.assertEqual(len(folders),1)
                self.assertFalse((folders[0]/'score.mid').exists())
                self.assertTrue((folders[0]/'failure.json').exists())

    def test_scope_cancel_and_routing(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                create_midi(root=tmp,requester='unknown',scope='a',brief='MIDI')
            with self.assertRaises(RuntimeError):
                create_midi(root=tmp,requester='user',scope='a',brief='MIDI',cancelled=lambda:True)
        self.assertTrue(is_midi_request('Compose a short MIDI melody'))
        self.assertFalse(is_midi_request('Explain how to create MIDI'))
        self.assertFalse(is_midi_request('Create a game with MIDI music'))
        self.assertFalse(is_midi_request('Create a MIDI file and edit my project'))

    def test_numeric_pitch_lists_do_not_bypass_compound_request_guard(self):
        for brief in (
            'Create MIDI pitches 60, 62, 64, and 65.',
            'Please make MIDI with notes 60, 62, 64 and 65 in this order.',
        ):
            self.assertTrue(is_midi_request(brief),brief)
        for brief in (
            'Create MIDI pitches 60, 62, 64, and 128.',
            'Create MIDI pitches 60, 62, 64, and 65 and edit my project.',
            'Create MIDI pitches 60, 62, 64, and 65, edit my project.',
            'Create MIDI pitches 60, 62, 64, and 65. Then edit my project.',
            'Create a game with MIDI pitches 60, 62, 64, and 65.',
            'Write a script and generate MIDI pitches 60, 62, 64, and 65.',
        ):
            self.assertFalse(is_midi_request(brief),brief)

    def test_strict_score_validation(self):
        for invalid in (
            {'bpm':True,'notes':SCORE['notes']},
            {'bpm':100,'notes':[[128,480]]*4},
            {'bpm':100,'notes':[[60,0]]*4},
            {'bpm':100,'notes':SCORE['notes'],'command':'run anything'}):
            with self.assertRaises(ValueError):parse_score(json.dumps(invalid))
        self.assertEqual(parse_score(json.dumps(SCORE)),SCORE)

    def test_memory_admission(self):
        self.assertTrue(budget_ok(20*GIB,20*GIB,40*GIB,10*GIB))
        self.assertFalse(budget_ok(20*GIB,20*GIB,40*GIB,13*GIB))
        self.assertFalse(budget_ok(20*GIB,8*GIB,40*GIB,10*GIB))

    def test_commit_headroom_is_not_physical_preallocation(self):
        # 7 GiB isolated cap plus 1 GiB root headroom, 4 GiB physical reserve.
        self.assertTrue(budget_ok(32*GIB,6*GIB,40*GIB,23*GIB,available_commit=12*GIB))
        self.assertFalse(budget_ok(32*GIB,6*GIB,40*GIB,23*GIB))
        self.assertFalse(budget_ok(32*GIB,6*GIB,40*GIB,25*GIB,available_commit=12*GIB))
        self.assertFalse(budget_ok(32*GIB,3*GIB,40*GIB,23*GIB,available_commit=12*GIB))
        self.assertFalse(budget_ok(32*GIB,6*GIB,40*GIB,23*GIB,available_commit=7*GIB))
        self.assertFalse(budget_ok(32*GIB,6*GIB,40*GIB,23*GIB,extra=2*GIB,available_commit=12*GIB))
    def test_admission_retry_cancel_and_exhaustion(self):
        from unittest.mock import patch
        from deepthort_local import creative_core as core
        denied={'admitted':False,'commit_source':'current','job_commit_bytes':25*GIB,
            'job_cap_bytes':32*GIB,'available_physical_bytes':6*GIB,'available_commit_bytes':12*GIB}
        allowed=dict(denied,admitted=True)
        notes=[];times=[0]
        def sleep(seconds):times[0]+=seconds
        with patch.object(core,'creative_admission_sample',side_effect=[denied,allowed]) as probe:
            core.await_creative_headroom(lambda:False,notes.append,clock=lambda:times[0],sleep=sleep)
            self.assertEqual(probe.call_count,2)
            self.assertEqual(len(notes),1)
        self.assertIsNone(core.ADMISSION_WAIT_SECONDS)
        times[0]=0
        with patch.object(core,'creative_admission_sample',side_effect=[denied]*180+[allowed]):
            core.await_creative_headroom(lambda:False,notes.append,clock=lambda:times[0],sleep=sleep)
            self.assertEqual(times[0],360)
        times[0]=0
        with patch.object(core,'creative_admission_sample',return_value=denied):
            with self.assertRaisesRegex(RuntimeError,'cancelled'):
                core.await_creative_headroom(lambda:times[0]>=360,notes.append,clock=lambda:times[0],sleep=sleep)
        with patch.object(core,'creative_admission_sample',return_value=denied),patch.object(core,'ADMISSION_WAIT_SECONDS',2):
            with self.assertRaisesRegex(RuntimeError,'free commit 12.00 GiB'):
                core.await_creative_headroom(lambda:False,notes.append,clock=lambda:times[0],sleep=sleep)
            with self.assertRaisesRegex(RuntimeError,'cancelled'):
                core.await_creative_headroom(lambda:True,notes.append,clock=lambda:times[0],sleep=sleep)

    def test_current_commit_not_historical_peak_for_creative_admission(self):
        import ctypes
        from deepthort_local.triad_job import JobMemoryUsage,admission_commit
        def query(job,kind,buffer,size,returned):
            self.assertEqual(kind,28)
            self.assertEqual(size,ctypes.sizeof(JobMemoryUsage))
            value=ctypes.cast(buffer,ctypes.POINTER(JobMemoryUsage)).contents
            value.JobMemory=10*GIB
            value.PeakJobMemoryUsed=16*GIB
            return True
        commit,source=admission_commit(query,None,16*GIB)
        self.assertEqual((commit,source),(10*GIB,'current'))
        self.assertTrue(budget_ok(20*GIB,20*GIB,40*GIB,commit))
        self.assertFalse(budget_ok(20*GIB,20*GIB,40*GIB,16*GIB))
        self.assertEqual(admission_commit(lambda *a:False,None,16*GIB),(16*GIB,'peak_fallback'))
        self.assertFalse(budget_ok(20*GIB,8*GIB,40*GIB,commit))

    def test_pinned_multimodal_profile(self):
        entries=[{'rfilename':name,'size':MIN_BYTES if name=='openvino_language_model.bin' else 10,
                  'lfs':{'sha256':'a'*64}} for name in FILES]
        data={'sha':REVISION,'siblings':entries}
        self.assertEqual(set(manifest(data)['files']),FILES)
        with self.assertRaises(ValueError):manifest({'sha':'wrong','siblings':entries})
        with self.assertRaises(ValueError):manifest({'sha':REVISION,'siblings':entries[:-1]})
        with tempfile.TemporaryDirectory() as tmp:self.assertFalse(installed(tmp))




class CreativeRuntimeLeaseTests(unittest.TestCase):
    def test_installer_blocks_parent_before_readiness_or_launch(self):
        from unittest.mock import patch
        from deepthort_local import creative_core as core, triad_job
        from deepthort_local.intelligence_mode_readiness import installation_guard
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with (patch.object(core,'ROOT',root),patch.object(core,'installed') as ready,
                  patch.object(triad_job,'child_server') as launch):
                with installation_guard(root):
                    with self.assertRaisesRegex(RuntimeError,'busy'):
                        core.native_generate(root,lambda:False,lambda message:None)
                ready.assert_not_called()
                launch.assert_not_called()

    def test_parent_lease_survives_child_cleanup_and_cancellation(self):
        from contextlib import contextmanager
        from unittest.mock import patch
        from deepthort_local import creative_core as core, triad_job
        from deepthort_local.intelligence_mode_readiness import installation_guard,runtime_read_guard
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            phases=[]
            def check(phase):
                with self.assertRaisesRegex(RuntimeError,'busy'):
                    with installation_guard(root):pass
                with runtime_read_guard(root):pass
                phases.append(phase)
            @contextmanager
            def group(**kwargs):
                check('group')
                try:yield 7
                finally:check('group cleanup')
            @contextmanager
            def child(*args,**kwargs):
                check('launch')
                try:yield 42,lambda:True
                finally:check('child cleanup')
            def ready():
                check('readiness')
                return True
            checks=iter((False,True))
            with (patch.object(core,'ROOT',root),patch.object(core,'installed',side_effect=ready),
                  patch.object(core,'specialist_group',group),patch.object(triad_job,'child_server',child)):
                with self.assertRaisesRegex(RuntimeError,'cancelled'):
                    core.native_generate(root,lambda:next(checks),lambda message:None)
            self.assertEqual(phases,['readiness','group','launch','child cleanup','group cleanup'])
            with installation_guard(root):pass

    def test_child_independently_blocks_mutation_and_releases_on_error(self):
        from unittest.mock import patch
        import creative_worker as worker
        from deepthort_local import triad_job,win_cpu_cap,native_offline
        from deepthort_local.intelligence_mode_readiness import installation_guard,runtime_read_guard
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            def offline():
                with self.assertRaisesRegex(RuntimeError,'busy'):
                    with installation_guard(root):pass
                with runtime_read_guard(root):pass
                raise RuntimeError('synthetic child failure')
            with (patch.object(worker,'ROOT',root),patch.object(triad_job,'verify_root_cap'),
                  patch.object(win_cpu_cap,'suppress_native_error_dialogs'),
                  patch.object(native_offline,'disable_openvino_telemetry',side_effect=offline) as probe):
                with installation_guard(root):
                    with self.assertRaisesRegex(RuntimeError,'busy'):worker.main()
                probe.assert_not_called()
                with runtime_read_guard(root):
                    with self.assertRaisesRegex(RuntimeError,'synthetic child failure'):worker.main()
                probe.assert_called_once()
            with installation_guard(root):pass


if __name__=='__main__':
    unittest.main()
