import unittest,json
from unittest.mock import Mock,patch
from deepthort_local import book_translation as b

class NativeAlignment(unittest.TestCase):
    def setUp(self):
        self.source='The office opens at nine on Monday. Leave the blue key on the desk.'
        self.units=[
            dict(source='The office opens at nine on Monday.',draft='สำนักงานเปิดเวลา 9.00 น. วันจันทร์',roundtrip='The office opens at nine on Monday.'),
            dict(source='Leave the blue key on the desk.',draft='วางกุญแจสีน้ำเงินไว้บนโต๊ะ',roundtrip='Leave the blue key on the desk.')]
        self.raw=' '.join(r['draft'] for r in self.units)
        self.receipt=dict(pair='multilingual',draft=self.raw,roundtrip=self.source,manifest_sha256='a'*64,aligned_units=self.units)
        self.client=Mock();self.client.completed_exchange.return_value=None

    def test_receipt_preserves_target_units_without_full_stops(self):
        self.assertEqual(b._receipt_alignment(self.source,self.receipt),self.units)
        self.assertNotEqual(b._aligned_sentences(self.raw),[r['draft'] for r in self.units])
        self.client.chat.side_effect=[json.dumps(dict(status='draft',draft=r['draft'],note=''),ensure_ascii=False) for r in self.units]
        with patch.object(b,'_protected_names',return_value=[]),patch.object(b,'_independent_specialist_draft',return_value=None):
            result=b._review_specialist_draft(self.client,'native','Thai',self.source,self.receipt,lambda:False)
        self.assertEqual(result[:2],('draft',self.raw))
        for i,call in enumerate(self.client.chat.call_args_list):
            data=json.loads(call.args[1].split('TRANSLATION INPUT:\n',1)[1])
            self.assertEqual(data['machine_draft'],self.units[i]['draft'])
            self.assertEqual(data['source'],self.units[i]['source'])
            self.assertEqual(data['roundtrip_diagnostic_not_proof'],self.units[i]['roundtrip'])
        self.assertIn('not human-verified',result[2])

    def test_independent_drafts_are_individually_aligned(self):
        self.client.chat.side_effect=[json.dumps(dict(status='draft',draft=r['draft'],note=''),ensure_ascii=False) for r in self.units]
        with patch.object(b,'_protected_names',return_value=[]),patch.object(b,'_independent_specialist_draft',side_effect=[r['draft'] for r in self.units]) as blind:
            result=b._review_specialist_draft(self.client,'native','Thai',self.source,self.receipt,lambda:False)
        self.assertEqual(result[:2],('draft',self.raw))
        for i,call in enumerate(blind.call_args_list):
            self.assertEqual(call.args[3],self.units[i]['source'])
            self.assertEqual(call.kwargs['parent_source'],self.source)
        for i,call in enumerate(self.client.chat.call_args_list):
            data=json.loads(call.args[1].split('TRANSLATION INPUT:\n',1)[1])
            self.assertEqual(data['independent_draft'],self.units[i]['draft'])

    def test_bad_alignment_never_accepted(self):
        for rows in ([],self.units[:1],self.units[::-1],[dict(self.units[0],draft=''),self.units[1]], [dict(self.units[0],roundtrip='Different'),self.units[1]]):
            with self.subTest(rows=rows):
                with self.assertRaises(ValueError):b._receipt_alignment(self.source,dict(self.receipt,aligned_units=rows))

    def test_wrong_unit_not_silently_approved(self):
        first,second=self.units
        output=lambda d:json.dumps(dict(status='draft',draft=d,note=''),ensure_ascii=False)
        self.client.chat.side_effect=[output(first['draft']),output(''),output('')]
        with patch.object(b,'_protected_names',return_value=[]),patch.object(b,'_independent_specialist_draft',return_value=None):
            result=b._review_specialist_draft(self.client,'native','Thai',self.source,self.receipt,lambda:False)
        self.assertEqual(result[:2],('uncertain',self.raw))
        self.assertIn('Sentence 2 could not be reviewed',result[2])

    def test_blind_unit_rejects_context_leak_and_retries(self):
        source='The window is open.'
        context='The door is closed. The window is open.'
        response=lambda text,status='draft':json.dumps(dict(status=status,draft=text,note=''),ensure_ascii=False)
        self.client.chat.side_effect=[response('La porte est fermée. La fenêtre est ouverte.'),response('La fenêtre est ouverte.')]
        draft=b._independent_specialist_draft(self.client,'blind','French',source,[],lambda:False,parent_source=context)
        self.assertEqual(draft,'La fenêtre est ouverte.')
        self.assertEqual(self.client.chat.call_count,2)
        self.assertIn('one requested source unit',self.client.chat.call_args.args[1])

    def test_uncertain_blind_draft_cannot_corroborate_an_edit(self):
        self.client.chat.return_value=json.dumps(dict(status='uncertain',draft='La fenêtre est ouverte.',note='Unclear subject.'))
        self.assertIsNone(b._independent_specialist_draft(self.client,'blind','French','The window is open.',[],lambda:False))
        self.assertEqual(self.client.chat.call_count,2)

    def test_source_grammar_demotes_only_corroborated_ordinary_name_guesses(self):
        from hashlib import sha256
        from deepthort_local import translation_modern_morphology as g
        source='Schlüssel Anna Rose'
        def token(text,start,pos,entity,morph):
            return dict(text=text,start=start,end=start+len(text),pos=pos,morph=morph,entity=entity,dep='dep',head=start,lemma=text)
        evidence=dict(source_language='de',source_sha256=sha256(source.encode()).hexdigest(),model=g.model_name('de'),manifest_sha256=g.MANIFEST_SHA256,human_reviewed=False,tokens=[
            token('Schlüssel',0,'NOUN','MISC','Case=Acc|Number=Sing'),token('Anna',10,'PROPN','PER','Case=Nom'),token('Rose',15,'NOUN','PER','Case=Nom')])
        self.assertEqual(b._grammar_review_names(source,['Schlüssel','Rose'],'Key and Anna and a rose.',evidence),['Rose','Anna'])
        self.assertEqual(b._grammar_review_names(source,['Schlüssel'],'Schlüssel and Anna.',evidence),['Schlüssel','Anna'])
        self.assertEqual(b._grammar_review_names(source,['Schlüssel'],'Key.',dict(evidence,source_sha256='bad')),['Schlüssel'])
        self.assertIsNone(b._grammar_review_names(source,None,'Key.',evidence))

    def test_title_and_time_abbreviations_are_not_extra_sentences(self):
        text='Dr. Nguyen meets Ms. Chen at 3 p.m. on Thursday. Come at 4 p.m.'
        self.assertEqual(b._aligned_sentences(text),['Dr. Nguyen meets Ms. Chen at 3 p.m. on Thursday.','Come at 4 p.m.'])
        self.assertEqual(b._sentence_boundary_count(text),2)
        self.assertEqual(b._target_unit_segments('Dr. Patel is away this morning.','English'),['Dr. Patel is away this morning.'])
        self.assertEqual(b._aligned_sentences('Call at 3 p.m. Leave the report.'),['Call at 3 p.m.','Leave the report.'])
        self.assertEqual(b._aligned_sentences('门开了。请进。'),['门开了。','请进。'])

    def test_unspaced_source_exact_citations(self):
        self.assertTrue(b._reason_cites_source('请到图书馆，不要去医院。','The quoted source “图书馆” means library.'))
        self.assertTrue(b._reason_cites_source('新しい建物に入ってください。','The original “新しい” says new.'))
        self.assertTrue(b._reason_cites_source('กรุณาไปห้องสมุด','Source “ห้องสมุด” specifies the library.'))
        self.assertFalse(b._reason_cites_source('请到图书馆，不要去医院。','The old building.'))
        self.assertFalse(b._reason_cites_source('请到图书馆，不要去医院。','The source character “馆” alone.'))
        self.assertFalse(b._reason_cites_source('Book returned','Source says bookcase.'))
        self.assertTrue(b._reason_cites_source('The book was returned','The source says book.'))

    def test_adjudication_excludes_other_sentences_from_source_scope(self):
        source='The flowers wilted.'
        parent=source+' The owner closed the gate.'
        raw='Les fleurs fleurissaient.'
        proposed='Les fleurs se sont fanées.'
        self.client.chat.return_value=json.dumps(dict(status='draft',draft=proposed,note='The source says wilted.'))
        result=b._adjudicate_edit(self.client,'scope','French',source,raw,proposed,None,[],lambda:False,parent_source=parent,sentence_index=0)
        self.assertEqual(result[:2],('draft',proposed))
        prompt=self.client.chat.call_args.args[1]
        self.assertNotIn('closed the gate',prompt)
        data=json.loads(prompt.split('TRANSLATION INPUT:\n',1)[1])
        self.assertEqual(data['source'],source)
        self.assertNotIn('parent_source',data)
        self.assertIn('another sentence',prompt)
        self.assertIn('stylistic equivalence is not uncertainty',prompt)

    def test_adjudication_requires_source_citation_and_uses_grammar(self):
        source='请到图书馆，不要去医院。'
        raw='Please go to the hospital.'
        proposed='Please go to the library, not the hospital.'
        for note,expected in [('The source “图书馆” specifies the library.', 'draft'),('Candidate B is better.', 'uncertain')]:
            self.client.chat.return_value=json.dumps(dict(status='draft',draft=proposed,note=note),ensure_ascii=False)
            result=b._adjudicate_edit(self.client,'review','English',source,raw,proposed,'Visit the library instead of the hospital.',[],lambda:False,grammar_hint='Advisory exact grammar fixture. ')
            self.assertEqual(result[:2],(expected,proposed))
            self.assertIn('Advisory exact grammar fixture.',self.client.chat.call_args.args[1])
            self.assertIn('Do NOT translate anew',self.client.chat.call_args.args[1])

if __name__=='__main__':unittest.main()
