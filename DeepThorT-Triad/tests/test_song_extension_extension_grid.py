import unittest
from deepthort_local import long_music as composer
from deepthort_local.verified_music.extension_grid import additional_rows

class ExtGrid(unittest.TestCase):
    def rows(self,original,target,bpm):
        old=composer.grid(original,bpm)
        kwargs=dict(rate=composer.RATE,ppq=composer.PPQ,max_segment_seconds=composer.MAX_SEGMENT_SECONDS,max_ticks=composer.arrangement.MAX_TICKS)
        before=repr(old);new=additional_rows(old,original,target,bpm,**kwargs)
        self.assertEqual(repr(old),before)
        self.assertEqual(new[0]['start_frame'],original*composer.RATE)
        self.assertEqual(new[0]['index'],len(old)+1)
        self.assertEqual(sum(x['frames'] for x in new),(target-original)*composer.RATE)
        self.assertTrue(all(0<x['frames']<=composer.RATE*composer.MAX_SEGMENT_SECONDS for x in new))
        return new
    def test_aligned(self):self.rows(12,47,120)
    def test_partial(self):
        rows=self.rows(4,5,75);self.assertEqual(rows[-1]['ticks'],600);self.assertEqual(rows[-1]['beats'],2)
    def test_distinct_long_target(self):self.rows(12,1273,120)
    def test_beyond_old_two_hour_limit(self):self.rows(12,7201,120)
    def test_bad_source(self):
        old=composer.grid(4,75);old[0]['start_frame']=1
        with self.assertRaises(ValueError):additional_rows(old,4,5,75,rate=composer.RATE,ppq=composer.PPQ,max_segment_seconds=20,max_ticks=composer.arrangement.MAX_TICKS)
    def test_all_supported_tempos(self):
        for bpm in composer.TEMPOS:
            with self.subTest(bpm=bpm):self.rows(60,61,bpm)
if __name__=='__main__':unittest.main()
