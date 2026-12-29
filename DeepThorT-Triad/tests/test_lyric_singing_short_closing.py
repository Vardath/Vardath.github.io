import unittest
from deepthort_local import lyric_singing as v, long_music as m

class ClosingPhraseTests(unittest.TestCase):
    def test_exact_two_second_closing_uses_same_limits_in_prompt_and_validator(self):
        row=m.grid(42,60)[-1]
        self.assertEqual(row['frames'],44100)
        self.assertEqual(v.lyric_phrase_limits(row,60),(1,4,11))
        lexicon={'we':('W','IY1'),'see':('S','IY1'),'the':('DH','AH0'),'moon':('M','UW1','N')}
        melody=['C4','D4','E4','G4']
        with self.assertRaisesRegex(ValueError,'8 words.*1–4 words'):
            v.allocate_lyrics({'line':'We see the moon we see the moon','melody':melody},lexicon,row,60,m.PITCH_NAMES)
        score=v.allocate_lyrics({'line':'We see the moon','melody':melody},lexicon,row,60,m.PITCH_NAMES)
        audio,receipt=v.render_voice(score,row,60,m.RATE,lambda:False)
        self.assertEqual(len(audio),88200)
        self.assertEqual(receipt['frames'],44100)
        self.assertGreater(max(abs(x) for x in audio),1000)
