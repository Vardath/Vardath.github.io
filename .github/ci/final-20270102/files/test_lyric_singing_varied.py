"""Exact phonetic singing timing and source-bound voice-stem integration."""
import array,hashlib,json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from deepthort_local import lyric_singing as v,long_music as m

WORDS={'rain':('R','EY1','N'),'touches':('T','AH1','CH','IH0','Z'),'stone':('S','T','OW1','N'),'cold':('K','OW1','L','D'),'we':('W','IY1'),'see':('S','IY1'),'the':('DH','AH0'),'moon':('M','UW1','N'),
       'river':('R','IH1','V','ER0'),'light':('L','AY1','T')}

class LyricTests(unittest.TestCase):
    def test_syllables_retain_actual_phonemes(self):
        phones=WORDS['river'];parts=v.syllables(phones)
        self.assertEqual(len(parts),2);self.assertEqual(tuple(p for s in parts for p in s),phones)
        self.assertEqual(v.syllables(('S','T','AA1','R','Z')),[('S','T','AA1','R','Z')])

    def test_real_phonetic_singer_timed_and_not_silent(self):
        row=m.grid(6,60)[0]
        score=v.allocate_lyrics({'line':'Rain touches stone','melody':['F4','E4','D4','C4']},WORDS,row,60,m.PITCH_NAMES)
        self.assertEqual(score['normalized_words'],'Rain touches stone')
        self.assertEqual(len(score['notes']),4)
        self.assertEqual([p['pitch'] for p in score['notes']],[65,64,62,60])
        rendered,receipt=v.render_voice(score,row,60,m.RATE,lambda:False)
        self.assertEqual(len(rendered),2*6*m.RATE)
        self.assertGreater(max(abs(x) for x in rendered),1000)
        self.assertGreater(sum(abs(x)>32 for x in rendered),row['frames']//3)
        self.assertEqual(receipt['frames'],row['frames'])
        self.assertFalse(receipt['natural_voice_quality_verified'])
        with self.assertRaisesRegex(ValueError,'No verified English pronunciation'):
            v.allocate_lyrics({'line':'Rain touches xyzzy','melody':['F4','E4','D4','C4']},WORDS,row,60,m.PITCH_NAMES)

    def test_actual_exact_phrase_voice_and_instrument_mix_and_midi(self):
        row=m.grid(6,60)[0]
        plan={'title':'Rain','theme':'Rain on stone','parts':[{'name':'Melody','program':0,'voice':{'timbre':'pluck','gain_db':-12,'pan':0}}],
            'sections':[{'name':'Opening','development':'Gentle','segments':1}]}
        instrumental={'parts':[{'name':'Melody','notes':[[0,row['ticks']//2,60,80],[row['ticks']//2,row['ticks']//2,64,80]]}]}
        raw,spec,fingerprint=m.checked_score(instrumental,plan,60,row)
        score=v.allocate_lyrics({'line':'Rain touches stone','melody':['F4','E4','D4','C4']},WORDS,row,60,m.PITCH_NAMES)
        with TemporaryDirectory() as d:
            state=Path(d)
            proof=m.render_phrase(state,row,raw,spec,fingerprint,cancelled=lambda:False,stage=lambda x:None,vocal=score,bpm=60)
            self.assertTrue(proof['voice_evidence']['synthetic_lyric_voice'])
            self.assertEqual(len(proof['audio']),3)
            self.assertLessEqual(proof['max_stem_mix_error'],2)
            final,dest=m.assemble(state,[row],[proof],2,6,cancelled=lambda:False,stage=lambda x:None)
            self.assertEqual(final['frames'],6*m.RATE)
            from deepthort_local.media_exports import join_song_midi
            path,song=join_song_midi(state,[row],[proof],6,60)
            self.assertEqual(song['parts'],2);self.assertEqual(len(song['vocal_phrase_midi_sha256']),1)
            self.assertEqual(song['notes'],6)
            self.assertEqual(song['duration_seconds'],6)
            self.assertEqual(m.render_phrase(state,row,raw,spec,fingerprint,cancelled=lambda:False,stage=lambda x:None,vocal=score,bpm=60),proof)
            changed=dict(score,line='Rain touches cold')
            with self.assertRaisesRegex(ValueError,'Saved phrase differs'):
                m.render_phrase(state,row,raw,spec,fingerprint,cancelled=lambda:False,stage=lambda x:None,vocal=changed,bpm=60)

    def test_plain_chat_vocal_song_actual_stem_path_and_lyrics_held(self):
        request={'id':1,'project':'test','chat_id':'test','prompt':'Compose a 6 second song with synthetic sung vocals at 60 BPM'}
        plan={'title':'Rain','theme':'Rain on stone','parts':[{'name':'Melody','program':0,'voice':{'timbre':'pluck','gain_db':-12,'pan':0}}],
              'sections':[{'name':'Opening','development':'Gentle','segments':1}]}
        cells={'parts':[{'name':'Melody','A':['F4','E4','D4','C4'],'B':['G4','F4','E4','C4'],'C':['D4','F4','A4','G4'],'velocity':80,'rhythm':'held'}],
               'progression':'AB'}
        class Council:
            def _run(self,client,**kw):
                role=kw['role']
                if 'TEMPO' in role:return json.dumps({'bpm':60})
                if 'STRUCTURE' in role:return json.dumps(plan)
                if 'LYRICS' in role:return json.dumps({'line':'Rain touches stone','melody':['F4','E4','D4','C4']})
                return json.dumps(cells)
        with TemporaryDirectory() as d,patch.object(v,'ensure_dictionary',return_value=Path('fixture')),patch.object(v,'read_lexicon',return_value=WORDS):
            result=m.produce(Path(d),request,None,Council(),review=lambda *a:{'accepted':True},cancelled=lambda:False,stage=lambda x:None)
            self.assertIn('6.000 seconds',result);self.assertIn('synthetic English lyric voice',result)
            path=next(Path(d).glob('long-music/request-*/complete'))
            self.assertTrue((path/'lyrics-and-vocal-score.json').is_file())
            self.assertEqual(json.loads((path/'receipt.json').read_text())['frames'],6*m.RATE)
            self.assertTrue((path/'stem-02.wav').is_file())

if __name__=='__main__':unittest.main()
