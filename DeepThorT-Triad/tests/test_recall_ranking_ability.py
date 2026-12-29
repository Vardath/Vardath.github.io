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

class LinguisticSourceTests(unittest.TestCase):
    def test_exact_source_offsets_and_sentence_boundaries(self):
        from deepthort_local.intelligence_linguistic import checked
        text="Keep A. Then B."
        def span(a,b):return {'start':a,'end':b,'text':text[a:b]}
        receipt={'tokens':[span(0,4),span(5,6),span(6,7),span(8,12),span(13,14),span(14,15)],
                 'sentences':[span(0,7),span(8,15)]}
        result=checked(text,receipt)
        self.assertTrue(result['source_offsets_verified'])
        self.assertFalse(result['semantic_identity_verified'])
        self.assertFalse(result['model_loaded'])
        with self.assertRaises(ValueError):
            checked(text,dict(receipt,tokens=receipt['tokens'][1:]))
        with self.assertRaises(ValueError):
            checked(text,dict(receipt,tokens=[dict(receipt['tokens'][0],text='Fake')]+receipt['tokens'][1:]))
        with self.assertRaises(ValueError):
            checked(text,dict(receipt,sentences=[span(0,2),span(2,15)]))


    def test_linguistic_tie_break_preserves_primary_scores_and_falls_back(self):
        from deepthort_local.intelligence_linguistic import break_ties
        import re
        texts={'A':'Keep. Source.','B':'Keep source.','C':'Keep source.'}
        def segment(text):
            def spans(pattern):
                return [{'start':m.start(),'end':m.end(),'text':m.group()} for m in re.finditer(pattern,text)]
            return {'tokens':spans(r'\w+|[^\w\s]'),'sentences':spans(r'[^\s.][^.]*\.')}
        keys={'A':(0,-2.),'B':(0,-2.),'C':(0,-1.)}
        actual,status=break_ties(['A','B','C'],keys,texts,{'keep','source'},segment=segment)
        self.assertEqual(actual,['B','A','C'])
        self.assertEqual(status,'reordered_equal_scores')
        keys['B']=(0,-1.)
        actual,status=break_ties(['A','B','C'],keys,texts,{'keep','source'},segment=segment)
        self.assertEqual(actual,['A','B','C'])
        def fail(text):raise ImportError('not installed')
        self.assertEqual(break_ties(['A','B','C'],{'A':(0,-2.),'B':(0,-2.),'C':(0,-1.)},texts,{'keep','source'},segment=fail),
                         (['A','B','C'],'unavailable'))


class UnicodeRecallTests(unittest.TestCase):
    def test_canonical_unicode_tokens_preserve_distinct_accents_and_scripts(self):
        from deepthort_local.recall_ranking import recall_tokens
        self.assertEqual(recall_tokens('CAFÉ cafe\u0301 cafe Русский हिन्दी'),['café','café','cafe','русский','हिन्दी'])
        self.assertEqual(recall_tokens('a_b file_12'),['file','12'])

    def test_short_wordnet_context_is_advisory_and_exact_terms_never_expand(self):
        from deepthort_local.recall_ranking import expanded_terms
        with patch('deepthort_local.intelligence_vocabulary.expand',return_value={'suggestions':{'fonetic':'phonetic'}}), \
             patch('deepthort_local.intelligence_wordnet.suggest',return_value={'bank':'shore'}) as wn:
            self.assertEqual(expanded_terms(['bank','river','fonetic','café'],{'shore','river','phonetic','café'}),['phonetic','shore'])
            wn.assert_called_once_with(['bank'],{'shore','river','phonetic','café'},context=['bank','river','fonetic','café'])
        with patch('deepthort_local.intelligence_vocabulary.expand',return_value={'suggestions':{}}), \
             patch('deepthort_local.intelligence_wordnet.suggest',return_value={'bank':'outside'}):
            self.assertEqual(expanded_terms(['bank'],{'shore'}),[])

    def test_native_order_cannot_override_unicode_exact_match(self):
        from deepthort_local.recall_ranking import ranked_candidates
        rows=[{'id':'A','observation':'cafe menu'},{'id':'B','observation':'cafe\u0301 menu'}]
        with patch('deepthort_local.intelligence_runtime.invoke',return_value={'order':['A','B']}):
            self.assertEqual(ranked_candidates('CAFÉ',rows),(rows,'invalid_receipt'))
        with patch('deepthort_local.intelligence_runtime.invoke',return_value={'order':['B','A']}):
            self.assertEqual(ranked_candidates('CAFÉ',rows),([rows[1],rows[0]],'not_reported'))
