import json
import unittest
from hashlib import sha256
from unittest.mock import patch
from deepthort_local.book_translation import _review_specialist_draft, _check_names
from deepthort_local import book_translation as bt

SOURCE='Nora keeps four green bottles.'
RAW={'draft':'Nora maintient quatre bouteilles rouges.','pair':'en-fr','archive_sha256':'f'*64}
FIXED='Nora garde quatre bouteilles vertes.'

class Client:
    def __init__(self, replies):
        self.replies=iter(replies)
        self.calls=[]
        self.cache={}
    def chat(self, tag, prompt, **kw):
        self.calls.append((tag,prompt,kw))
        answer=next(self.replies)
        self.cache[(tag,prompt)]=answer
        return answer
    def completed_exchange(self, tag, prompt):
        return self.cache.get((tag,prompt))

def answer(draft,status='draft',note=''):
    return json.dumps({'status':status,'draft':draft,'note':note})

class PosteditTests(unittest.TestCase):
    def test_context_admission_retries_with_source_bound_compact_evidence(self):
        class Capped:
            def __init__(self):self.calls=[]
            def chat(self,tag,prompt,**kwargs):
                self.calls.append((tag,prompt,kwargs))
                if len(self.calls)==1:
                    raise ValueError('Active input fills native context; use indexed planning')
                return answer('KEEP_A')
        c=Capped()
        source='ထီးကို ယူလာပါ။'
        evidence='Long irrelevant dictionary observations. '*400
        data=json.dumps({'target':'English','source':source,'machine_draft':'Bring the umbrella.',
            'independent_draft':'Bring the parasol.','parent_source':'မိုးရွာနေသည်။ '+source},ensure_ascii=False)
        packet=bt.TRANSLATION_PREFIX+'Keep all facts, names, and negation. '+evidence+'TRANSLATION INPUT:\n'+data
        self.assertEqual(bt._review_request(c,None,'review',packet,max_tokens=320,cancelled=lambda:False,
            source=source,receipt={'source_language':'my'},language='English',optional_evidence=(evidence,)),answer('KEEP_A'))
        self.assertEqual(len(c.calls),2)
        tag,compact,kw=c.calls[-1]
        self.assertTrue(tag.endswith('-compact-evidence'))
        self.assertEqual(compact.split('\nTRANSLATION INPUT:\n',1)[1],data)
        self.assertIn('Keep all facts, names, and negation.',compact)
        self.assertIn('umbrella',compact.split('TRANSLATION INPUT:',1)[0])
        self.assertNotIn(evidence,compact)
        self.assertEqual(kw['triad_role'],'receptionist')
        self.assertLess(len(compact),len(packet))
        class Broken:
            def chat(self,*args,**kw):raise ValueError('Model data corruption')
        with self.assertRaisesRegex(ValueError,'Model data corruption'):
            bt._review_request(Broken(),None,'review',packet,max_tokens=320,cancelled=lambda:False,
                source=source,receipt={'source_language':'my'},language='English',optional_evidence=(evidence,))

    def test_review_and_resume_preserve_raw(self):
        client=Client(['{"names":["Nora"]}',answer(FIXED,note='green bottles; keeps'),answer(FIXED,note='green bottles; keeps')])
        before=dict(RAW)
        for _ in range(2):
            status,draft,note=_review_specialist_draft(client,'s','French',SOURCE,RAW,lambda:False)
            self.assertEqual((status,draft),('draft',FIXED))
            self.assertIn(sha256(RAW['draft'].encode()).hexdigest(),note)
            self.assertIn(RAW['archive_sha256'],note)
            self.assertIn('not human-verified',note)
        self.assertEqual(RAW,before)
        self.assertEqual(len(client.calls),3)
        self.assertNotIn(RAW['draft'],client.calls[1][1])
        self.assertIn(RAW['draft'],client.calls[2][1])
    def test_name_failure_feedback_then_repair(self):
        client=Client(['{"names":["Nora"]}',answer(FIXED,note='green bottles; keeps'),answer('Elle garde quatre bouteilles vertes.'),answer(FIXED,note='green bottles; keeps')])
        result=_review_specialist_draft(client,'s','French',SOURCE,RAW,lambda:False)
        self.assertEqual(result[:2],('draft',FIXED))
        self.assertIn('changed an identified proper name',client.calls[-1][1])
    def test_double_failure_discloses_raw(self):
        client=Client(['{"names":["Nora"]}',answer(FIXED,note='green bottles; keeps'),'invalid',answer('Elle garde quatre bouteilles vertes.')])
        status,draft,note=_review_specialist_draft(client,'s','French',SOURCE,RAW,lambda:False)
        self.assertEqual((status,draft),('uncertain',RAW['draft']))
        self.assertIn('uncorrected specialist draft',note)
    def test_unvalidated_names_uncertain(self):
        client=Client(['{"names":["invented"]}',answer(FIXED,note='green bottles; keeps'),answer(FIXED,note='green bottles; keeps'),answer(FIXED,note='green bottles; keeps')])
        self.assertEqual(_review_specialist_draft(client,'s','French',SOURCE,RAW,lambda:False)[0],'uncertain')
    def test_sentence_omission_retries(self):
        source=SOURCE+' The door is shut.'
        correct=FIXED+' La porte est fermée.'
        client=Client(['{"names":["Nora"]}',answer(FIXED,note='green bottles; keeps'),answer(correct,note='green bottles; shut door'),answer(FIXED,note='green bottles; keeps'),answer(correct,note='green bottles; shut door')])
        result=_review_specialist_draft(client,'sentences','French',source,RAW,lambda:False)
        self.assertEqual(result[:2],('draft',correct))
        self.assertIn('preserve all 2 source sentences',client.calls[-1][1])
    def test_aligned_sentence_native_calls_and_resume(self):
        source='Nora keeps four green bottles. The door is shut.'
        raw=dict(RAW,draft=RAW['draft']+' La porte est ouverte.')
        correct=FIXED+' La porte est fermée.'
        client=Client(['{"names":["Nora"]}',answer(correct,note='green bottles; shut door'),answer(FIXED,note='green bottles; keeps'),answer('La porte est fermée.',note='shut door')])
        for _ in range(2):
            status,draft,note=_review_specialist_draft(client,'aligned','French',source,raw,lambda:False)
            self.assertEqual((status,draft),('draft',correct))
        self.assertEqual(len(client.calls),4)
        for i,(_,prompt,_) in enumerate(client.calls[2:]):
            packet=json.loads(prompt.split('TRANSLATION INPUT:\n')[1])
            self.assertEqual(packet['parent_source'],source)
            self.assertEqual(packet['sentence_index'],i)
            self.assertEqual(packet['source'],bt._aligned_sentences(source)[i])
            self.assertEqual(packet['machine_draft'],bt._aligned_sentences(raw['draft'])[i])
    def test_aligned_failed_sentence_not_silently_approved(self):
        source='Nora keeps four green bottles. The door is shut.'
        raw=dict(RAW,draft=RAW['draft']+' La porte est ouverte.')
        correct=FIXED+' La porte est fermée.'
        client=Client(['{"names":["Nora"]}',answer(correct,note='green bottles; shut door'),answer(FIXED,note='green bottles; keeps'),'invalid','invalid'])
        status,draft,note=_review_specialist_draft(client,'aligned','French',source,raw,lambda:False)
        self.assertEqual(status,'uncertain')
        self.assertIn('Sentence 2 could not be reviewed',note)
        self.assertTrue(draft.endswith('La porte est ouverte.'))
    def test_false_name_uncertainty_requires_independent_source_grammar(self):
        source='Schließe die Tür.'
        raw={'draft':'Close the door.','pair':'de-en','archive_sha256':'f'*64}
        doubtful=answer(raw['draft'],'uncertain','Schließe and Tür may be names.')
        for independent_review,expected in [
            (answer(raw['draft'],note='Schließe = ordinary imperative : Close\nTür = ordinary noun : door'),'draft'),
            (answer(raw['draft'],note='Both are definitely ordinary words.'),'uncertain'),
            (answer(raw['draft'],'uncertain','Name remains unresolved.'),'uncertain'),
            (answer('Open the door.',note='Schließe = ordinary imperative : Open\nTür = ordinary noun : door'),'uncertain')
        ]:
            client=Client(['{"names":["Schließe","Tür"]}',answer(raw['draft']),doubtful,doubtful,independent_review])
            with self.subTest(expected=expected):
                result=_review_specialist_draft(client,'slot','English',source,raw,lambda:False)
                self.assertEqual(result[:2],(expected,raw['draft']))
    def test_cancel(self):
        client=Client([])
        with self.assertRaises(InterruptedError):
            _review_specialist_draft(client,'s','French',SOURCE,RAW,lambda:True)
        self.assertFalse(client.calls)
    def test_name_count(self):
        for draft in ('Nora Nora', 'Norabelle', 'nora'):
            with self.subTest(draft=draft),self.assertRaises(ValueError):
                _check_names(SOURCE,draft,['Nora'])

    def test_unapplied_machine_error_note_requires_retry(self):
        self.assertTrue(bt._review_note_conflicts_with_unchanged_machine("The machine translation uses the wrong word, which is incorrect."))
        self.assertFalse(bt._review_note_conflicts_with_unchanged_machine("The machine translation is accurate. The independent draft is incorrect."))
        client=Client(['{"names":["Nora"]}',answer(FIXED),answer(RAW['draft'],note='The machine translation is incorrect.'),answer(FIXED,note='green bottles')])
        result=_review_specialist_draft(client,'contradictory','French',SOURCE,RAW,lambda:False)
        self.assertEqual(result[:2],('draft',FIXED))
        self.assertIn('draft is unchanged',client.calls[-1][1])
