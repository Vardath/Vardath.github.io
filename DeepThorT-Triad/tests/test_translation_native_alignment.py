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

if __name__=='__main__':unittest.main()
