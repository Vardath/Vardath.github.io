import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cobble.local_landscape import check_scene, render_scene


class LandscapeTest(unittest.TestCase):
    scene={'sky':'#183454','ground':'#ca6a20','horizon_y':104,
           'sun':'#ffe069','sun_center':[48,38],'sun_radius':16}

    def test_rejects_non_geometry_and_clipping(self):
        for bad in (dict(self.scene,script='print(1)'),dict(self.scene,sun_center=[5,10]),
                    dict(self.scene,sun_center=[48,100]),dict(self.scene,sun=self.scene['sky']),
                    dict(self.scene,horizon_y=True),dict(self.scene,sun_radius=100)):
            with self.subTest(scene=bad),self.assertRaises(ValueError):
                check_scene(json.dumps(bad))

    def test_reopens_requested_colors(self):
        from PIL import Image
        with TemporaryDirectory() as folder:
            dst=Path(folder)/'opening.png'
            render_scene(check_scene(json.dumps(self.scene)),dst)
            with Image.open(dst) as reopened:
                self.assertEqual(reopened.size,(256,144))
                self.assertEqual(reopened.getpixel((48,38)),(255,224,105))
                self.assertEqual(reopened.getpixel((0,143)),(202,106,32))

    def test_valid_geometry_with_wrong_owner_color_is_rejected_and_revised(self):
        import sys
        from types import SimpleNamespace
        from unittest.mock import patch
        from PIL import Image
        from cobble.local_landscape import illustrate

        wrong=dict(self.scene,sun='#ff0000',sun_center=[193,40])
        right=dict(self.scene,sun='#ffe069',sun_center=[193,40])
        proposals=iter([wrong,right])
        prompts=[]
        revisions=[]
        def generate(prompt,**kwargs):
            prompts.append(prompt)
            return SimpleNamespace(texts=[json.dumps(next(proposals))])
        boundary=SimpleNamespace(VLMPipeline=lambda *a,**k:SimpleNamespace(generate=generate),
                                 GenerationConfig=SimpleNamespace)
        with TemporaryDirectory() as folder,patch.dict(sys.modules,{'openvino_genai':boundary}):
            file=Path(folder)/'right.png'
            illustrate(folder,'landscape with sun #ffe069; sun on the right',file,on_revision=revisions.append)
            with Image.open(file) as image:
                self.assertEqual(image.getpixel((193,40)),(255,224,105))
        self.assertEqual(len(prompts),2)
        self.assertIn('owner’s exact color #ffe069',revisions[0])
        self.assertIn(revisions[0],prompts[1])

    def test_inconsistent_prompt_and_limited_offline_mode(self):
        from cobble.local_landscape import constraints,owner_scene,verify_constraints
        for body in ('sky #112233 and sky #332211','sun on the left and sun on the right'):
            with self.subTest(body=body),self.assertRaises(ValueError):
                constraints(body)
        with self.assertRaisesRegex(ValueError,'right third'):
            verify_constraints(self.scene,constraints('sun on the right'))
        self.assertIsNone(owner_scene('mountains and a lake at dusk'))
        manual=owner_scene('sky #112244, ground #226644, sun #ffbb33; sun on the right')
        self.assertEqual(manual['sun_center'],[192,49])
