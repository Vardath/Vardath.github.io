import unittest
from deepthort_local import cuneiform_reference as r

class CuneiformReferenceTests(unittest.TestCase):
    def test_pinned_unicode_and_sign_name(self):
        for label in ('𒀀','A'):
            result=r.match(label)
            self.assertFalse(result['visual_verified'])
            self.assertTrue(any(m['sign']=='A' and m['oid']=='o0000087' for m in result['matches']))
    def test_unknown_and_ambiguous(self):
        self.assertEqual(r.match('this is an invented sign #99')['matches'],[])
        result=r.match('a')
        self.assertTrue(any(m['matched_as']=='reading' for m in result['matches']))
        self.assertFalse(result['visual_verified'])
    def test_annotation_keeps_visual_results_separate(self):
        observations=[{'candidates':[],'box':[0,0,10,10]},{'candidates':['𒀀'],'box':[10,0,10,10]}]
        result=r.annotate(observations)
        self.assertEqual(result['observations'][0]['observation_index'],1)
        self.assertEqual(observations[1]['candidates'],['𒀀'])
        self.assertEqual(result['license'],'CC0-1.0')
        self.assertFalse(result['observations'][0]['candidates'][0]['visual_verified'])
if __name__=='__main__':unittest.main()
