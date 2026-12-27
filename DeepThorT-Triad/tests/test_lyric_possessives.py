import unittest
from deepthort_local import lyric_singing as v,long_music as m

class RegularPossessivePronunciationTests(unittest.TestCase):
    lex={'raindrop':('R','EY1','N','D','R','AA2','P'),'soil':('S','OY1','L'),'kiss':('K','IH1','S'),'moon':('M','UW1','N')}
    def test_verified_base_regular_suffixes(self):
        for word,end in (("raindrop's",('S',)),("soil's",('Z',)),("kiss's",('IH0','Z'))):
            with self.subTest(word=word):
                phones,source=v.verified_word_pronunciation(word,self.lex)
                self.assertEqual(source,'dictionary-base-regular-possessive')
                self.assertEqual(phones,self.lex[word[:-2]]+end)
    def test_exact_entry_preferred_and_unknown_rejected(self):
        lex={**self.lex,"soil's":('S','OY1','L','Z')}
        self.assertEqual(v.verified_word_pronunciation("Soil's",lex),(lex["soil's"],'dictionary'))
        with self.assertRaisesRegex(ValueError,'No verified English pronunciation'):
            v.verified_word_pronunciation("quazlick's",lex)
    def test_actual_timed_synthesis(self):
        row=m.grid(20,60)[0]
        score=v.allocate_lyrics({'line':"Raindrop's soil's kiss's moon raindrop's soil's kiss's", 'melody':['C4','D4','E4','G4']},self.lex,row,60,m.PITCH_NAMES)
        self.assertEqual(score['pronunciation_sources'][0]['source'],'dictionary-base-regular-possessive')
        audio,receipt=v.render_voice(score,row,60,m.RATE,lambda:False)
        self.assertEqual(len(audio),row['frames']*2)
        self.assertGreater(max(abs(a) for a in audio),1000)
