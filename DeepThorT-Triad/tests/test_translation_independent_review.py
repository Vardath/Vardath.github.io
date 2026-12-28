import json
import unittest
from unittest.mock import Mock,patch
from deepthort_local import book_translation as b


class IndependentTranslationReview(unittest.TestCase):
    def setUp(self):
        self.client=Mock()
        self.client.completed_exchange.return_value=None
        self.source='Ana left a red cup in the drawer. She did not close the door.'
        self.raw="Ana a laissé une tasse rouge dans le tiroir. Elle n’a pas fermé la porte."
        self.receipt={'pair':'en-fr','draft':self.raw,'archive_sha256':'a'*64}
    def review(self,replies):
        self.client.chat.side_effect=[json.dumps(r,ensure_ascii=False) for r in replies]
        with patch.object(b,'_protected_names',return_value=['Ana']),patch.object(b,'_independent_specialist_draft',return_value='Independent candidate. Other sentence.'):
            return b._review_specialist_draft(self.client,'session','French',self.source,self.receipt,lambda:False)
    def test_preserve_whole_machine_translation_and_use_other_model(self):
        status,draft,note=self.review([{'status':'draft','draft':self.raw,'note':''}])
        self.assertEqual((status,draft),('draft',self.raw))
        _,prompt=self.client.chat.call_args.args[:2]
        self.assertIn('copy it verbatim',prompt)
        data=json.JSONDecoder().raw_decode(prompt.split('TRANSLATION INPUT:\n',1)[1])[0]
        self.assertEqual(data['machine_draft'],self.raw)
        self.assertEqual(data['source'],self.source)
        self.assertEqual(self.client.chat.call_args.kwargs['triad_role'],'receptionist')
        self.assertIn('not human-verified',note)
    def test_correction_requires_note_and_preserves_sentence_count(self):
        revised=self.raw.replace('tasse rouge','tasse bleue')
        self.receipt['draft']=revised
        status,draft,note=self.review([{'status':'draft','draft':self.raw,'note':''},
                                       {'status':'draft','draft':self.raw,'note':'red means rouge, not bleue'}])
        self.assertEqual((status,draft),('draft',self.raw));self.assertEqual(self.client.chat.call_count,2)
        self.assertIn('red means rouge',note)
    def test_invalid_reviews_keep_original_as_unverified(self):
        status,draft,note=self.review([{'status':'draft','draft':self.raw.split('.')[0]+'.','note':'shortened'},
                                       {'status':'draft','draft':self.raw.replace('Ana','Ava'),'note':'changed name'}])
        self.assertEqual((status,draft),('uncertain',self.raw))
        self.assertIn('uncorrected specialist draft',note)
    def test_general_route_rejects_missing_sentence(self):
        with patch.object(b,'_specialist_receipt',return_value=None),patch.object(b,'_protected_names',return_value=['Ana']):
            self.client.chat.return_value=json.dumps({'status':'draft','draft':self.raw.split('.')[0]+'.','note':''})
            result=b._translate_fragment(self.client,'s','French','line 1',self.source,lambda:False)
            self.assertEqual(result[0],'untranslated')

if __name__=='__main__':unittest.main()
