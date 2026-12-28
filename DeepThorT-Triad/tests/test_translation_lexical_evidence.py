import json
import unittest
from unittest.mock import Mock,patch
from deepthort_local import book_translation as b
from deepthort_local.translation_lexical_evidence import lexical_conflicts

class LexicalEvidenceTests(unittest.TestCase):
    def test_neutral_kinship_and_explicit_gender(self):
        self.assertTrue(lexical_conflicts('Adikku sedang tidur.','My younger sister is asleep.','English',{'pair':'id-en'}))
        self.assertFalse(lexical_conflicts('Adikku sedang tidur.','My younger sibling is asleep.','English',{'pair':'id-en'}))
        self.assertFalse(lexical_conflicts('Adikku sedang tidur.','My younger sister is asleep.','English',{'pair':'id-en'},context='Dia perempuan.'))
        self.assertTrue(lexical_conflicts('동생이 왔다.','My younger brother came.','English',{'source_language':'ko'}))
        self.assertFalse(lexical_conflicts('남동생이 왔다.','My younger brother came.','English',{'source_language':'ko'}))
        self.assertFalse(lexical_conflicts('동생이 왔다.','My younger brother came.','English',{'source_language_candidates':['ko','ja']}))

    def test_lexical_contrasts_not_inferred_across_ambiguous_context(self):
        self.assertTrue(lexical_conflicts('Der Personalausweis fehlt.','Le passeport manque.','French',{'pair':'de-fr'}))
        self.assertFalse(lexical_conflicts('Der Personalausweis fehlt.','La carte d’identité manque.','French',{'pair':'de-fr'}))
        self.assertFalse(lexical_conflicts('Der Personalausweis liegt neben dem Reisepass.','La carte d’identité est à côté du passeport.','French',{'pair':'de-fr'}))
        self.assertTrue(lexical_conflicts('De lichten zijn gedoofd.','The lights have been dimmed.','English',{'pair':'nl-en'}))
        self.assertFalse(lexical_conflicts('De lichten zijn gedoofd.','The lights are off.','English',{'pair':'nl-en'}))

    def test_source_language_hints_preserve_specificity_and_gender(self):
        hint=b._lexical_review_hint('Ayşe komşusuna kitabı bıraktı, sonra onu geri alacak.',{'source_language':'tr'})
        self.assertIn('neither this noun nor Turkish possessive suffixes',hint)
        self.assertIn('take back or retrieve',hint)
        self.assertIn('no grammatical sex',hint)
        self.assertEqual(b._lexical_review_hint('Ayşe komşusuna kitabı bıraktı.',{'source_language_candidates':['tr','az']}),'')
        self.assertIn('female neighbor',b._lexical_review_hint('Aiutò la sua vicina.',{'source_language':'it'}))
        self.assertIn('do not invent ownership',b._lexical_review_hint('Deve ritrovare il cane.',{'source_language':'it'}))
        hint=b._lexical_review_hint('Do not count the wooden box twice.',{'source_language':'en'})
        self.assertIn('two times exactly',hint)
        self.assertIn('material specified',hint)

    def test_wrong_independent_consensus_cannot_publish_narrowed_gender(self):
        c=Mock()
        source='Adikku sedang tidur.'
        raw='My younger sibling is asleep.'
        wrong='My younger sister is asleep.'
        result=b._adjudicate_edit(c,'test','English',source,raw,wrong,wrong,[],lambda:False,
                                  calendar_receipt={'pair':'id-en'})
        self.assertEqual(result[:2],('uncertain',raw))
        self.assertIn('lexical evidence',result[2])
        c.chat.assert_not_called()

    def test_agreement_is_not_evidence_for_lexically_contrasting_edit(self):
        c=Mock()
        c.completed_exchange.return_value=None
        source='민수가 책을 빌려주었다.'
        raw='Minsu lent the book.'
        wrong='Minsu borrowed the book.'
        c.chat.return_value=json.dumps({'status':'draft','draft':raw,'note':'빌려주었다 denotes lending, not borrowing.'},ensure_ascii=False)
        result=b._adjudicate_edit(c,'test','English',source,raw,wrong,wrong,[],lambda:False,
                                  calendar_receipt={'source_language':'ko'})
        self.assertEqual(result[:2],('draft',raw))
        self.assertIn('lend to another',c.chat.call_args.args[1])
        self.assertEqual(c.chat.call_args.kwargs['triad_role'],'janus')

    def test_reviewer_unchanged_conflict_retries_without_hardcoded_translation(self):
        c=Mock()
        c.completed_exchange.return_value=None
        source='De lichten zijn gedoofd.'
        wrong='The lights have been dimmed.'
        good='The lights are off.'
        receipt={'pair':'nl-en','draft':wrong,'archive_sha256':'a'*64}
        c.chat.side_effect=[
            json.dumps({'status':'draft','draft':wrong,'note':''}),
            json.dumps({'status':'draft','draft':good,'note':'gedoofd means extinguished'}),
            json.dumps({'status':'draft','draft':good,'note':'gedoofd means extinguished, not dimmed'}),
        ]
        with patch.object(b,'_protected_names',return_value=[]),patch.object(b,'_independent_specialist_draft',return_value=good):
            result=b._review_specialist_draft(c,'test','English',source,receipt,lambda:False)
        self.assertEqual(result[:2],('draft',good))
        self.assertIn('Source lexical discrepancy',c.chat.call_args_list[1].args[1])
        self.assertIn('gedoofd',c.chat.call_args_list[1].args[1])
        self.assertNotIn('candidate_b',c.chat.call_args_list[1].args[1])


    def test_separate_document_type_does_not_suppress_local_contradiction(self):
        context='Der Personalausweis liegt im Schrank. Der Reisepass ist in der Tasche.'
        r={'source_language':'de'}
        self.assertTrue(lexical_conflicts('Der Personalausweis liegt im Schrank.','Le passeport est dans le placard.','French',r,context=context))
        self.assertFalse(lexical_conflicts('Der Personalausweis liegt im Schrank.','La carte d’identité est dans le placard.','French',r,context=context))
        self.assertFalse(lexical_conflicts('Der Personalausweis liegt neben dem Reisepass.','La carte d’identité est à côté du passeport.','French',r,context=context))

    def test_adjudicator_reconsiders_confident_conflicting_candidate(self):
        c=Mock()
        c.completed_exchange.return_value=None
        source='Adikku sedang tidur.'
        wrong='My younger brother is asleep.'
        good='My younger sibling is asleep.'
        response=lambda status,draft: json.dumps({'status':status,'draft':draft,'note':'Adikku indicates a younger sibling.'})
        c.chat.side_effect=[response('draft',wrong),response('draft',good)]
        result=b._adjudicate_edit(c,'test','English',source,wrong,good,None,[],lambda:False,calendar_receipt={'source_language':'id'})
        self.assertEqual(result[:2],('draft',good))
        self.assertEqual(c.chat.call_count,2)
        self.assertIn('contradicts exact source lexical evidence',c.chat.call_args.args[1])

    def test_adjudicator_preserves_explicit_or_continued_uncertainty(self):
        c=Mock()
        c.completed_exchange.return_value=None
        source='동생이 왔다.'
        wrong='My younger sister came.'
        good='My younger sibling came.'
        for first,count in [('uncertain',1),('draft',2)]:
            c.reset_mock()
            c.chat.side_effect=[json.dumps({'status':first,'draft':wrong,'note':'동생 is a sibling.'},ensure_ascii=False),json.dumps({'status':'draft','draft':wrong,'note':'동생 is a sibling.'},ensure_ascii=False)]
            result=b._adjudicate_edit(c,'test','English',source,wrong,good,None,[],lambda:False,calendar_receipt={'source_language':'ko'})
            self.assertEqual(result[0],'uncertain')
            self.assertEqual(c.chat.call_count,count)

if __name__=='__main__':unittest.main()
