import copy,json,unittest
from tests.test_acoustic_runtime_bank import fixture
from deepthort_local import acoustic_runtime_bank as bank
from ci_acoustic_bank_evidence import verify_bank,sha

class BankProofTests(unittest.TestCase):
    def test_exact_model_physics_and_pcm(self):
        audio,spec=fixture();draft=dict(spec=spec,output='bank.zip')
        calls=[{'answer':json.dumps(draft),'generation':{'budget_observed':True}}]
        raw,m=bank.generate(audio,spec);receipt=dict(sha256=sha(raw),manifest=m,source_unchanged=True)
        _,_,proof=verify_bank(raw,draft,calls,audio,receipt)
        self.assertEqual((proof['air_20m_delay_frames'],proof['water_20m_delay_frames']),(1285,297))
        with self.assertRaises(ValueError):verify_bank(raw+b'x',draft,calls,audio,receipt)
        bad=copy.deepcopy(draft);bad['spec']['worlds'][0]['medium']['pressure_pa']=101300
        with self.assertRaises(ValueError):verify_bank(raw,bad,calls,audio,receipt)
        with self.assertRaises(ValueError):verify_bank(raw,draft,[],audio,receipt)
if __name__=='__main__':unittest.main()
