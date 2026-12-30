import hashlib
import json
import unittest
from unittest.mock import Mock, patch
from deepthort_local import translation_calendar_evidence as c, translation_lexical_evidence as l, translation_memory as m, book_translation as b

def en_receipt(source,draft,reverse):
    return dict(pair='hymt3',source_language_candidates=['en'],source_sha256=hashlib.sha256(source.encode()).hexdigest(),draft=draft,roundtrip=reverse)

class FactReview(unittest.TestCase):
    def test_georgian_weekday(self):
        source='Meet us on Thursday.'
        wrong='შეგვხვდით ოთხშაბათს.'
        correct='შეგვხვდით ხუთშაბათს.'
        self.assertTrue(c.conflict(source,wrong,'Georgian',en_receipt(source,wrong,'Meet us on Thursday.')))
        self.assertFalse(c.conflict(source,correct,'Georgian',en_receipt(source,correct,'Meet us on Thursday.')))
        self.assertEqual(c.mentions('ერთი კვირა','ka'),[])
        self.assertEqual(c.mentions('ხუთშაბათამდე','ka')[0]['weekday'],'thursday')
    def test_reverse_weekdays(self):
        source='The appointment is on Thursday.'
        r=en_receipt(source,'translation','The appointment is on Monday.')
        self.assertIn('explicit_weekdays',c.roundtrip_fact_diagnostics(source,r))
        self.assertTrue(c.conflict(source,'translation','French',r))
        self.assertNotIn('explicit_weekdays',c.roundtrip_fact_diagnostics('Thursday came home.',en_receipt('Thursday came home.','draft','Monday came home.')))
        self.assertEqual(c.roundtrip_fact_diagnostics(source,{**r,'source_sha256':'bad'}),{})
    def test_indonesian_neutral_sibling_and_loan(self):
        r={'pair':'hymt3','source_language_candidates':['id','ms']}
        source='Adiknya datang.'
        self.assertTrue(l.lexical_conflicts(source,'His sister arrived.','English',r))
        self.assertFalse(l.lexical_conflicts(source,'Their younger sibling arrived.','English',r))
        self.assertFalse(l.lexical_conflicts(source,'His sister arrived.','English',r,context='Adiknya perempuan.'))
        self.assertTrue(l.lexical_conflicts('Buku dipinjamkan kepada teman.','The book was borrowed from a friend.','English',r))
        self.assertFalse(l.lexical_conflicts('Buku dipinjamkan kepada teman.','The book was lent to a friend.','English',r))
    def test_korean_neutral_sibling(self):
        r={'pair':'hymt3','source_language_candidates':['ko']}
        self.assertTrue(l.lexical_conflicts('동생이 왔다.','The brother came.','English',r))
        self.assertFalse(l.lexical_conflicts('남동생이 왔다.','The younger brother came.','English',r))
        self.assertFalse(l.lexical_conflicts('동생이 왔다.','The younger sibling came.','English',r))
    def test_danish_deadline(self):
        r={'pair':'multilingual','source_language_candidates':['da']}
        self.assertTrue(l.lexical_conflicts('Betal inden tirsdag.','Pay by Tuesday.','English',r))
        self.assertFalse(l.lexical_conflicts('Betal inden tirsdag.','Pay before Tuesday.','English',r))
        self.assertFalse(l.lexical_conflicts('Betal på tirsdag.','Pay on Tuesday.','English',r))
    def test_swahili_mango(self):
        r={'pair':'hymt3','source_language_candidates':['sw']}
        self.assertTrue(l.lexical_conflicts('Nunua maembe.','Buy apples.','English',r))
        self.assertFalse(l.lexical_conflicts('Nunua maembe.','Buy mangoes.','English',r))
        self.assertFalse(l.lexical_conflicts('Nunua maembe na matufaha.','Buy mangoes and apples.','English',r))
    def test_memory_readable(self):
        self.assertGreaterEqual(len(m._load()),29)
        self.assertTrue(any('completed past' in x for x in m.handling_cues('target.indonesian')))
    def test_same_language_retry(self):
        source='The technician carried the ladder.'
        draft='Le technicien portait l’échelle.'
        receipt=en_receipt(source,draft,'The worker carried the stairs.')
        grammar={'tokens':[{'pos':'NOUN','lemma':'technician','text':'technician'},{'pos':'NOUN','lemma':'ladder','text':'ladder'}]}
        client=Mock()
        client.completed_exchange.return_value=None
        client.chat.side_effect=[json.dumps({'status':'draft','draft':'The worker carried the stairs.','note':'This is the translation.'}),json.dumps({'status':'uncertain','draft':'different','note':'Ladder and stairs differ.'})]
        with patch('deepthort_local.translation_modern_morphology.checked_evidence',return_value=grammar):
            result=b._check_roundtrip_content(client,'session','French',source,('draft',draft,''),receipt,grammar,lambda:False)
        self.assertEqual(result[0],'uncertain')
        self.assertEqual(result[1],draft)
        self.assertEqual(client.chat.call_count,2)
        self.assertEqual(client.chat.call_args.kwargs['triad_role'],'receptionist')

    def test_single_reverse_lexical_contrast(self):
        source='The sailor dried the nets.'
        r=en_receipt(source,'foreign draft','The sailor wetted the fishing rods.')
        self.assertIn('drying_vs_wetting',c.roundtrip_fact_diagnostics(source,r))
        self.assertIn('net_vs_pole',c.roundtrip_fact_diagnostics(source,r))
        self.assertTrue(c.conflict(source,'foreign draft','Burmese',r))
        self.assertFalse(c.conflict(source,'changed draft','Burmese',r))
        source='She dried the net and wetted the pole.'
        r=en_receipt(source,'foreign draft','She wetted the pole and dried the net.')
        self.assertNotIn('drying_vs_wetting',c.roundtrip_fact_diagnostics(source,r))
        self.assertNotIn('net_vs_pole',c.roundtrip_fact_diagnostics(source,r))
        source='Bring two oranges.'
        self.assertIn('orange_fruit_vs_apple',c.roundtrip_fact_diagnostics(source,en_receipt(source,'draft','Bring two apples.')))
        source='The orange sign is visible.'
        self.assertFalse(c.roundtrip_fact_diagnostics(source,en_receipt(source,'draft','The orange sign is visible.')))
    def test_swahili_fruit_not_colour(self):
        r={'pair':'hymt3','source_language_candidates':['en']}
        self.assertTrue(l.lexical_conflicts('Buy three oranges.','Nunua njano tatu.','Swahili',r))
        self.assertFalse(l.lexical_conflicts('Buy three oranges.','Nunua machungwa matatu.','Swahili',r))
        self.assertFalse(l.lexical_conflicts('Buy orange paint.','Nunua rangi ya njano.','Swahili',r))
        self.assertFalse(l.lexical_conflicts('Buy three oranges and yellow paint.','Nunua machungwa matatu na rangi ya njano.','Swahili',r))

    def test_gender_neutral_reflexive_and_tagalog(self):
        r={'source_language_candidates':['tr']}
        self.assertTrue(l.lexical_conflicts('Birini kendisi için alacak.','They will buy one for himself.','English',r,context='Kardeşim geldi.'))
        self.assertFalse(l.lexical_conflicts('Birini kendisi için alacak.','They will buy one for themself.','English',r,context='Kardeşim geldi.'))
        self.assertFalse(l.lexical_conflicts('Birini kendisi için alacak.','He will buy one for himself.','English',r,context='Babam geldi.'))
        r={'source_language_candidates':['tl']}
        self.assertTrue(l.lexical_conflicts('Ibabalik niya ang tiket.','She will return the ticket.','English',r))
        self.assertFalse(l.lexical_conflicts('Ibabalik niya ang tiket.','They will return the ticket.','English',r))
    def test_malay_recipient_role(self):
        r={'source_language_candidates':['en']}
        self.assertTrue(l.lexical_conflicts('The teacher showed five students the map.','Guru menunjukkan lima pelajar kepada peta.','Malay',r))
        self.assertFalse(l.lexical_conflicts('The teacher showed five students the map.','Guru menunjukkan peta kepada lima pelajar.','Malay',r))
        self.assertFalse(l.lexical_conflicts('The teacher showed five students to their seats.','Guru menunjukkan lima pelajar kepada tempat duduk.','Malay',r))


