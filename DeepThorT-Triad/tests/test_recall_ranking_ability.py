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

    def test_sparse_comparison_falls_back_without_changing_candidates(self):
        from deepthort_local.intelligence_sparse_recall import compare,verified_scores
        reference=[[1.,2.],[0.,0.]]
        self.assertTrue(compare(reference,[[1.,2.],[0.,0.]]))
        for bad in ([[1.,2.]],[[1.,float('nan')],[0.,0.]],[[1.,9.],[0.,0.]],[[1.,2.,3.],[0.,0.]]):
            with patch('deepthort_local.intelligence_sparse_recall.score',return_value=bad):
                scores,status=verified_scores([['a'],['b']],[['a'],['missing']],reference)
                self.assertIs(scores,reference)
                self.assertEqual(status,'disagreement')
        with patch('deepthort_local.intelligence_sparse_recall.score',side_effect=ImportError('missing')):
            scores,status=verified_scores([['a'],['b']],[['a'],['missing']],reference)
            self.assertIs(scores,reference)
            self.assertEqual(status,'unavailable')
        with patch('deepthort_local.intelligence_sparse_recall.score',return_value=reference):
            self.assertEqual(verified_scores([['a'],['b']],[['a'],['missing']],reference),(reference,'verified'))

    def test_comparison_receipt_is_fixed_and_identity_preserving(self):
        from deepthort_local.recall_ranking import ranked_candidates
        rows=[{'id':'A','observation':'first'},{'id':'B','observation':'second'}]
        for status in ('verified','unavailable','disagreement','ordering_disagreement','not_applicable'):
            with patch('deepthort_local.intelligence_runtime.invoke',return_value={'order':['B','A'],'sparse_comparison':status}):
                ranked,observed=ranked_candidates('focus',rows)
                self.assertIs(ranked[0],rows[1])
                self.assertEqual(observed,status)
        for status in ('arbitrary model text',[],None):
            with patch('deepthort_local.intelligence_runtime.invoke',return_value={'order':['B','A'],'sparse_comparison':status}):
                self.assertEqual(ranked_candidates('focus',rows),(rows,'invalid_receipt'))
        with patch('deepthort_local.intelligence_runtime.invoke',side_effect=ValueError('unavailable')):
            self.assertEqual(ranked_candidates('focus',rows),(rows,'rank_unavailable'))
        with patch('deepthort_local.intelligence_runtime.invoke') as run:
            self.assertEqual(ranked_candidates('focus',rows[:1]),(rows[:1],'not_applicable'))
            run.assert_not_called()
