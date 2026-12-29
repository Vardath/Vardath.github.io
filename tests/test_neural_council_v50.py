import tempfile
import unittest
from pathlib import Path
from deepthort_local.reasoning_council import ReasoningCouncil,limited_guidance

class NeuralCouncil(unittest.TestCase):
    def test_two_neural_roles_persist_and_reuse_without_model_replay(self):
        class Model:
            def __init__(self):self.calls=[]
            def chat(self,session,prompt,*,max_tokens):
                self.calls.append((session,prompt,max_tokens))
                return ('JANUS: compare two XML approaches' if 'JANUS /' in prompt
                        else 'SENTINEL: reference not independently verified')
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);model=Model();store=ReasoningCouncil(root/'state.sqlite3')
            kwargs=dict(session='task',original='Create a desktop inventory app',project=root,
                        gaps=['XML schema compatibility'],saved_steps=[],source_section='use the source schema',
                        inspected_evidence='XML schema verified: sha abc')
            first=store.deliberate(model,**kwargs)
            self.assertEqual(len(model.calls),2)
            self.assertFalse(first['verified'])
            self.assertIn('JANUS',limited_guidance(first))
            second=ReasoningCouncil(root/'state.sqlite3').deliberate(model,**kwargs)
            self.assertEqual(first,second)
            self.assertEqual(len(model.calls),2)
            changed=store.deliberate(model,**dict(kwargs,source_section='different source'))
            self.assertNotEqual(changed['evidence_sha'],first['evidence_sha'])
            self.assertEqual(len(model.calls),4)

    def test_changed_review_prompt_gets_fresh_independent_verdict(self):
        class Model:
            def __init__(self):
                self.calls=[]
            def chat_as(self,role,session,prompt,max_tokens):
                self.calls.append((role,session,prompt))
                return 'ACCEPT' if prompt=='first proposal' else 'REJECT'
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'council.sqlite3'
            model=Model()
            store=ReasoningCouncil(path)
            args=dict(role='SENTINEL_SPEC_0',session='task',evidence_sha='same evidence identity')
            self.assertEqual(store._run(model,prompt='first proposal',**args),'ACCEPT')
            self.assertEqual(store._run(model,prompt='changed proposal',**args),'REJECT')
            self.assertEqual([call[0] for call in model.calls],['sentinel','sentinel'])
            self.assertNotEqual(model.calls[0][1],model.calls[1][1])
            reopened=ReasoningCouncil(path)
            self.assertEqual(reopened._run(model,prompt='first proposal',**args),'ACCEPT')
            self.assertEqual(reopened._run(model,prompt='changed proposal',**args),'REJECT')
            self.assertEqual(len(model.calls),2)

    def test_council_identity_includes_evidence_beyond_preview(self):
        class Model:
            def __init__(self):
                self.calls=[]
            def chat(self,session,prompt,max_tokens):
                self.calls.append(session)
                return 'Advisory finding only'
        with tempfile.TemporaryDirectory() as td:
            model=Model()
            store=ReasoningCouncil(Path(td)/'council.sqlite3')
            original='Inspect XML source before planning'
            args=dict(session='task',original=original,project=td,
                      gaps=['XML source'],saved_steps=[],source_section=original,
                      inspected_evidence='x'*1900+'old digest')
            first=store.deliberate(model,**args)
            second=store.deliberate(model,**dict(args,inspected_evidence='x'*1900+'new digest'))
            self.assertNotEqual(first['evidence_sha'],second['evidence_sha'])
            self.assertEqual(len(model.calls),4)
            self.assertFalse(second['verified'])
