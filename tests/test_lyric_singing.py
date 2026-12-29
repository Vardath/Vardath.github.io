"""Exact phonetic singing timing and source-bound voice-stem integration."""
import array,hashlib,json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from deepthort_local import lyric_singing as v,long_music as m

WORDS={'we':('W','IY1'),'see':('S','IY1'),'the':('DH','AH0'),'moon':('M','UW1','N'),
       'river':('R','IH1','V','ER0'),'light':('L','AY1','T')}

class LyricTests(unittest.TestCase):
    def test_syllables_retain_actual_phonemes(self):
        phones=WORDS['river'];parts=v.syllables(phones)
        self.assertEqual(len(parts),2);self.assertEqual(tuple(p for s in parts for p in s),phones)
        self.assertEqual(v.syllables(('S','T','AA1','R','Z')),[('S','T','AA1','R','Z')])

    def test_real_phonetic_singer_timed_and_not_silent(self):
        row=m.grid(4,120)[0]
        score=v.allocate_lyrics({'line':'We see the moon','melody':['C4','D4','E4','G4']},WORDS,row,120,m.PITCH_NAMES)
        self.assertEqual(score['normalized_words'],'We see the moon')
        self.assertEqual(len(score['notes']),4)
        self.assertEqual([p['pitch'] for p in score['notes']],[60,62,64,67])
        rendered,receipt=v.render_voice(score,row,120,m.RATE,lambda:False)
        self.assertEqual(len(rendered),2*4*m.RATE)
        self.assertGreater(max(abs(x) for x in rendered),1000)
        self.assertGreater(sum(abs(x)>32 for x in rendered),row['frames']//3)
        self.assertEqual(receipt['frames'],row['frames'])
        self.assertFalse(receipt['natural_voice_quality_verified'])
        with self.assertRaisesRegex(ValueError,'No verified English pronunciation'):
            v.allocate_lyrics({'line':'We see xyzzy','melody':['C4','D4','E4','G4']},WORDS,row,120,m.PITCH_NAMES)

    def test_actual_exact_phrase_voice_and_instrument_mix_and_midi(self):
        row=m.grid(4,120)[0]
        plan={'title':'Moon','theme':'Moonlight','parts':[{'name':'Melody','program':0,'voice':{'timbre':'pluck','gain_db':-12,'pan':0}}],
            'sections':[{'name':'Opening','development':'Gentle','segments':1}]}
        instrumental={'parts':[{'name':'Melody','notes':[[0,row['ticks']//2,60,80],[row['ticks']//2,row['ticks']//2,64,80]]}]}
        raw,spec,fingerprint=m.checked_score(instrumental,plan,120,row)
        score=v.allocate_lyrics({'line':'We see the moon','melody':['C4','D4','E4','G4']},WORDS,row,120,m.PITCH_NAMES)
        with TemporaryDirectory() as d:
            state=Path(d)
            proof=m.render_phrase(state,row,raw,spec,fingerprint,cancelled=lambda:False,stage=lambda x:None,vocal=score,bpm=120)
            self.assertTrue(proof['voice_evidence']['synthetic_lyric_voice'])
            self.assertEqual(len(proof['audio']),3)
            self.assertLessEqual(proof['max_stem_mix_error'],2)
            final,dest=m.assemble(state,[row],[proof],2,4,cancelled=lambda:False,stage=lambda x:None)
            self.assertEqual(final['frames'],4*m.RATE)
            from deepthort_local.media_exports import join_song_midi
            path,song=join_song_midi(state,[row],[proof],4,120)
            self.assertEqual(song['parts'],2);self.assertEqual(len(song['vocal_phrase_midi_sha256']),1)
            self.assertEqual(song['notes'],6)
            self.assertEqual(song['duration_seconds'],4)
            self.assertEqual(m.render_phrase(state,row,raw,spec,fingerprint,cancelled=lambda:False,stage=lambda x:None,vocal=score,bpm=120),proof)
            changed=dict(score,line='We see the light')
            with self.assertRaisesRegex(ValueError,'Saved phrase differs'):
                m.render_phrase(state,row,raw,spec,fingerprint,cancelled=lambda:False,stage=lambda x:None,vocal=changed,bpm=120)

    def test_plain_chat_vocal_song_actual_stem_path_and_lyrics_held(self):
        request={'id':1,'project':'test','chat_id':'test','prompt':'Compose a 4 second song with synthetic sung vocals at 120 BPM'}
        plan={'title':'Moon','theme':'Moonlight','parts':[{'name':'Melody','program':0,'voice':{'timbre':'pluck','gain_db':-12,'pan':0}}],
              'sections':[{'name':'Opening','development':'Gentle','segments':1}]}
        cells={'parts':[{'name':'Melody','A':['C4','D4','E4','G4'],'B':['G4','F4','E4','C4'],'C':['D4','F4','A4','G4'],'velocity':80,'rhythm':'held'}],
               'progression':'AB'}
        class Council:
            def _run(self,client,**kw):
                role=kw['role']
                if 'TEMPO' in role:return json.dumps({'bpm':120})
                if 'STRUCTURE' in role:return json.dumps(plan)
                if 'LYRICS' in role:return json.dumps({'line':'We see the moon','melody':['C4','D4','E4','G4']})
                return json.dumps(cells)
        with TemporaryDirectory() as d,patch.object(v,'ensure_dictionary',return_value=Path('fixture')),patch.object(v,'read_lexicon',return_value=WORDS):
            result=m.produce(Path(d),request,None,Council(),review=lambda *a:{'accepted':True},cancelled=lambda:False,stage=lambda x:None)
            self.assertIn('4.000 seconds',result);self.assertIn('synthetic English lyric voice',result)
            path=next(Path(d).glob('long-music/request-*/complete'))
            self.assertTrue((path/'lyrics-and-vocal-score.json').is_file())
            self.assertEqual(json.loads((path/'receipt.json').read_text())['frames'],4*m.RATE)
            self.assertTrue((path/'stem-02.wav').is_file())

if __name__=='__main__':unittest.main()