class AlternateSpecialist(unittest.TestCase):
    def setUp(self):
        self.source='Buy three oranges.'
        self.source_hash=hashlib.sha256(self.source.encode()).hexdigest()
        self.client=Mock()
        self.primary=self.receipt('hymt3','Nunua njano tatu.','Buy three yellow things.')
        self.correct=self.receipt('multilingual','Nunua machungwa matatu.','Buy three oranges.')
    def receipt(self,pair,draft,reverse):
        return dict(pair=pair,source_sha256=self.source_hash,source_language_candidates=['en'],draft=draft,roundtrip=reverse)
    def find(self):
        return b._alternate_local_specialist(self.client,'s','Swahili',self.source,self.primary,lambda:False)
    def test_select_distinct_checked_candidate_not_first_wrong_one(self):
        wrong=self.receipt('translategemma','Nunua matufaha matatu.','Buy three apples.')
        with patch.object(b,'_neural_receipt',return_value=wrong) as neural,patch.object(b,'_multilingual_receipt',return_value=self.correct) as multi:
            actual=self.find()
        self.assertEqual(actual,self.correct)
        self.assertTrue(neural.call_args.kwargs['raw_only'])
        self.assertTrue(multi.call_args.kwargs['raw_only'])
    def test_strong_independent_agreement_avoids_general_model(self):
        self.primary.update(draft='Nunua machungwa matatu.',roundtrip=self.source,
                            manifest_sha256='a'*64,model_sha256='c'*64)
        self.correct.update(model_sha256='d'*64,manifest_sha256='b'*64)
        with patch('deepthort_local.translation_modern_morphology.evidence_for_specialist',return_value=None),patch.object(b,'_alternate_local_specialist',return_value=self.correct):
            result=b._review_specialist_draft(self.client,'s','Swahili',self.source,self.primary,lambda:False)
        self.assertEqual(result[:2],('draft',self.correct['draft']))
        self.assertIn('not human-verified',result[2])
        self.client.chat.assert_not_called()
        self.correct['model_sha256']=self.primary['model_sha256']
        self.assertFalse(b._specialists_exact_agreement(self.source,'Swahili',self.primary,self.correct))
        self.correct['model_sha256']='d'*64
        self.correct['roundtrip']='Buy two oranges.'
        self.assertFalse(b._specialists_exact_agreement(self.source,'Swahili',self.primary,self.correct))

    def test_no_alternate_on_invalid_source_identity(self):
        with patch.object(b,'_neural_receipt') as neural,patch.object(b,'_multilingual_receipt') as multi:
            self.primary['source_sha256']='wrong'
            self.assertIsNone(self.find())
        neural.assert_not_called()
        multi.assert_not_called()
    def test_skip_same_text_and_wrong_identity(self):
        duplicate={**self.primary,'pair':'translategemma'}
        fake={**self.correct,'source_sha256':'wrong'}
        with patch.object(b,'_neural_receipt',return_value=duplicate),patch.object(b,'_multilingual_receipt',return_value=fake):
            self.assertIsNone(self.find())
    def test_uninstalled_optional_route_can_be_skipped(self):
        with patch.object(b,'_neural_receipt',side_effect=ImportError('optional')),patch.object(b,'_multilingual_receipt',return_value=self.correct):
            self.assertEqual(self.find(),self.correct)
    def test_cancellation_propagates(self):
        with patch.object(b,'_neural_receipt',side_effect=InterruptedError),patch.object(b,'_multilingual_receipt') as multi:
            with self.assertRaises(InterruptedError):
                self.find()
        multi.assert_not_called()
    def test_conflicting_primary_uses_alternate_only_through_review(self):
        import json
        self.primary['manifest_sha256']='a'*64
        self.correct['manifest_sha256']='b'*64
        self.client.completed_exchange.return_value=None
        self.client.chat.return_value=json.dumps({'status':'draft','draft':'USE_B','note':'Oranges are fruit, not yellow.'})
        with patch('deepthort_local.translation_modern_morphology.evidence_for_specialist',return_value=None),patch.object(b,'_protected_names',return_value=[]),patch.object(b,'_alternate_local_specialist',return_value=self.correct),patch.object(b,'_independent_specialist_draft') as blind,patch.object(b,'_adjudicate_edit',return_value=('draft',self.correct['draft'],'Source states oranges.')) as adjudicate:
            result=b._review_specialist_draft(self.client,'s','Swahili',self.source,self.primary,lambda:False)
        self.assertEqual(result[:2],('draft',self.correct['draft']))
        self.assertIn('Independent existing specialist multilingual',result[2])
        blind.assert_not_called()
        adjudicate.assert_called_once()
        self.assertTrue(adjudicate.call_args.kwargs['force_source_review'])
        prompt=self.client.chat.call_args.args[1]
        self.assertIn('independent_specialist_pair',prompt)
        self.assertIn('not a claim of human verification',prompt)
    def test_failed_review_does_not_promote_alternate(self):
        self.primary['manifest_sha256']='a'*64
        self.correct['manifest_sha256']='b'*64
        self.client.completed_exchange.return_value=None
        self.client.chat.return_value='unparseable'
        with patch('deepthort_local.translation_modern_morphology.evidence_for_specialist',return_value=None),patch.object(b,'_protected_names',return_value=[]),patch.object(b,'_alternate_local_specialist',return_value=self.correct),patch.object(b,'_sentence_postedits',return_value=None):
            result=b._review_specialist_draft(self.client,'s','Swahili',self.source,self.primary,lambda:False)
        self.assertEqual(result[:2],('uncertain',self.primary['draft']))
    def test_thai_uses_independent_specialist_before_general_planner(self):
        self.source='เปิดประตูหลังอาหารเย็น'
        self.source_hash=hashlib.sha256(self.source.encode()).hexdigest()
        self.primary={**self.receipt('hymt3','Open the door after dinner.','เปิดประตูหลังอาหารเย็น'),'source_language_candidates':['th'],'manifest_sha256':'a'*64}
        self.correct={**self.receipt('multilingual','Open the door after the evening meal.','เปิดประตูหลังอาหารเย็น'),'source_language_candidates':['th'],'manifest_sha256':'b'*64}
        self.client.completed_exchange.return_value=None
        self.client.chat.return_value='{"status":"draft","draft":"KEEP_A","note":""}'
        with patch('deepthort_local.translation_modern_morphology.evidence_for_specialist',return_value=None),patch.object(b,'_protected_names',return_value=[]),patch.object(b,'_alternate_local_specialist',return_value=self.correct) as alternate,patch.object(b,'_independent_specialist_draft') as blind:
            result=b._review_specialist_draft(self.client,'s','English',self.source,self.primary,lambda:False)
        alternate.assert_called_once()
        blind.assert_not_called()
        self.assertEqual(result[:2],('draft',self.primary['draft']))
