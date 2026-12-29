"""Verifier contracts only; local waveform fixture is never counted as SAPI."""
from copy import deepcopy
from pathlib import Path
import unittest,tempfile
from tests import test_ci_native_video_plan as fixture
from ci_native_video_narration import bound_storyboard,audit_audio
from deepthort_local.reasoning_council import sha
from deepthort_local.video_planning import canonical
from deepthort_local.triad_profiles import ALL_PROFILES
from deepthort_local.local_speech import BACKEND
from deepthort_local.render_probe import FixtureVoice
from deepthort_local.local_speech import narrate

class NarrationProofContract(unittest.TestCase):
    def setup_story(self):
        f=fixture.NativeVideoPlanContract();f.setUp()
        build={'source_commit':'a'*40,'source_tree':'b'*40,'setup_sha256':'c'*64}
        receipt={**build,'scope':'installed-broker-native-video-plan','platform':'win32',
                 'accepted_plan_reopened_without_native_calls':True,'local_visual_plan_verified':True,
                 'whole_release_verified':False,'plan':f.plan,'plan_sha256':sha(canonical(f.plan)),
                 'native_calls':{'janus':3,'sentinel':3},
                 'native_receipts':[{'role':r,'pid':i+10,'observed':True,'answer':'synthetic'}
                                    for i,r in enumerate(('janus','sentinel')) for _ in range(3)],
                 'model_revisions':{r:ALL_PROFILES[r][2] for r in ('janus','sentinel')}}
        return build,receipt,f

    def test_wrong_build_or_storyboard_cannot_be_narrated(self):
        b,r,f=self.setup_story()
        self.assertEqual(bound_storyboard(b,r),(f.req,f.plan))
        for key,value in [('source_commit','d'*40),('whole_release_verified',True),('plan_sha256','e'*64)]:
            bad=deepcopy(r);bad[key]=value
            with self.assertRaises(ValueError):bound_storyboard(b,bad)
        bad=deepcopy(r);bad['plan']['scripts'][0]['narration']='Different brass lantern story'
        with self.assertRaises(ValueError):bound_storyboard(b,bad)

    def test_duplicate_audio_or_text_digest_rejected(self):
        _,_,f=self.setup_story()
        with tempfile.TemporaryDirectory() as d:
            # Known deliberately identical waveform for both scenes is rejected.
            manifest,path=narrate(Path(d),f.req,f.plan,backend=FixtureVoice())
            with self.assertRaisesRegex(ValueError,'Distinct actual speech'):audit_audio(f.plan,manifest,path)
            bad=deepcopy(manifest);bad['scenes'][0]['text_sha256']='f'*64
            with self.assertRaisesRegex(ValueError,'Narration text'):audit_audio(f.plan,bad,path)
