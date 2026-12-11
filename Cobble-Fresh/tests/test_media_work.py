from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest
from cobble.media_work import audiovisual_plan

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
