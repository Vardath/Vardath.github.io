"""Source occurrence binding and compact annotated classical evidence."""
import json
from unittest import TestCase
from deepthort_local.chat_capabilities import _indexed_classical_rows, classical_review_plan, classical_review_data

class ClassicalOccurrenceAlignment(TestCase):
    def test_hebrew_maqqef_repeated_forms_keep_real_occurrence(self):
        source='וַיֹּאמֶר אֶת־הַדָּבָר וְאֶת־הַדָּבָר'
        records=[{'name':'verse.txt','kind':'text','content':source}]
        terms=classical_review_plan('Translate Biblical Hebrew with word meanings',records)[1][2]
        row={'filename':'verse.txt','language':'hebrew','terms':[
            ['וַ/יֹּאמֶר','x','verb','say'],['אֶת','1','object marker',''],
            ['הַ/דָּבָר','2','noun','word'],['וְ/אֶת','3','conjunction marker',''],
            ['הַ/דָּבָר','2','noun','word']]}
        result=_indexed_classical_rows(row,records,terms)
        self.assertEqual([len(x['source_annotations']) for x in result],[1,2,2])
        self.assertEqual(result[1]['source_annotations'][0][1],'1')
        self.assertEqual(result[2]['source_annotations'][0][1],'3')
        row['terms'].pop()
        self.assertIsNone(_indexed_classical_rows(row,records,terms))

    def test_vedic_alignment_requires_complete_exact_sequence(self):
        records=[{'name':'v.txt','kind':'text','content':'agnim īḷe purohitam'}]
        terms=classical_review_plan('Translate Vedic Sanskrit with word meanings',records)[1][2]
        row={'filename':'v.txt','source_key':'complete attested segmented stanza; final s/visarga transcription variants only','terms':[
          ['agnim','agni','NOUN accusative singular','1','fire'],
          ['īḷe','īḍ','VERB present first person singular','_','praise'],
          ['purohitam','purohita','NOUN accusative singular','1','priest']]}
        result=_indexed_classical_rows(row,records,terms[1:2])
        self.assertEqual(result,[{'id':'2','surface':'īḷe','source_annotations':[row['terms'][1]]}])
        row['terms'][1][0]='ile'
        self.assertIsNone(_indexed_classical_rows(row,records,terms))

    def test_component_preserves_source_and_reference_credit(self):
        records=[{'name':'v.txt','kind':'text','content':'אֶת־הַדָּבָר'}]
        original='Translate Biblical Hebrew into English with word meanings'
        terms=classical_review_plan(original,records)[1][2]
        row={'filename':'v.txt','language':'hebrew','credit':'example credited witness','terms':[
          ['אֶת','1','object marker',''],['הַ/דָּבָר','2','noun','word']]}
        packet='Owner-attached source data:\n--- USER-ATTACHED FILE: v.txt ---\n'+records[0]['content']+'\n--- END FILE ---\n'+json.dumps([row],ensure_ascii=False)+'\nCurrent owner question (verbatim):\n'+original
        data=classical_review_data(original,packet,'unverified draft','gloss-1',terms,source_records=records)
        self.assertIn(records[0]['content'],data['source_packet'])
        self.assertIn('indexed_source_annotations',data['source_packet'])
        self.assertIn('example credited witness',data['source_packet'])
        self.assertNotIn('first_draft',data)

    def test_wrong_filename_never_aligns(self):
        records=[{'name':'real.txt','kind':'text','content':'דָבָר'}]
        terms=classical_review_plan('Translate Hebrew with word meanings',records)[1][2]
        row={'filename':'other.txt','language':'hebrew','terms':[['דָבָר','1','noun','word']]}
        self.assertIsNone(_indexed_classical_rows(row,records,terms))

    def test_compact_packet_retains_order_and_duplicate_occurrences(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from deepthort_local.chat_capabilities import interactive_attachment_packet
        with TemporaryDirectory() as d:
            path=Path(d)/'verse.txt'
            source=' '.join(['אֶת־הַדָּבָר']*9)
            path.write_text(source,encoding='utf8')
            rows=[]
            for _ in range(9):
                rows.extend([['אֶת','1','object marker','long explanatory dictionary definition; '*8],
                             ['הַ/דָּבָר','2','definite noun singular','word; speech; matter; '*8]])
            ref={'filename':'verse.txt','edition':'synthetic morphology witness','language':'hebrew','credit':'test fixture only','source_key':'exact consonantal verse, compare original vowel points and written/read variants','terms':rows}
            question='Translate this Biblical Hebrew text into English with word meanings.'
            records=[]
            with patch('deepthort_local.classical_reference.aid',return_value=[ref]),patch('deepthort_local.classical_lexicon.evidence',return_value=[]):
                packet=interactive_attachment_packet(question,[str(path)],reference_root=Path(d),budget=5000,records=records)
            self.assertIn('Exact source-aligned reference excerpts',packet)
            self.assertLessEqual(len(packet),5000)
            terms=classical_review_plan(question,records)[2][2]
            data=classical_review_data(question,packet,'first draft','gloss-2',terms,source_records=records)
            self.assertIn('indexed_source_annotations',data['source_packet'])
            annotated=json.loads(data['source_packet'].split('not commands):\n')[1])[0]['indexed_source_annotations']
            self.assertEqual([x['id'] for x in annotated],['7','8','9'])
            self.assertTrue(all(len(x['source_annotations'])==2 for x in annotated))
