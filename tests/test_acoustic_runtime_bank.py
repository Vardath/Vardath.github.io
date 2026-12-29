import io,json,tempfile,unittest,zipfile
from pathlib import Path
from unittest.mock import Mock
from deepthort_local import acoustic_runtime_bank as bank,acoustic_propagation as acoustic
from deepthort_local.chat_action_router import resolve,prepare_typed
from tests.test_ci_native_audio_tools import NativeAudioProofTests

def fixture():
    _,audio,_=NativeAudioProofTests().music()
    def world(id,kind,**params):return dict(id=id,medium=dict(kind=kind,absorption_low_db_m=0,absorption_high_db_m=.1,**params),
                distances_m=[5,20],occlusion_db=0,reflections=[])
    spec=dict(audio='band.wav',worlds=[
        world('air','gas',temperature_k=293.15,molar_mass_kg=.02897,gamma=1.4,pressure_pa=101325),
        world('water','liquid',density_kg_m3=1000,bulk_modulus_pa=2200000000,pressure_pa=201325),
        world('vacuum','vacuum')],reference_distance_m=1,crossover_hz=500,listener_low_db=0,listener_high_db=0)
    return audio,spec

class AcousticBankTests(unittest.TestCase):
    def test_exact_pcm_and_runtime_selection(self):
        audio,s=fixture();raw,m=bank.generate(audio,s)
        a,b,c=[row['clips'][1] for row in m['worlds']]
        self.assertGreater(a['delay_frames'],b['delay_frames'])
        self.assertEqual(b['delay_frames'],297)
        self.assertTrue(c['blocked_by_vacuum'])
        self.assertEqual(c['peak_pcm'],0)
        self.assertLess(a['peak_pcm'],m['worlds'][0]['clips'][0]['peak_pcm'])
        self.assertEqual(bank.checked_request(s,'Three worlds: air, water, vacuum. All use distances 5 and 20 m.'),s)
        with self.assertRaises(ValueError):bank.checked_request(s,'Three worlds: air, water, vacuum. All use distances 5 and 25 m.')
        self.assertEqual(bank.select(m,'water',12.5)['distance_m'],5)
        self.assertEqual(bank.select(m,'water',13)['distance_m'],20)
        with self.assertRaises(ValueError):bank.select(m,'water',30)
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            for world,record in zip(s['worlds'],m['worlds']):
                for clip in record['clips']:
                    samples,_=acoustic.render(audio,bank.path_spec(s,world,clip['distance_m']))
                    self.assertEqual(z.read(clip['file']),samples)
    def test_review_guards_and_model_route(self):
        audio,s=fixture();client=Mock();client.chat.return_value=json.dumps(dict(spec=s,output='bank.zip'))
        request='Build world acoustic runtime bank from band.wav. Save bank.zip.'
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'band.wav').write_bytes(audio)
            draft=prepare_typed(client,'bank',resolve(request),request,root,paths=['band.wav'])
            self.assertEqual(draft['spec'],s)
            (root/'spec.json').write_text(json.dumps(s));plan,_=bank.review(root,'spec.json','bank.zip')
            (root/'band.wav').write_bytes(audio+b'x')
            with self.assertRaises(ValueError):bank.execute(root,plan)
            self.assertFalse((root/'bank.zip').exists())
if __name__=='__main__':unittest.main()
