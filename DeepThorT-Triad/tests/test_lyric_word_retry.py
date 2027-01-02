import json,re,unittest
from deepthort_local import chat_action_router as r,lyric_singing as l,long_music as m

class SeparateWordRetry(unittest.TestCase):
    def test_bounds_and_structure(self):
        p='COBBLE_LONG_MUSIC_LYRIC_WORDS\nReturn compact JSON {words,melody}. The line must contain 2 to 4 words and at most 12 syllables.\nOWNER BRIEF: A quiet song'
        props=json.loads(r.typed_generation_schema([{'role':'user','content':p}]))['properties']
        self.assertEqual((props['words']['minItems'],props['words']['maxItems']),(2,4))
        self.assertTrue(re.fullmatch(props['words']['items']['pattern'],"rain's"))
        self.assertFalse(re.fullmatch(props['words']['items']['pattern'],'rain falls'))
    def test_conversion_preserves_exact_model_words_and_requires_pronunciation(self):
        melody=['C4','D4','E4','G4']
        lex={'rain':('R','EY1','N'),'falls':('F','AO1','L','Z'),'softly':('S','AO1','F','T','L','IY0')}
        row=m.grid(42,60)[-1]
        result=l.words_to_lyric({'words':['Rain','falls','softly'],'melody':melody})
        self.assertEqual(result['line'],'Rain falls softly')
        self.assertEqual(l.allocate_lyrics(result,lex,row,60,m.PITCH_NAMES)['normalized_words'],'Rain falls softly')
        with self.assertRaisesRegex(ValueError,'No verified English pronunciation'):
            l.allocate_lyrics(l.words_to_lyric({'words':['rainfalls','softly'],'melody':melody}),lex,row,60,m.PITCH_NAMES)
        with self.assertRaises(ValueError):
            l.words_to_lyric({'words':['rain falls','softly'],'melody':melody})

    def test_song_pipeline_retries_joined_word_without_changing_review_contract(self):
        from unittest.mock import patch
        from tempfile import TemporaryDirectory
        from pathlib import Path
        req={'id':7,'project':'fixture','chat_id':'music','prompt':'Compose a 4 second song with synthetic vocals at 120 BPM'}
        rows=m.grid(4,120)
        plan={'title':'Fixture','theme':'Quiet rain','parts':[{'name':'Melody','program':0,'voice':{'timbre':'pluck','gain_db':-12,'pan':0}}],
              'sections':[{'name':'Opening','development':'Quiet rain falls','segments':len(rows)}]}
        cells={'progression':'AB','parts':[{'name':'Melody','A':['C4','D4','E4','G4'],'B':['G4','F4','E4','C4'],'C':['D4','F4','A4','G4'],'velocity':80,'rhythm':'eighths'}]}
        lex={'rain':('R','EY1','N'),'falls':('F','AO1','L','Z'),'softly':('S','AO1','F','T','L','IY0'),'now':('N','AW1')}
        melody=['C4','D4','E4','G4'];calls=[];reviewed=[]
        class Council:
            def _run(self,client,**kw):
                p=kw['prompt']
                if 'TEMPO' in kw['role']:return json.dumps({'bpm':120})
                if 'STRUCTURE' in kw['role']:return json.dumps(plan)
                if 'LYRICS' in kw['role']:
                    calls.append(p)
                    if p.startswith('COBBLE_LONG_MUSIC_LYRIC_WORDS\n'):
                        return json.dumps({'words':['Rain','falls','softly'],'melody':melody})
                    return json.dumps({'line':'rainfalls softly now','melody':melody})
                return json.dumps(cells)
        def review(proposal,focus):
            if 'lyrics' in focus:
                reviewed.append(proposal)
            return {'accepted':True}
        with TemporaryDirectory() as d,patch.object(l,'ensure_dictionary',return_value=Path(d)/'verified.zip'),patch.object(l,'read_lexicon',return_value=lex):
            result=m.produce(d,req,None,Council(),review=review,cancelled=lambda:False,stage=lambda s:None)
            self.assertIn('4.000 seconds',result)
            self.assertEqual(len(calls),2)
            self.assertTrue(calls[1].startswith('COBBLE_LONG_MUSIC_LYRIC_WORDS\n'))
            self.assertEqual(reviewed[0]['line'],'Rain falls softly')
            self.assertTrue(reviewed[0]['verified_pronunciation'])
            self.assertEqual(len(reviewed),1)
