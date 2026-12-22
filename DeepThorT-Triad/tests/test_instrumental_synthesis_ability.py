from array import array
import io,json,math,tempfile,unittest,wave
from unittest.mock import Mock
from pathlib import Path
from deepthort_local import instrumental_synthesis as m
from deepthort_local.musical_arrangement import midi
from deepthort_local.audio_to_midi import midi as timed_midi
from deepthort_local.creative_core import midi as legacy_midi
SCORE={'bpm':120,'parts':[{'name':'Lead','program':0,'notes':[[480,480,69,127]]}]}
SPEC={'midi':'score.mid','voices':[{'timbre':'sine','gain_db':0,'pan':-1}],'peak_dbfs':-6}
def decoded(raw):
    with wave.open(io.BytesIO(raw),'rb') as f:
        s=array('h');s.frombytes(f.readframes(f.getnframes()));return s,f.getnframes()
class SynthesisTests(unittest.TestCase):
    def test_timing_pitch_pan_and_peak(self):
        raw=midi(SCORE);out,r=m.render(raw,SPEC);s,frames=decoded(out)
        self.assertEqual(frames,m.RATE)
        self.assertTrue(all(v==0 for v in s[:m.RATE]))
        self.assertLessEqual(max(abs(v) for v in s[1::2]),1)
        self.assertLessEqual(r['peak_pcm'],math.ceil(32767*10**(-6/20)))
        left=s[0::2];begin=round(.65*m.RATE);end=round(.9*m.RATE)
        crossings=sum(left[i]<=0<left[i+1] for i in range(begin,end-1))
        self.assertAlmostEqual(crossings/.25,440,delta=8)
        self.assertEqual(m.render(raw,SPEC)[0],out)
    def test_supported_profiles_and_bounds(self):
        for raw in (timed_midi(120,[[0,480,60]]),legacy_midi({'bpm':120,'notes':[[60,480]]*4})):
            self.assertEqual(len(m.score(raw)['parts']),1)
        with self.assertRaises(ValueError):m.schedule(midi(SCORE),dict(SPEC,voices=SPEC['voices']*2))
        with self.assertRaises(ValueError):m.checked(dict(SPEC,peak_dbfs=float('nan')))
        with self.assertRaises(ValueError):m.score(b'bad')
    def test_review_and_stale(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve();src=root/'score.mid';raw=midi(SCORE);src.write_bytes(raw)
            (root/'spec.json').write_text(json.dumps(SPEC));plan,_=m.review(root,'spec.json','render.wav')
            result=m.execute(root,plan);self.assertTrue(result['source_unchanged']);self.assertEqual(src.read_bytes(),raw)
            with self.assertRaises(ValueError):m.execute(root,plan)
            (root/'render.wav').unlink();src.write_bytes(timed_midi(120,[[0,480,60]]))
            with self.assertRaises(ValueError):m.execute(root,plan)
            self.assertFalse((root/'render.wav').exists())


class CustomInstrumentTests(unittest.TestCase):
    def profile(self,ident,ratios):
        return dict(id=ident,name=ident,species='Synthetic species',excitation='Resonant membrane',
                    material='Fictional ceramic',partials=ratios,attack_fraction=.03,release_fraction=.1,
                    decay=.2,tuning_cents=0,pitch_low=48,pitch_high=84)
    def setup_score(self):
        data={'bpm':120,'parts':[{'name':'Shell chime','program':0,'notes':[[0,960,69,90]]},
                                 {'name':'Wind harp','program':0,'notes':[[480,960,67,90]]}]}
        a=self.profile('shell',[[1,.3],[2.7,.8],[4.2,.2]])
        b=self.profile('harp',[[1,1],[2,.2]])
        spec={'midi':'score.mid','voices':[{'timbre':'custom','gain_db':-3,'pan':0,'profile':x} for x in (a,b)],
              'peak_dbfs':-6,'shared_mix':True}
        return midi(data),spec
    def test_same_grid_stems_sum_to_mix_and_distinct_actual_partials(self):
        raw,spec=self.setup_score()
        mix,mr=m.render(raw,spec)
        shell,sr=m.render(raw,dict(spec,stem='Shell chime'))
        harp,hr=m.render(raw,dict(spec,stem='Wind harp'))
        a,n=decoded(shell);b,n2=decoded(harp);c,n3=decoded(mix)
        self.assertEqual(n,n2);self.assertEqual(n,n3)
        self.assertEqual(sr['shared_gain'],mr['shared_gain']);self.assertEqual(hr['shared_gain'],mr['shared_gain'])
        self.assertEqual(sr['source_sha256'],hr['source_sha256'])
        self.assertEqual(sr['instrument_profiles'],hr['instrument_profiles'])
        self.assertTrue(any(a[:m.RATE]));self.assertFalse(any(b[:m.RATE]))
        self.assertLessEqual(max(abs(x+y-z) for x,y,z in zip(a,b,c)),1)
        def amplitude(signal,frequency):
            mono=signal[::2][round(.2*m.RATE):round(.4*m.RATE)]
            return abs(sum(v*complex(math.cos(2*math.pi*frequency*i/m.RATE),
                                     math.sin(2*math.pi*frequency*i/m.RATE)) for i,v in enumerate(mono)))
        self.assertGreater(amplitude(a,440*2.7),amplitude(a,440)*2)
        self.assertNotEqual(shell,harp)
        self.assertFalse(mr['listening_verified'])
    def test_invalid_identity_range_and_stem_refused(self):
        raw,spec=self.setup_score()
        with self.assertRaises(ValueError):m.render(raw,dict(spec,stem='unknown'))
        with self.assertRaises(ValueError):m.checked(dict(spec,shared_mix=False,stem='Shell chime'))
        spec['voices'][1]['profile']['id']='shell'
        with self.assertRaises(ValueError):m.checked(spec)
        spec['voices'][1]['profile']['id']='harp';spec['voices'][1]['profile']['pitch_high']=60
        with self.assertRaises(ValueError):m.render(raw,spec)
    def test_chat_receives_exact_part_names_and_checks_midi_source(self):
        from deepthort_local.chat_action_router import actions,prepare_typed,typed_generation_schema,resolve
        raw,spec=self.setup_score()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();(root/'score.mid').write_bytes(raw);(root/'other.mid').write_bytes(raw)
            client=Mock();client.chat_as.return_value=json.dumps({'spec':spec,'output':'music.wav'})
            row=resolve('Synthesize custom instruments from score.mid.')
            self.assertEqual(row['id'],'tool.instrumental_synthesis')
            result=prepare_typed(client,'music',row,'Synthesize custom instruments from score.mid.',root,
                                 paths=('score.mid','other.mid'))
            self.assertEqual(result['spec'],spec)
            prompt=client.chat_as.call_args.args[2]
            self.assertIn('Shell chime',prompt);self.assertIn('Wind harp',prompt)
            schema=json.loads(typed_generation_schema([{'role':'user','content':prompt}]))
            self.assertTrue(prompt.startswith('COBBLE_TYPED_CUSTOM_INSTRUMENT_SYNTHESIS'))
            voice_schema=schema['anyOf'][0]['properties']['spec']['anyOf'][0]['properties']['voices']['items']
            self.assertEqual(voice_schema['properties']['timbre']['enum'],['custom'])
            client.chat_as.return_value=json.dumps({'spec':dict(spec,voices=[dict(timbre='organ',gain_db=0,pan=0)]*2),'output':'music.wav'})
            with self.assertRaisesRegex(ValueError,'substituted presets'):
                prepare_typed(client,'music',row,'Synthesize custom instruments from score.mid.',root,paths=('score.mid','other.mid'))

            client.chat_as.return_value=json.dumps({'spec':dict(spec,midi='other.mid'),'output':'music.wav'})
            with self.assertRaisesRegex(ValueError,'different MIDI'):
                prepare_typed(client,'music',row,'Synthesize custom instruments from score.mid.',root,paths=('score.mid','other.mid'))
            client.chat_as.reset_mock()
            self.assertIn('missing',prepare_typed(client,'music',row,'Synthesize custom instruments',root,
                                                      paths=('score.mid','other.mid')))
            client.chat_as.assert_not_called()

    def test_full_mix_fallback_uses_distinct_native_design_requests(self):
        from deepthort_local.chat_action_router import prepare_typed,resolve
        raw,spec=self.setup_score()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();(root/'score.mid').write_bytes(raw)
            request='Synthesize custom instruments from score.mid. Distinct sounds. Render complete mix to band.wav with synchronized stems.'
            row=resolve(request);client=Mock()
            client.chat_as.side_effect=[json.dumps({'missing':request}),
                *(json.dumps({'voice':v}) for v in spec['voices'])]
            result=prepare_typed(client,'music',row,request,root,paths=('score.mid',))
            self.assertEqual(result,{'spec':spec,'output':'band.wav'})
            self.assertEqual(client.chat_as.call_count,3)
            self.assertIn('Shell chime',client.chat_as.call_args_list[1].args[2])
            self.assertIn('Wind harp',client.chat_as.call_args_list[2].args[2])
            self.assertIn('ALREADY DESIGNED PARTS',client.chat_as.call_args_list[2].args[2])
            client.chat_as.side_effect=[json.dumps({'missing':request}),
                 json.dumps({'voice':spec['voices'][0]}),json.dumps({'voice':spec['voices'][0]})]
            with self.assertRaisesRegex(ValueError,'failed the actual distinct'):
                prepare_typed(client,'music',row,request,root,paths=('score.mid',))

    def test_explicit_spectral_requirements_bind_exact_parts_or_ordinals(self):
        parts=[{'name':'Shell chime'},{'name':'Wind harp'}]
        text='The Shell chime with at least two inharmonic partials, the second airy reed harp with harmonic partials.'
        rules=m.spectral_contract(text,parts)
        self.assertEqual(rules,{'Shell chime':{'kind':'inharmonic','mode':'at_least','count':2},
                                'Wind harp':{'kind':'harmonic','mode':'all','count':0}})
        self.assertEqual(m.spectral_contract('A watery shell chime and gentle wind harp.',parts),{})
        self.assertEqual(m.spectral_contract('An unrelated instrument with inharmonic partials.',parts),{})
        with self.assertRaises(ValueError):m.spectral_contract('Shell chime with exactly thirteen inharmonic partials, Shell chime with exactly 13 inharmonic partials.',parts)

    def test_model_selects_feasible_spectral_search_and_persists_constraints(self):
        from deepthort_local.chat_action_router import prepare_typed,resolve,typed_generation_schema
        raw,spec=self.setup_score()
        # Deliberately choose harmonic ratios for the first part, like actual
        # observed native model output that otherwise had a valid custom voice.
        spec['voices'][0]['profile']['partials']=[[1,1],[2,.3],[3,.1]]
        request=('Synthesize custom instruments from score.mid. Shell chime with at least two inharmonic partials, '
                 'the second wind harp with harmonic partials. Distinct sounds. Render complete mix with synchronized stems.')
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();(root/'score.mid').write_bytes(raw);row=resolve(request);client=Mock()
            original=dict(spec['voices'][0]['profile'])
            client.chat_as.side_effect=[json.dumps({'spec':spec,'output':'mix.wav'}),json.dumps({'candidate':'S2','reason':'Shell chime: choose moderately spaced nonharmonic modes.'})]
            result=prepare_typed(client,'music',row,request,root,paths=('score.mid',))
            s=result['spec'];profile=s['voices'][0]['profile'];rule=s['spectral_constraints']['Shell chime']
            self.assertTrue(m.spectral_satisfied(profile,rule,69))
            self.assertEqual({k:v for k,v in profile.items() if k!='partials'}, {k:v for k,v in original.items() if k!='partials'})
            self.assertEqual([a for _,a in profile['partials']],[a for _,a in original['partials']])
            self.assertEqual(client.chat_as.call_count,2)
            self.assertTrue(all(call.args[0]=='implementation' for call in client.chat_as.call_args_list))
            prompt=client.chat_as.call_args_list[1].args[2]
            schema=json.loads(typed_generation_schema([{'role':'user','content':prompt}]))
            self.assertEqual(schema['properties']['candidate']['enum'],['S1','S2','S3'])
            rendered,receipt=m.render(raw,s)
            self.assertEqual(receipt['spectral_constraints_verified'],s['spectral_constraints'])
            s['voices'][0]['profile']['partials']=original['partials']
            with self.assertRaisesRegex(ValueError,'Explicit spectral constraint'):m.render(raw,s)
            client.chat_as.side_effect=[json.dumps({'spec':spec,'output':'mix.wav'}),json.dumps({'candidate':'S99','reason':'invented'})]
            with self.assertRaisesRegex(ValueError,'unoffered spectral candidate'):prepare_typed(client,'music',row,request,root,paths=('score.mid',))
