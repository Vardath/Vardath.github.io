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
