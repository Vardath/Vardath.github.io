"""Exact rendering receipt contracts; no replacement for native video gate."""
from copy import deepcopy
import unittest
from tests import test_ci_native_video_plan as fixture
from ci_native_video_render import audit_images,verify_captions
from deepthort_local.reasoning_council import sha
from deepthort_local.video_planning import canonical
from deepthort_local.multimedia_profile import REVISION
from deepthort_local.video_render import captions

class NativeVideoRenderContracts(unittest.TestCase):
    def setUp(self):
        f=fixture.NativeVideoPlanContract();f.setUp()
        self.plan=f.plan
        self.assets={'plan_sha256':sha(canonical(self.plan)),'binding':self.plan['binding'],
                     'missing':[],'rendered':False,'publication_rights_verified':False,
                     'scenes':[{'scene':r['scene'],'source':{'type':'generate','engine':'pinned OpenVINO SD1.5 INT8 CPU',
                        'model_revision':REVISION,'prompt_sha256':sha(r['visual']),'model_receipt_sha256':'a'*64},
                         'image':{'width':384,'height':384,'sha256':str(i+1)*64}}
                          for i,r in enumerate(self.plan['scripts'])]}

    def test_strict_model_and_distinct_actual_image_binding(self):
        self.assertEqual(audit_images(self.plan,self.assets),self.assets['scenes'])
        for field,value in [('model_revision','new'),('engine','synthetic'),('prompt_sha256','f'*64)]:
            bad=deepcopy(self.assets);bad['scenes'][0]['source'][field]=value
            with self.assertRaisesRegex(ValueError,'mismatch'):audit_images(self.plan,bad)
        bad=deepcopy(self.assets);bad['scenes'][1]['image']['sha256']=bad['scenes'][0]['image']['sha256']
        with self.assertRaisesRegex(ValueError,'identical'):audit_images(self.plan,bad)

    def test_exact_subtitle_text_spans_multiple_cues(self):
        def rows():
            return [dict(r,start_sample=i*220500,end_sample=(i+1)*220500) for i,r in enumerate(self.plan['scripts'])]
        self.plan['scripts'][0]['narration']+=' '+('The lamp glowed while rain washed the ground. '*4).strip()
        text=captions(rows())
        self.assertTrue(verify_captions(self.plan,text))
        with self.assertRaisesRegex(ValueError,'lost'):verify_captions(self.plan,text.replace('lamp','tree'))
