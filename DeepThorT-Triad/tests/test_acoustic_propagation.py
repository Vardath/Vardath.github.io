from array import array
import io
import json
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
import wave
from deepthort_local import acoustic_propagation as a
from deepthort_local.noise_reduction import encode

RATE=8000
def gas(distance,pressure=101325,low=0,high=0):
    return dict(kind='gas',distance_m=distance,pressure_pa=pressure,temperature_k=293.15,molar_mass_kg=.02897,
                gamma=1.4,absorption_low_db_m=low,absorption_high_db_m=high)
def water(distance,low=0,high=0):
    return dict(kind='liquid',distance_m=distance,pressure_pa=201325,density_kg_m3=1000,bulk_modulus_pa=2.2e9,
                absorption_low_db_m=low,absorption_high_db_m=high)
def spec(path):
    return dict(audio='source.wav',segments=path,reference_distance_m=1,crossover_hz=500,
                occlusion_db=0,listener_low_db=0,listener_high_db=0,reflections=[])
def decode(raw):
    with wave.open(io.BytesIO(raw),'rb') as f:
        out=array('h');out.frombytes(f.readframes(f.getnframes()))
        return out
def tone(hz):
    return encode(array('h',(round(12000*math.sin(2*math.pi*hz*i/RATE)) for i in range(RATE))),RATE,1)
def peak(x):
    return max(abs(v) for v in x)

class AcousticTests(unittest.TestCase):
    def test_direct_arrival_and_distance_spreading_in_two_media(self):
        raw=encode(array('h',[16000,0,0,0]),RATE,1)
        near,n=a.render(raw,spec([gas(10)]));far,f=a.render(raw,spec([gas(20)]))
        wet,w=a.render(raw,spec([water(20)]))
        self.assertAlmostEqual(f['segment_speeds_m_s'][0],343,delta=2)
        self.assertAlmostEqual(w['segment_speeds_m_s'][0],1483,delta=2)
        self.assertLess(w['delay_frames'],f['delay_frames'])
        for pcm,r in ((near,n),(far,f),(wet,w)):
            x=decode(pcm);self.assertEqual(next(i for i,v in enumerate(x) if v),r['delay_frames'])
            self.assertEqual(len(x),4+r['delay_frames'])
        self.assertAlmostEqual(peak(decode(near))/peak(decode(far)),2,delta=.02)
        self.assertEqual(peak(decode(far)),peak(decode(wet)))
        self.assertFalse(w['calibrated_spl'])
        self.assertFalse(w['game_runtime_verified'])

    def test_pressure_interface_and_frequency_dependent_loss(self):
        self.assertEqual(a.predict(spec([gas(10,10000)]),RATE)['segment_speeds_m_s'],
                         a.predict(spec([gas(10,200000)]),RATE)['segment_speeds_m_s'])
        lo=a.predict(spec([gas(5,10000),water(5)]),RATE)
        hi=a.predict(spec([gas(5,200000),water(5)]),RATE)
        self.assertLess(lo['boundary_normalized_gain'],hi['boundary_normalized_gain'])
        self.assertLess(hi['boundary_normalized_gain'],1)
        low,_=a.render(tone(100),spec([water(30,0,.6)]))
        high,_=a.render(tone(3000),spec([water(30,0,.6)]))
        self.assertGreater(peak(decode(low)),peak(decode(high))*2)
        vacuum=spec([dict(kind='vacuum',distance_m=20,absorption_low_db_m=0,absorption_high_db_m=0)])
        v,r=a.render(tone(100),vacuum)
        self.assertTrue(r['blocked_by_vacuum'])
        self.assertFalse(any(decode(v)))

    def test_echo_and_listening_response(self):
        raw=encode(array('h',[16000,0,0,0]),RATE,1)
        s=spec([gas(1)]);s['reflections']=[[.2,-12]]
        out,r=a.render(raw,s);decoded=decode(out)
        delay=r['delay_frames'];tap=round(.2*RATE)
        self.assertGreater(abs(decoded[delay]),abs(decoded[delay+tap]))
        self.assertAlmostEqual(abs(decoded[delay+tap])/abs(decoded[delay]),10**(-12/20),delta=.001)
        s['occlusion_db']=20
        quiet,_=a.render(raw,s)
        self.assertLess(peak(decode(quiet)),peak(decoded)/5)

    def test_guarded_output_and_stale_source(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve();audio=root/'source.wav';audio.write_bytes(tone(100));original=audio.read_bytes()
            path=root/'spec.json';path.write_text(json.dumps(spec([gas(10)])))
            plan,_=a.review(root,'spec.json','render.wav')
            result=a.execute(root,plan)
            self.assertEqual(result['status'],'acoustic_preview_pcm_verified')
            self.assertTrue(result['source_unchanged']);self.assertEqual(audio.read_bytes(),original)
            (root/'render.wav').unlink();audio.write_bytes(tone(200))
            with self.assertRaises(ValueError):a.execute(root,plan)
            self.assertFalse((root/'render.wav').exists())

    def test_model_path_binding_and_bounded_parameters(self):
        from deepthort_local.chat_action_router import resolve,prepare_typed,typed_generation_schema
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve()
            (root/'source.wav').write_bytes(tone(100));(root/'other.wav').write_bytes(tone(100))
            s=spec([water(15)]);client=Mock();client.chat.return_value=json.dumps({'spec':s,'output':'water.wav'})
            row=resolve('Render underwater acoustics using source.wav.')
            self.assertEqual(row['id'],'tool.acoustic_propagation')
            out=prepare_typed(client,'test',row,'Render underwater acoustics using source.wav. Use exactly one liquid segment.',root,paths=('source.wav','other.wav'))
            self.assertEqual(out['spec'],s)
            prompt=client.chat.call_args.args[1]
            self.assertIn('OBSERVED AUDIO FORMAT',prompt);self.assertIn('bulk_modulus_pa',prompt)
            schema=json.loads(typed_generation_schema([{'role':'user','content':prompt}]))
            segments=schema['anyOf'][0]['properties']['spec']['properties']['segments']
            self.assertEqual((segments['minItems'],segments['maxItems']),(1,1))
            client.chat.return_value=json.dumps({'spec':dict(s,segments=[water(10),water(5)]),'output':'water.wav'})
            with self.assertRaisesRegex(ValueError,'explicit acoustic path segment count'):
                prepare_typed(client,'test',row,'Render underwater acoustics using source.wav. Use exactly one liquid segment.',root,paths=('source.wav','other.wav'))

            client.chat.return_value=json.dumps({'spec':dict(s,audio='other.wav'),'output':'water.wav'})
            with self.assertRaisesRegex(ValueError,'different acoustic source'):
                prepare_typed(client,'test',row,'Render underwater acoustics using source.wav.',root,paths=('source.wav','other.wav'))
            with self.assertRaises(ValueError):a.predict(spec([gas(2000)]),RATE)
            with self.assertRaises(ValueError):a.checked(spec([gas(10,pressure=0)]))
