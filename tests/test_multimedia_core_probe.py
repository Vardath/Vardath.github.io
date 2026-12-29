import tempfile
import unittest
from pathlib import Path
from deepthort_local.multimedia_core_probe import exercise


class MultimediaCoreTests(unittest.TestCase):
    def test_absent_model_is_blocked_not_passed(self):
        with tempfile.TemporaryDirectory() as root:
            result = exercise(root)
            self.assertEqual(result['status'], 'blocked')
            self.assertIn('not detected', result['detail'])

    def test_legacy_weights_are_not_fourth_core(self):
        with tempfile.TemporaryDirectory() as root:
            model = Path(root) / 'models' / 'stable-diffusion-v1-5'
            model.mkdir(parents=True)
            (model / 'model_index.json').write_text('{}')
            for part in ('unet', 'vae', 'text_encoder'):
                (model / part).mkdir()
                (model / part / 'model.safetensors').write_bytes(b'fixture')
            result = exercise(root)
            self.assertEqual(result['status'], 'blocked')
            self.assertEqual(result['evidence']['count'], 3)
            self.assertIn('presence only', result['detail'])

    def test_diagnostic_reports_low_commit_without_waiting_or_loading(self):
        from unittest.mock import patch
        from deepthort_local import creative_core as core
        s={'admitted':False,'available_commit_bytes':5*2**30,
           'available_physical_bytes':8*2**30,'job_commit_bytes':18*2**30,
           'job_cap_bytes':32*2**30,'commit_source':'current'}
        with patch.object(core,'creative_admission_sample',return_value=s) as sample, \
             patch.object(core.time,'sleep') as sleep:
            with self.assertRaisesRegex(RuntimeError,r'free commit 5.00 GiB; requires 8.00 GiB'):
                core.await_creative_headroom(lambda:False,lambda n:None,wait=False)
        sample.assert_called_once_with()
        sleep.assert_not_called()

    def test_busy_language_worker_gets_time_to_finish_before_real_gemma_call(self):
        from unittest.mock import patch,Mock
        from deepthort_local.triad_profiles import PROFILES
        def health(busy):
            return {'pid':99,'ready':True,'offline':True,'backend':'native-openvino-ir-cpu',
                    'models':{role:{'name':p[0],'resident':True,'pid':100+i,'busy':busy}
                              for i,(role,p) in enumerate(PROFILES.items())}}
        sample=Mock(side_effect=[health(True),health(False),health(False)])
        receipt={'pid':777,'sha256':'fixture'}
        with (patch('deepthort_local.creative_profile.installed',return_value=True),
              patch('deepthort_local.creative_core.create_midi',return_value=(None,receipt)) as create,
              patch('time.sleep')):
            result=exercise('.',health=sample,expected_pid=99,wait_idle_seconds=3)
        self.assertEqual(result['status'],'passed',result)
        self.assertEqual(sample.call_count,3)
        create.assert_called_once()
        self.assertTrue(create.call_args.kwargs['accept']({'bpm':100,'notes':[[60,480],[62,480],[64,480],[65,480]]}))
        self.assertFalse(create.call_args.kwargs['accept']({'bpm':100,'notes':[]}))

    def test_cancelled(self):
        self.assertEqual(exercise('.', cancelled=lambda: True)['status'], 'cancelled')


if __name__ == '__main__':
    unittest.main()
