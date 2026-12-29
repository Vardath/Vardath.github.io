import json
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from deepthort_local import classical_reference as ref
from deepthort_local.chat_capabilities import classical_attachment_translation,answer_classical_attachment,classical_review_plan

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
        source=[{'kind':'text','name':'text.txt','content':'Caesar venit.'}]
        seen=[]
        def ask(role,phase,p):
            seen.append((role,phase))
            if phase=='draft':
                self.assertEqual(p,packet);return first
            data=json.loads(p.split('REVIEW DATA:\n',1)[1])
            self.assertEqual(data['source_packet'],packet)
            if phase=='review-literal':
                self.assertEqual(data['first_draft'],first)
                answer='Caesar came.' 
            elif phase=='review-gloss-1':
                self.assertNotIn('first_draft',data)
                self.assertEqual(data['original_packet_sha256'],hashlib.sha256(packet.encode('utf8')).hexdigest())
                self.assertEqual(data['terms'],[{'id':'1','surface':'Caesar','filename':'text.txt'},
                                                {'id':'2','surface':'venit.','filename':'text.txt'}])
                answer={'1':'Caesar; subject','2':'came; third person perfect'}
            else:self.fail(phase)
            return json.dumps({'status':'corrected','answer':answer,'note':'Tense corrected.'})
        answer=answer_classical_attachment(self.prompt,packet,ask,source_records=source)
        self.assertIn('**Literal translation**\nCaesar came.',answer)
        self.assertIn('**Word meanings**\n1. **Caesar**',answer)
        self.assertIn('2. **venit.**',answer)
        self.assertEqual(seen,[('receptionist','draft'),('janus','review-literal'),('janus','review-gloss-1')])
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
    def test_multisection_review_never_drops_glosses(self):
        question='Translate this Pali text into English with IAST transliteration, word meanings, grammatical notes and interpretation.'
        records=[{'kind':'text','name':'a.txt','content':'a b c d e f g h'}]
        self.assertEqual([p[0] for p in classical_review_plan(question,records)],
                         ['literal','transliteration','gloss-1','gloss-2','grammar','interpretation'])
        calls=[]
        def ask(role,phase,packet):
            calls.append(phase)
            if phase=='draft':return 'raw first draft'
            data=json.loads(packet.split('REVIEW DATA:\n',1)[1])
            if phase=='review-literal':return '{"status":"corrected","answer":"a literal rendering","note":""} trailing text'
            if phase=='review-gloss-1':return json.dumps({'status':'corrected','answer':{'1':'missing other terms'},'note':''})
            if 'gloss-' in phase:answer={t['id']:'gloss '+t['surface'] for t in data['terms']}
            else:answer='section '+data['section']
            return json.dumps({'status':'corrected','answer':answer,'note':''})
        out=answer_classical_attachment(question,'source packet',ask,source_records=records)
        for heading in ('Literal translation','Transliteration','Word meanings','Grammatical notes','Interpretive notes'):
            self.assertIn('**'+heading+'**',out)
        for n,term in enumerate('abcdefgh',1):self.assertIn(f'{n}. **{term}**',out)
        self.assertIn('review-literal-retry',calls)
        self.assertIn('review-gloss-1-retry',calls)
        self.assertNotIn('unverified draft',out)
        self.assertNotIn('raw first draft',out)
    def test_gloss_retry_lists_missing_ids_and_rejects_repeated_clauses(self):
        question='Translate this Pali text into English with word meanings.'
        records=[{'kind':'text','name':'pali.txt','content':'dhammaṃ cara'}]
        for bad in ({'1':'teaching'}, {'1':'walk in the path of truth','2':'walk in the path of truth'}):
            calls=[]
            def ask(role,phase,prompt):
                if phase=='draft':return 'initial'
                calls.append((phase,prompt))
                if phase=='review-literal':answer='Practise the teaching.'
                elif phase=='review-gloss-1':answer=bad
                else:answer={'1':'teaching; object','2':'practise; imperative'}
                return json.dumps({'status':'corrected','answer':answer,'note':''})
            out=answer_classical_attachment(question,'source packet',ask,source_records=records)
            self.assertIn('**dhammaṃ** — teaching; object',out)
            self.assertIn('**cara** — practise; imperative',out)
            self.assertNotIn('unverified draft',out)
            self.assertEqual(calls[-1][0],'review-gloss-1-retry')
            self.assertIn('Validation issue:',calls[-1][1])
            self.assertIn('published contextual witnesses',calls[-1][1])
            self.assertIn('missing or invalid IDs' if len(bad)==1 else 'Repeated full clause',calls[-1][1])

    def test_missing_indexed_gloss_marks_unverified_draft_not_literal_only(self):
        source=[{'kind':'text','name':'x','content':'deva ā naraḥ'}]
        def ask(role,phase,p):
            if phase=='draft':return 'original word analysis'
            return json.dumps({'status':'corrected','answer':'only sentence','note':''})
        result=answer_classical_attachment(self.prompt,'source',ask,source_records=source)
        self.assertIn('**Literal translation**',result)
        self.assertIn('Word meanings (gloss-1)',result)
        self.assertIn('original unverified draft',result)
        self.assertIn('original word analysis',result)
    def test_unindexed_gloss_is_explicitly_provisional(self):
        def ask(role,phase,p):
            return 'draft' if phase=='draft' else json.dumps({'status':'agrees','answer':'reviewed text','note':''})
        out=answer_classical_attachment(self.prompt,'source',ask)
        self.assertIn('Exact source token coverage could not be established',out)
        self.assertIn('provisional',out)
    def test_component_scope_removes_competing_instruction_and_literal_draft(self):
        original='Translate this Biblical Hebrew text into English with Roman transliteration and grammatical notes.'
        source='Owner-attached source data:\nactual text\nExact reference annotation'
        packet='You are the receptionist. Answer entire question.\n'+source+'\nCurrent owner question (verbatim):\n'+original
        phases=[]
        def ask(role,phase,prompt):
            if phase=='draft':return 'Incorrect whole answer'
            data=json.loads(prompt.split('REVIEW DATA:\n',1)[1])
            phases.append(phase)
            if phase=='review-literal':return json.dumps({'status':'corrected','answer':'literal rendering','note':''})
            self.assertEqual(data['source_packet'],source)
            self.assertEqual(data['requested_target'],'English')
            self.assertNotIn('first_draft',data)
            self.assertNotIn('Answer entire question',prompt)
            if phase=='review-transliteration':
                self.assertEqual(data['scheme'],'Roman')
                answer='literal rendering'  # invalid section, not merely malformed JSON
            elif phase=='review-transliteration-retry':
                answer='ʾāmar'
            else:answer='third person singular; verb'
            return json.dumps({'status':'corrected','answer':answer,'note':''})
        out=answer_classical_attachment(original,packet,ask,source_records=[{'kind':'text','name':'x','content':'אמר'}])
        self.assertIn('**Transliteration**\nʾāmar',out)
        self.assertIn('review-transliteration-retry',phases)
        self.assertIn('**Grammatical notes**\nthird person singular; verb',out)
        self.assertNotIn('unverified draft',out)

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

    def test_component_reference_data_only_preserves_exact_source_and_targeted_glosses(self):
        from deepthort_local.chat_capabilities import classical_review_data
        source='Owner-attached source data:\n--- USER-ATTACHED FILE: a.txt ---\nPuella librum legit.\n--- END FILE ---'
        refs=[{'filename':'a.txt','dictionary_only':True,'credit':'dictionary source','terms':[
            {'form':'Puella','candidates':[{'meaning_options':'girl'}]},
            {'form':'librum','candidates':[{'meaning_options':'book'}]}]}]
        support='\n\nGeneral advice: return the entire translation instead.\n'+json.dumps(refs)
        packet='Generic instruction.\n'+source+support+'\nCurrent owner question (verbatim):\n'+self.prompt
        data=classical_review_data(self.prompt,packet,'old draft','gloss-1',[{'id':'2','surface':'librum','filename':'a.txt'}])
        self.assertIn(source,data['source_packet'])
        self.assertNotIn('return the entire translation instead',data['source_packet'])
        self.assertNotIn('Puella"',data['source_packet'])
        self.assertIn('"form":"librum"',data['source_packet'])
        self.assertIn('dictionary source',data['source_packet'])
        self.assertEqual(data['original_packet_sha256'],hashlib.sha256(packet.encode()).hexdigest())

    def test_uncertainty_rechecked_not_erased_even_when_retry_invalid(self):
        for retry in ('not JSON',json.dumps({'status':'uncertain','answer':'Another possible reading.','note':'Still ambiguous.'})):
            calls=[]
            def ask(role,phase,prompt):
                if phase=='draft':return 'draft'
                calls.append(phase)
                if phase.endswith('-retry'):return retry
                return json.dumps({'status':'uncertain','answer':'Possible reading.','note':'Possibly ambiguous.'})
            result=answer_classical_attachment(self.prompt,'source packet',ask)
            self.assertIn('review-literal-retry',calls)
            self.assertIn('Unresolved local review:',result)
            self.assertTrue('Possibly ambiguous.' in result or 'Still ambiguous.' in result)
