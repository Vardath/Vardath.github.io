import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from deepthort_local import classical_reference as ref
from deepthort_local.chat_capabilities import classical_attachment_translation,answer_classical_attachment

class ClassicalLocalReview(TestCase):
    prompt='Translate this Classical Latin text into English with literal translation and word meanings.'
    def test_explicit_classical_review_only(self):
        self.assertTrue(classical_attachment_translation(self.prompt))
        for prompt in ('What would happen if I translate this Latin text?', 'Translate this French text into English with word meanings.',
                       'Compare attached photos of a Voynich manuscript.', 'Build a Latin translator.', 'What is in this attached text?'):
            self.assertFalse(classical_attachment_translation(prompt),prompt)
    def test_distinct_roles_and_exact_source_review(self):
        packet='Exact source packet: [source]\n'+self.prompt
        first='Candidate with incorrect tense.'
        expected='Corrected complete rendering and gloss.'
        seen=[]
        def ask(role,phase,p):
            seen.append((role,phase))
            if phase=='draft':
                self.assertEqual(p,packet);return first
            data=json.loads(p.split('REVIEW DATA:\n',1)[1])
            self.assertEqual(data,{'source_packet':packet,'first_draft':first})
            return json.dumps({'status':'corrected','answer':expected,'note':'Tense corrected.'})
        self.assertEqual(answer_classical_attachment(self.prompt,packet,ask),expected)
        self.assertEqual(seen,[('receptionist','draft'),('janus','review')])
    def test_incomplete_review_cannot_claim_accuracy(self):
        for bad in ('', 'I agree', '{"status":"agrees","answer":"","note":""}',
                    '{"status":"agrees","answer":"bad","answer":"duplicate","note":""}'):
            out=answer_classical_attachment(self.prompt,'source',lambda role,phase,p:'first draft' if phase=='draft' else bad)
            self.assertIn('first draft',out)
            self.assertIn('unverified draft',out)
    def test_uncertainty_survives_and_cancel_is_not_swallowed(self):
        def ask(role,phase,p):
            return 'draft' if phase=='draft' else json.dumps({'status':'uncertain','answer':'A possible reading.','note':'Case is ambiguous.'})
        self.assertIn('Case is ambiguous.',answer_classical_attachment(self.prompt,'source',ask))
        count=[]
        def first(*args):count.append(1);return 'draft'
        with self.assertRaises(InterruptedError):
            answer_classical_attachment(self.prompt,'source',first,cancelled=lambda:bool(count))
        self.assertEqual(count,[1])
    def test_attested_word_segmentation_and_visarga_only(self):
        cols='book#chapter#strophe#verse#position#word#substring_position#surface_form#lemma#coarse_pos#case#number#gender#person#tense_mode#synsets\n'
        # Synthetic annotated rows exercise the corpus-matching mechanism.
        rows='1#1#2#1#1#devā#1#deva#deva#NOUN#2#1#1#_#_#deity~1~2\n1#1#2#1#1#devā#2#ā#ā#ADV#_#_#_#_#_#\n1#1#2#1#2#naras#1#naras#nara#NOUN#1#1#1#_#_#person~1~2\n'
        with TemporaryDirectory() as d:
            p=Path(d)/'corpus.csv';p.write_text(cols+rows,encoding='utf8')
            source='deva ā naraḥ'
            actual=ref.sanskrit(source,p)
            self.assertEqual(actual['edition'],'Ṛgveda 1.1.2')
            self.assertEqual(actual['orthographic_IAST'],source)
            self.assertEqual(actual['source_corpus_segmented_forms'],['deva','ā','naras'])
            self.assertIn('segmented stanza',actual['source_key'])
            for wrong in ('deva ā','deva ā naram','deva ā naraḥ any','naraḥ deva ā'):
                self.assertIsNone(ref.sanskrit(wrong,p))
            p.write_text(cols+rows+rows.replace('1#1#2#','1#1#3#'),encoding='utf8')
            self.assertIsNone(ref.sanskrit(source,p))
