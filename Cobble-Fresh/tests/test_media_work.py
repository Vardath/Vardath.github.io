from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest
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
            self.assertEqual(result[1:3],('voice.wav','clip.mp4'))
            self.assertEqual(result[-1],31/24)
            plan['video']='../outside.mp4'
            (p/'plan.json').write_text(json.dumps(plan))
            with self.assertRaises(ValueError):
                audiovisual_plan(p,'plan.json')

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
