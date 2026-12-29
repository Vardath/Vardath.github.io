import unittest
from deepthort_local import long_music as composer
from deepthort_local.verified_music.extension_grid import additional_rows
from deepthort_local.verified_music.extension_score import score_for_added_phrase

class ExactExtensionScore(unittest.TestCase):
    def setup_score(self,bpm,target):
        old=composer.grid(4,bpm)
        row=additional_rows(old,4,target,bpm,rate=composer.RATE,ppq=composer.PPQ,max_segment_seconds=20,max_ticks=composer.arrangement.MAX_TICKS)[-1]
        plan={'title':'Synthetic exercise','theme':'Practice intervals','parts':[{'name':'Tone','program':0,'voice':{'timbre':'sine','gain_db':-6,'pan':0}}],'sections':[{'name':'exercise','development':'test','segments':1}]}
        cells={'parts':[{'name':'Tone','A':['C4','D4','E4','F4'],'B':['D4','C4','F4','E4'],'C':['E4','F4','C4','D4'],'velocity':80,'rhythm':'eighths'}],'progression':'A'}
        return row,plan,cells
    def test_partial_quarter(self):
        row,plan,cells=self.setup_score(75,5)
        raw,spec,digest=score_for_added_phrase(cells,plan,75,row,composer=composer)
        notes=composer.arrangement.inspect(raw)['parts'][0]['notes'];self.assertEqual(max(n[0]+n[1] for n in notes),600)
        self.assertEqual(composer.synthesis.schedule(raw,spec)[1],22050)
    def test_whole_beat(self):
        row,plan,cells=self.setup_score(120,5)
        self.assertEqual(score_for_added_phrase(cells,plan,120,row,composer=composer),composer.score_from_cells(cells,plan,120,row))
    def test_bad_partial(self):
        row,plan,cells=self.setup_score(75,5);row['ticks']=480
        with self.assertRaises(ValueError):score_for_added_phrase(cells,plan,75,row,composer=composer)
    def test_syncopated_partial(self):
        row,plan,cells=self.setup_score(75,5);cells['parts'][0]['rhythm']='syncopated'
        raw,spec,_=score_for_added_phrase(cells,plan,75,row,composer=composer)
        self.assertEqual(composer.synthesis.schedule(raw,spec)[1],22050)
if __name__=='__main__':unittest.main()
