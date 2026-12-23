"""Bounds, exact sample-grid and durable song assembly tests; fixtures not AI proof."""
import json,hashlib
from tempfile import TemporaryDirectory
from pathlib import Path
import unittest,wave
from deepthort_local import long_music as m

class LongMusicTests(unittest.TestCase):
    def test_ordinary_requested_lengths_and_exact_grid(self):
        for seconds in (180,480,1200):
            prompt=f'Write me a {seconds//60} minute song'
            self.assertEqual(m.requested_song_seconds(prompt),seconds)
            for bpm in m.available_tempos(seconds):
                rows=m.grid(seconds,bpm)
                self.assertEqual(sum(r['frames'] for r in rows),seconds*m.RATE)
                self.assertEqual(rows[-1]['start_frame']+rows[-1]['frames'],seconds*m.RATE)
                self.assertTrue(all(r['frames']<=20*m.RATE for r in rows))
                self.assertTrue(all(a['start_frame']+a['frames']==b['start_frame'] for a,b in zip(rows,rows[1:])))
        self.assertIsNone(m.requested_song_seconds('How do I write a 3 minute song?'))
        self.assertEqual(m.requested_song_seconds('Could you please write me an 8-minute song?'),480)
        self.assertEqual(m.requested_song_seconds('I want you to write me a twenty-minute song.'),1200)
        self.assertEqual(m.requested_song_seconds('Cobble, please write me an 8-minute song.'),480)
        self.assertIsNone(m.requested_song_seconds('Receptionist, how can I write a three-minute song?'))
        self.assertIsNone(m.requested_song_seconds('Create a 3 minute music video'))
        self.assertIsNone(m.requested_song_seconds('Write a game with a 3 minute song'))
        self.assertEqual(m.requested_song_seconds('Compose a 3 minute song for my game'),180)
        self.assertEqual(m.available_tempos(180,'Compose a 3 minute song at 120 BPM'),[120])
        with self.assertRaises(ValueError):m.available_tempos(180,'Compose a 3 minute song at 93 BPM')

    def plan(self,rows):
        voices=[{'timbre':'pluck','gain_db':-12,'pan':-.3},{'timbre':'sine','gain_db':-12,'pan':.3}]
        return {'title':'Fixture theme','theme':'Rising motif answers descending bass',
            'parts':[{'name':'Melody','program':0,'voice':voices[0]},{'name':'Bass','program':32,'voice':voices[1]}],
            'sections':[{'name':'Opening','development':'Theme and resolution','segments':len(rows)}]}

    def score(self,row):
        q=row['ticks']//2
        return {'parts':[{'name':'Melody','notes':[[0,q,60,80],[q,row['ticks']-q,64,80]]},
                         {'name':'Bass','notes':[[0,row['ticks'],48,75]]}]}

    def test_model_section_weights_preserve_exact_long_timeline_and_instruments(self):
        for seconds in (480,1200):
            rows=m.grid(seconds,120);base=self.plan(rows)
            instrumentation={k:v for k,v in base.items() if k!='sections'}
            proposal={'sections':[{'name':name,'development':'Develop '+name,'weight':w}
                 for name,w in [('Opening',2),('Journey',5),('Contrasting theme',4),('Resolution',1)]]}
            plan=m.allocate_sections(instrumentation,proposal,rows,expected_parts=2)
            self.assertEqual(sum(v['segments'] for v in plan['sections']),len(rows))
            self.assertTrue(all(v['segments']>=1 for v in plan['sections']))
            self.assertGreater(plan['sections'][1]['segments'],plan['sections'][0]['segments'])
            self.assertEqual(plan['parts'],instrumentation['parts'])
            with self.assertRaisesRegex(ValueError,'exactly 1 requested instruments'):
                m.allocate_sections(instrumentation,proposal,rows,expected_parts=1)
        self.assertEqual(m.requested_part_count('Compose an 8 minute song with two instruments'),2)

    def test_common_gain_offset_preserves_instrument_balance_and_audio_identity(self):
        row=m.grid(4,120)[0];plan=self.plan([row]);score=self.score(row)
        plan['parts'][0]['voice']['gain_db']=-36
        plan['parts'][1]['voice']['gain_db']=-30
        raw,spec,fingerprint=m.checked_score(score,plan,120,row)
        self.assertEqual([v['gain_db'] for v in spec['voices']],[-6,0])
        with TemporaryDirectory() as d:
            r=m.render_phrase(Path(d),row,raw,spec,fingerprint,cancelled=lambda:False,stage=lambda s:None)
            self.assertGreater(r['audio']['mix.wav']['peak_pcm'],1000)
            changed=dict(spec,peak_dbfs=-10)
            with self.assertRaisesRegex(ValueError,'Saved phrase differs'):
                m.render_phrase(Path(d),row,raw,changed,fingerprint,cancelled=lambda:False,stage=lambda s:None)

    def test_wrong_length_and_silence_rejected(self):
        row=m.grid(4,120)[0];plan=m.check_plan(self.plan([row]),[row])
        raw,spec,digest=m.checked_score(self.score(row),plan,120,row)
        import deepthort_local.instrumental_synthesis as syn
        self.assertEqual(syn.schedule(raw,spec)[1],4*m.RATE)
        shorter={'parts':[{'name':'Melody','notes':[[0,480,60,80]]},{'name':'Bass','notes':[[0,480,48,80]]}]}
        with self.assertRaisesRegex(ValueError,'finish exactly'):m.checked_score(shorter,plan,120,row)
        hole={'parts':[{'name':'Melody','notes':[[row['ticks']-480,480,60,80]]},
                       {'name':'Bass','notes':[[row['ticks']-480,480,48,80]]}]}
        with self.assertRaisesRegex(ValueError,'silence'):m.checked_score(hole,plan,120,row)

    def test_actual_short_render_checkpoints_and_resume_no_model_replay(self):
        req={'id':1,'project':'fixture','chat_id':'music','prompt':'Compose a 4 second instrumental song'}
        row=m.grid(4,120)[0];plan=self.plan([row])
        score={'progression':'AB','parts':[{'name':'Melody','A':['C4','D4','E4','G4'],'B':['G4','F4','E4','C4'],'C':['D4','F4','A4','G4'],'velocity':80,'rhythm':'eighths'},
                {'name':'Bass','A':['C3','C3','E3','G3'],'B':['G3','F3','E3','C3'],'C':['D3','D3','F3','C3'],'velocity':75,'rhythm':'held'}]}
        m.score_from_cells(score,plan,120,row)
        with self.assertRaises(ValueError):m.score_from_cells(dict(score, progression='A'),plan,120,row)
        with self.assertRaises(ValueError):m.score_from_cells(dict(score, progression='AA'),plan,120,row)
        calls=[];reviews=[]
        class Council:
            def _run(self,client,**kw):
                calls.append(kw['role'])
                return json.dumps({'bpm':120} if 'TEMPO' in kw['role'] else plan if 'STRUCTURE' in kw['role'] else score)
        def review(p,k):reviews.append(k);return {'accepted':True}
        with TemporaryDirectory() as d:
            state=Path(d)
            result=m.produce(state,req,None,Council(),review=review,cancelled=lambda:False,stage=lambda s:None)
            self.assertIn('4.000 seconds (4 requested)',result)
            folders=list(state.glob('long-music/request-*/complete'));self.assertEqual(len(folders),1);folder=folders[0]
            proof=m.read_json(folder/'receipt.json');self.assertEqual(proof['frames'],4*m.RATE)
            for name in ('mix.wav','stem-01.wav','stem-02.wav'):
                with wave.open(str(folder/name),'rb') as f:self.assertEqual(f.getnframes(),4*m.RATE)
            self.assertEqual(len(calls),3);self.assertEqual(len(reviews),3)
            class Forbidden:
                def _run(self,*args,**kwargs):raise RuntimeError('Accepted music regenerated')
            def no_review(*a):raise RuntimeError('Accepted review regenerated')
            self.assertEqual(m.produce(state,req,None,Forbidden(),review=no_review,cancelled=lambda:False,stage=lambda s:None),result)
            (folder/'mix.wav').write_bytes(b'incomplete')
            with self.assertRaises(Exception):m.produce(state,req,None,Forbidden(),review=no_review,cancelled=lambda:False,stage=lambda s:None)

    def test_model_selected_distinct_variation_covers_full_requested_grid(self):
        req={'id':1,'project':'fixture','chat_id':'music','prompt':'Compose a 21 second instrumental song at 120 BPM'}
        rows=m.grid(21,120);plan=self.plan(rows)
        cells={'progression':'AABCAABCAA','parts':[{'name':'Melody','A':['C4','D4','E4','G4'],'B':['G4','F4','E4','C4'],'C':['D4','F4','A4','G4'],'velocity':80,'rhythm':'eighths'},
                {'name':'Bass','A':['C3','C3','E3','G3'],'B':['G3','F3','E3','C3'],'C':['D3','D3','F3','C3'],'velocity':75,'rhythm':'held'}]}
        first=m.score_from_cells(cells,plan,120,rows[0])[2]
        variants=m.variation_candidates(cells,cells,plan,120,rows[1],{first})
        digests=[m.score_from_cells(v['score'],plan,120,rows[1])[2] for v in variants]
        self.assertEqual(len(set(digests)),len(digests))
        self.assertNotIn(first,digests)
        calls=[];reviews=[]
        class Council:
            def _run(self,client,**kw):
                calls.append(kw['role'])
                if 'TEMPO' in kw['role']:return json.dumps({'bpm':120})
                if 'STRUCTURE' in kw['role']:return json.dumps(plan)
                if 'SELECTION' in kw['role']:return json.dumps({'choice':variants[0]['id']})
                return json.dumps(cells)
        def review(proposal,focus):reviews.append((proposal,focus));return {'accepted':True}
        with TemporaryDirectory() as d:
            state=Path(d)
            result=m.produce(state,req,None,Council(),review=review,cancelled=lambda:False,stage=lambda s:None)
            self.assertIn('21.000 seconds (21 requested)',result)
            folder=next(state.glob('long-music/request-*/complete'))
            self.assertEqual(m.read_json(folder/'receipt.json')['frames'],21*m.RATE)
            self.assertEqual(reviews[-1][0]['actual_score'],variants[0]['score'])
            self.assertEqual(reviews[-1][1],'Music phrase 2 composition')
            self.assertTrue((folder.parent/'Music phrase 2 selection.json').exists())
            class Forbidden:
                def _run(self,*args,**kwargs):raise RuntimeError('Accepted music regenerated')
            def no_review(*args):raise RuntimeError('Accepted variation reviewed again')
            self.assertEqual(m.produce(state,req,None,Forbidden(),review=no_review,cancelled=lambda:False,stage=lambda s:None),result)

    def test_duration_song_suppresses_generic_chat_routing(self):
        from deepthort_local.chat_action_router import resolve,typed_generation_schema
        from deepthort_local.interactive_chat import ordinary_advice
        self.assertIsNone(resolve('Write me a 20 minute song'))
        self.assertFalse(ordinary_advice('Write me a 20 minute song'))
        schema=json.loads(typed_generation_schema([{'role':'user','content':'COBBLE_LONG_MUSIC_TEMPO\nTEMPOS: [60,120]\nOWNER BRIEF: song'}]))
        self.assertEqual(schema['properties']['bpm']['enum'],[60,120])
