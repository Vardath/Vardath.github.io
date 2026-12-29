from hashlib import sha256
from pathlib import Path
from struct import pack
from tempfile import TemporaryDirectory
import json
import unittest
import wave
from unittest.mock import patch
from cobble.media_work import audiovisual_plan, MediaWorker
from cobble.state import State
from cobble.video import checkpoint_slices

class MediaWork(unittest.TestCase):
    def test_scoped_storyboard_plan_and_duration(self):
        with TemporaryDirectory() as directory:
            p=Path(directory)
            (p/'speech.txt').write_text('Here is a short example.')
            (p/'scene.ppm').write_bytes(b'P6\n8 8\n255\n'+b'\xff\x00\x00'*64)
            plan={'script':'speech.txt','narration':'voice.wav','video':'clip.mp4',
                  'scenes':[{'image':'scene.ppm','seconds':1.3}]}
            (p/'plan.json').write_text(json.dumps(plan))
            result=audiovisual_plan(p,'plan.json')
            # CI's Windows temp root may be an alias. Also prove on every OS
            # that a noncanonical root accepts its own files, not its siblings.
            (p/'fixture').mkdir()
            aliased=p/'fixture'/'..'
            self.assertEqual(audiovisual_plan(aliased,'plan.json'),result)
            with self.assertRaises(ValueError):
                audiovisual_plan(aliased,'../plan.json')
            self.assertEqual(result[1:3],('voice.wav','clip.mp4'))
            self.assertEqual(result[-1],31/24)
            plan['video']='../outside.mp4'
            (p/'plan.json').write_text(json.dumps(plan))
            with self.assertRaises(ValueError):
                audiovisual_plan(p,'plan.json')

    def test_resumed_timed_video_rechecks_audible_length_of_saved_wav(self):
        with TemporaryDirectory() as directory:
            root=Path(directory).resolve()
            (root/'speech.txt').write_text('Short fixed test.')
            (root/'scene.ppm').write_bytes(b'P6\n8 8\n255\n'+bytes((20,40,80))*64)
            (root/'plan.json').write_text(json.dumps({'script':'speech.txt','narration':'voice.wav',
                'video':'clip.mp4','scenes':[{'image':'scene.ppm','seconds':6}]}))
            state=State(root/'state.sqlite')
            worker=MediaWorker(state,'project','chat',root)
            self.addCleanup(worker.close)
            with patch('cobble.media_work.media_tool'),patch.object(worker.pool,'submit'):
                worker.enqueue('Produce a 6-second narrated video from plan.json requiring at least 3 seconds of speech.')
            wav=root/'voice.wav'
            with wave.open(str(wav),'wb') as sound:
                sound.setparams((1,2,16000,0,'NONE','not compressed'))
                sound.writeframes(pack('<hh',1100,-1100)*4000 + bytes(16000*2*5))
            digest=sha256(wav.read_bytes()).hexdigest()
            lease=state.claim_work(1)
            state.progress(1,'running','running','Completed WAV',1,lease=lease,narration_checkpoint=(digest,5.5))
            self.assertEqual(state.detect_expired('project','chat',clock=lambda: 1e10),(1,))
            self.assertTrue(worker.continue_job(1))
            worker.pool.shutdown(wait=True)
            order=state.latest_work('project','chat',1)
            self.assertEqual((order['state'],order['saved']),('failed',1))
            self.assertIn('0.500 seconds of audible narration',order['detail'])
            self.assertEqual(sha256(wav.read_bytes()).hexdigest(),digest)
            self.assertFalse((root/'clip.mp4').exists())

    def test_ten_hour_narrated_request_has_durable_measurable_production_contract(self):
        with TemporaryDirectory() as directory:
            root=Path(directory).resolve()
            paragraph=' '.join(['A local structural fixture with eight illustrated chapters.']*11)
            script='\n\n'.join(f'Chapter {ordinal}. '+paragraph for ordinal in range(1100))
            (root/'script.txt').write_text(script,encoding='utf-8')
            (root/'scene.ppm').write_bytes(b'P6\n8 8\n255\n'+b'\xff\x00\x00'*64)
            story={'script':'script.txt','narration':'voice.wav','video':'clip.mp4',
                   'scenes':[{'image':'scene.ppm','seconds':3000} for _ in range(12)]}
            (root/'story.json').write_text(json.dumps(story),encoding='utf-8')
            state=State(root/'state.sqlite')
            worker=MediaWorker(state,'project','chat',root)
            request='Produce a 10-hour narrated video from story.json.'
            try:
                with patch('cobble.media_work.media_tool'),patch.object(worker.pool,'submit') as dispatch:
                    result=worker.enqueue(request)
                    self.assertIn('36000-second resumable plan',result)
                    dispatch.assert_called_once_with(worker.build,1)
                    mismatch=worker.enqueue('Produce a 9-hour narrated video from story.json.')
                    self.assertIn('not the requested',mismatch)
                    self.assertEqual(dispatch.call_count,1)
                reopened=State(root/'state.sqlite')
                job=reopened.media_order('project','chat',1)
                meta=json.loads(job['plan'])
                contract=meta['production_contract']
                self.assertEqual(job['state'],'queued')
                self.assertEqual(contract['verified_frame_budget'],864000)
                self.assertEqual(contract['requested_seconds'],36000)
                self.assertEqual(contract['minimum_measured_speech_seconds'],18000)
                self.assertEqual(contract['script_sections'],2200)
                self.assertEqual(contract['script_sha256'],meta['inputs']['script.txt'])
                self.assertEqual(sum(checkpoint_slices(contract['verified_frame_budget'])),864000)
                self.assertFalse((root/'clip.mp4').exists(), 'Structure verification must not claim a render')
            finally:
                worker.close()

    def test_cancel_active_encoding_reaps_child_and_keeps_verified_narration(self):
        import subprocess
        import sys
        from time import monotonic,sleep
        from threading import Event
        from cobble.video import VideoRenderer
        with TemporaryDirectory() as directory:
            root=Path(directory).resolve()
            (root/'speech.txt').write_text('Short synthetic test.')
            (root/'scene.ppm').write_bytes(b'P6\n8 8\n255\n'+bytes((20,40,80))*64)
            (root/'plan.json').write_text(json.dumps({'script':'speech.txt','narration':'voice.wav',
                'video':'clip.mp4','scenes':[{'image':'scene.ppm','seconds':6}]}))
            state=State(root/'state.sqlite')
            worker=MediaWorker(state,'project','chat',root)
            startup=Event()
            children=[]
            real_popen=subprocess.Popen
            def started(*args,**kwargs):
                child=real_popen(*args,**kwargs)
                children.append(child)
                startup.set()
                return child
            def make_voice(*args,**options):
                with wave.open(str(root/'voice.wav'),'wb') as sound:
                    sound.setparams((1,2,16000,0,'NONE','not compressed'))
                    sound.writeframes(pack('<hh',1100,-1100)*8000)
                return {'actual_seconds':1}
            def encode(renderer,*args,**kwargs):
                renderer._exec([sys.executable,'-I','-c',
                                'import pathlib,time; pathlib.Path("encoding.started").touch(); time.sleep(12)'])
                self.fail('Encoding should have been cancelled before normal completion')
            try:
                with patch('cobble.media_work.media_tool'),patch('cobble.video.media_tool'), \
                     patch('cobble.media_work.narrate',side_effect=make_voice), \
                     patch.object(VideoRenderer,'render',encode),patch('cobble.media_process.Popen',side_effect=started):
                    result=worker.enqueue('Produce a narrated video from plan.json.')
                    self.assertEqual(result.work_id,1)
                    self.assertTrue(startup.wait(3))
                    deadline=monotonic()+3
                    while not (root/'encoding.started').is_file() and monotonic()<deadline:
                        sleep(.015)
                    self.assertTrue((root/'encoding.started').is_file())
                    self.assertEqual(state.cancel_work('project','chat',1),(1,))
                    self.assertTrue(worker.pool.submit(lambda: True).result(timeout=3))
                    self.assertEqual(len(children),1)
                    self.assertIsNotNone(children[0].poll())
                order=state.latest_work('project','chat',1)
                self.assertEqual((order['state'],order['saved']),('cancelled',1))
                self.assertTrue((root/'voice.wav').is_file())
                self.assertFalse((root/'clip.mp4').exists())
            finally:
                worker.pool.shutdown(wait=True)
