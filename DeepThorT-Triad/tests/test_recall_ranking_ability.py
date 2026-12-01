import unittest
from unittest.mock import patch
from deepthort_local.recall_ranking import ordered_candidates

class RecallRankingTests(unittest.TestCase):
    def test_advisory_reorder_never_alters_candidate_identity(self):
        rows=[{'id':'A','observation':'blue menu','evidence':'x'},
              {'id':'B','observation':'reload owner','evidence':'y'}]
        with patch('deepthort_local.intelligence_runtime.invoke',return_value={'order':['B','A']}) as invoke:
            self.assertEqual(ordered_candidates('reload owner',rows),[rows[1],rows[0]])
            self.assertEqual(invoke.call_args.args[1],{'query':'reload owner','records':[
                {'id':'A','observation':'blue menu'},{'id':'B','observation':'reload owner'}]})
        for order in (['B'],['A','A'],['A','C'],None):
            with patch('deepthort_local.intelligence_runtime.invoke',return_value={'order':order}):
                self.assertEqual(ordered_candidates('reload owner',rows),rows)
        with patch('deepthort_local.intelligence_runtime.invoke',side_effect=ValueError('missing')):
            self.assertEqual(ordered_candidates('reload owner',rows),rows)

    def test_phonetic_reordering_preserves_original_evidence_and_scope(self):
        rows=[{'id':'A','observation':'unrelated menu','scope':'project-a','evidence':'source A'},
              {'id':'B','observation':'phonetic recall','scope':'project-a','evidence':'source B'}]
        with patch('deepthort_local.intelligence_runtime.invoke',return_value={'order':['B','A']}) as run:
            actual=ordered_candidates('fonetic',rows)
            self.assertIs(actual[0],rows[1])
            self.assertIs(actual[1],rows[0])
            run.assert_called_once_with('--rank-recall',{'query':'fonetic','records':[
                {'id':'A','observation':'unrelated menu'},{'id':'B','observation':'phonetic recall'}]},timeout=5)
        with patch('deepthort_local.intelligence_runtime.invoke',return_value={'order':['outside','B']}):
            self.assertEqual(ordered_candidates('fonetic',rows),rows)
