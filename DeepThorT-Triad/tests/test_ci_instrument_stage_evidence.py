import copy,json,unittest
from ci_native_audio_tools import score_bytes,sha
from ci_instrument_stage_evidence import verify_stage
from deepthort_local import instrument_stage, instrumental_synthesis
from tests.test_instrument_stage import fixture

class StageEvidenceTests(unittest.TestCase):
    def test_native_design_bound_to_same_midi_and_mix(self):
        cfg,s=fixture()
        source=json.dumps(cfg).encode();prepared=dict(s,synthesis_sha256=sha(source))
        calls=[{'answer':json.dumps({'spec':s,'output':'stage.zip'}),'generation':{'budget_observed':True}}]
        raw=instrument_stage.bundle(prepared,cfg,score_bytes())[0]
        audio,receipt=instrumental_synthesis.render(score_bytes(),cfg);receipt['sha256']=sha(audio)
        pack,meta,proof=verify_stage(raw,prepared,calls,source,audio,receipt)
        self.assertEqual(pack['mix.wav'],audio)
        self.assertEqual(meta['composition_sha256'],sha(score_bytes()))
        self.assertLessEqual(proof['stem_sum_max_error_pcm'],1)
        bad=copy.deepcopy(prepared);bad['designs'][0]['pieces'][0]['scale']=[2,2,2]
        with self.assertRaises(ValueError):verify_stage(raw,bad,calls,source,audio,receipt)
        with self.assertRaises(ValueError):verify_stage(raw,prepared,calls,source+b' ',audio,receipt)
        with self.assertRaises(ValueError):verify_stage(raw,prepared,calls,source,audio+b'x',receipt)
    def test_repeated_silhouette_native_repair_is_preserved(self):
        cfg,s=fixture();original=copy.deepcopy(s)
        original['designs'][1]['pieces']=copy.deepcopy(original['designs'][0]['pieces'])
        source=json.dumps(cfg).encode();prepared=dict(s,synthesis_sha256=sha(source))
        calls=[{'answer':json.dumps({'spec':original,'output':'stage.zip'}),'generation':{'budget_observed':True}},
               {'answer':json.dumps({'design':s['designs'][1]}),'generation':{'budget_observed':True}}]
        raw=instrument_stage.bundle(prepared,cfg,score_bytes())[0]
        audio,receipt=instrumental_synthesis.render(score_bytes(),cfg);receipt['sha256']=sha(audio)
        verify_stage(raw,prepared,calls,source,audio,receipt)
        with self.assertRaises(ValueError):verify_stage(raw,prepared,calls[:1],source,audio,receipt)
if __name__=='__main__':unittest.main()
