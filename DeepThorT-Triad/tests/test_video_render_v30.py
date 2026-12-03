import unittest
import os
from deepthort_local.video_render import captions,stamp,scene_command
from deepthort_local.render_probe import exercise
class VideoRenderTests(unittest.TestCase):
    def test_caption_intervals(self):
        text=captions([{'narration':'A flower opens.','start_sample':0,'end_sample':22050},
                       {'narration':'The garden grows.','start_sample':22050,'end_sample':44100}])
        self.assertIn('00:00:00,000 --> 00:00:01,000',text)
        self.assertIn('00:00:01,000 --> 00:00:02,000',text)
    def test_fixed_argv(self):
        argv=scene_command('ffmpeg',2,1920,1080,25)
        self.assertIn('image-02.png',argv)
        self.assertEqual(argv[-1],'clip-02.mp4')
        self.assertIn('-protocol_whitelist',argv)
        self.assertIn('libx264',argv)
    @unittest.skipIf(os.name=='nt','Native rendering is tested under the capped Windows preflight')
    def test_real_ffmpeg_fixture(self):
        self.assertEqual(exercise()['status'],'passed')

    def test_renderer_checks_admission_before_child_launch(self):
        from unittest.mock import patch
        from pathlib import Path
        from deepthort_local import video_render as vr
        stop=lambda:False
        with patch.object(vr,'await_media_headroom',side_effect=ValueError('fixture cancelled')) as admit, \
             patch('deepthort_local.triad_job.child_server') as child:
            with self.assertRaisesRegex(ValueError,'fixture cancelled'):
                vr.native_runner(['fixture'],Path('.'),stop,wait_for_resources=True)
            self.assertEqual(admit.call_args.kwargs['reserve'],vr.MEMORY)
            self.assertTrue(admit.call_args.kwargs['wait'])
            self.assertIs(admit.call_args.args[0],stop)
            child.assert_not_called()
            with self.assertRaises(ValueError):
                vr.native_runner(['fixture'],Path('.'))
            self.assertFalse(admit.call_args.kwargs['wait'])

    def test_storage_admission_waits_without_elapsed_limit(self):
        from types import SimpleNamespace
        from deepthort_local.video_render import await_render_storage
        from deepthort_local.disk_gate import STATE_RESERVE_BYTES
        samples=[0];delays=[];notes=[]
        extra=5*1024**3
        required=STATE_RESERVE_BYTES+extra
        def usage(path):
            samples[0]+=1
            return SimpleNamespace(total=100*1024**3,free=required if samples[0]>800 else required-1)
        await_render_storage('.',extra_bytes=extra,wait=True,usage=usage,
                             sleep=delays.append,notify=notes.append)
        self.assertEqual(samples[0],801)
        self.assertEqual(sum(delays),4000)
        self.assertEqual(len(notes),1)
        self.assertIn('completed scenes retained',notes[0])

    def test_storage_admission_cancellation_and_real_capacity(self):
        from types import SimpleNamespace
        from deepthort_local.video_render import await_render_storage
        from deepthort_local.disk_gate import STATE_RESERVE_BYTES
        from unittest.mock import Mock
        usage=Mock(return_value=SimpleNamespace(total=10*STATE_RESERVE_BYTES,free=0))
        sleep=Mock()
        with self.assertRaisesRegex(RuntimeError,'Insufficient render disk space'):
            await_render_storage('.',usage=usage,sleep=sleep)
        sleep.assert_not_called()
        with self.assertRaisesRegex(RuntimeError,'exceeds volume capacity'):
            await_render_storage('.',extra_bytes=10*STATE_RESERVE_BYTES,wait=True,usage=usage,sleep=sleep)
        sleep.assert_not_called()
        with self.assertRaisesRegex(ValueError,'cancelled'):
            await_render_storage('.',lambda:sleep.call_count>=2,wait=True,usage=usage,sleep=sleep)
        self.assertEqual(sleep.call_count,2)
        with self.assertRaises(OSError):
            await_render_storage('.',wait=True,usage=Mock(side_effect=OSError('missing volume')),sleep=sleep)

    def test_assembly_forecast_scales_beyond_riff_size(self):
        from deepthort_local.video_render import assembly_storage_bytes,RATE
        samples=10*3600*RATE
        clips=8*1024**3
        required=assembly_storage_bytes(samples,clips)
        self.assertGreater(required,4*1024**3)
        self.assertGreaterEqual(required,4*samples+clips+10*3600*16000)
        self.assertGreater(assembly_storage_bytes(samples*2,clips),required)
        for invalid in (0,-1,True):
            with self.assertRaises(ValueError):assembly_storage_bytes(invalid,clips)

    def test_storage_interruption_retries_only_after_cleanup(self):
        from unittest.mock import patch,Mock
        from deepthort_local import video_render as vr
        from pathlib import Path
        events=[]
        class Attempt:
            def __init__(self):self.count=0
            def __call__(self,*args,**kwargs):
                self.count+=1
                events.append('start')
                try:
                    if self.count<3:raise vr.RenderStoragePressure('measured shortage')
                    return 'verified'
                finally:events.append('cleanup')
        attempt=Attempt();notes=[]
        def delay(cancelled,seconds):events.append(('delay',seconds))
        def storage(folder,cancelled,**kwargs):
            self.assertEqual(folder,Path('.'))
            self.assertTrue(kwargs['wait'])
            events.append('admit')
        with patch.object(vr,'_render_once',side_effect=attempt), \
             patch.object(vr,'_storage_retry_delay',side_effect=delay), \
             patch.object(vr,'await_render_storage',side_effect=storage):
            self.assertEqual(vr.render('.',{}, {},'.','.',wait_for_resources=True,stage=notes.append),'verified')
        self.assertEqual(events,['start','cleanup',('delay',5),'admit',
                                 'start','cleanup',('delay',10),'admit','start','cleanup'])
        self.assertEqual(len(notes),2)
        for error,wait in ((vr.RenderStoragePressure('shortage'),False),
                           (RuntimeError('Nested child cleanup not confirmed'),True),
                           (ValueError('codec error'),True)):
            with patch.object(vr,'_render_once',side_effect=error) as once, \
                 patch.object(vr,'_storage_retry_delay') as pause:
                with self.assertRaises(type(error)):
                    vr.render('.',{}, {},'.','.',wait_for_resources=wait)
                once.assert_called_once();pause.assert_not_called()
        with patch.object(vr,'_render_once',side_effect=vr.RenderStoragePressure('shortage')), \
             patch.object(vr,'await_render_storage') as admit:
            with self.assertRaisesRegex(ValueError,'cancelled'):
                vr.render('.',{}, {},'.','.',wait_for_resources=True,cancelled=lambda:True)
            admit.assert_not_called()

    def test_dependency_pair_discovery(self):
        import tempfile
        from pathlib import Path
        from deepthort_local.video_tools import find_pair
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);old=root/'old';new=root/'new';old.mkdir();new.mkdir()
            (old/'ffmpeg.exe').write_bytes(b'fixture')
            for name in ('ffmpeg.exe','ffprobe.exe'):(new/name).write_bytes(b'fixture')
            which=lambda name:str(old/name) if (old/name).is_file() else None
            self.assertIsNone(find_pair(windows=True,which=which,extra_dirs=[]))
            self.assertEqual(find_pair(windows=True,which=which,extra_dirs=[new]),
                             tuple(str((new/name).resolve()) for name in ('ffmpeg.exe','ffprobe.exe')))
            (old/'ffprobe.exe').write_bytes(b'fixture')
            self.assertEqual(find_pair(windows=True,which=which,extra_dirs=[new]),
                             tuple(str((old/name).resolve()) for name in ('ffmpeg.exe','ffprobe.exe')))
