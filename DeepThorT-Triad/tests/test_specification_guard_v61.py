import tempfile
import unittest
from pathlib import Path
from deepthort_local.reasoning_council import ReasoningCouncil
from deepthort_local.specification_guard import inspect_proposal,review_source
from deepthort_local.agent_plan import PlanError

class Model:
    def __init__(self,answers):self.answers=iter(answers);self.prompts=[]
    def chat(self,session,prompt,max_tokens):
        self.prompts.append(prompt)
        return next(self.answers)

class SpecificationGuardTests(unittest.TestCase):
    def test_domain_substitution_and_legitimate_infrastructure(self):
        with tempfile.TemporaryDirectory() as t:
            c=ReasoningCouncil(Path(t)/'c.sqlite')
            original='Build a space game with sectors and space stations.'
            args=dict(original=original,project=t,session='game',focus='World map')
            m=Model(['REJECT\nRailway game changes the requested domain.'])
            result=inspect_proposal(c,m,proposal='Design railway routes and train stations',**args)
            self.assertFalse(result['accepted'])
            self.assertIn(original,m.prompts[0])
            self.assertIn('railway routes',m.prompts[0])
            m2=Model(['ACCEPT\nSpace station docking fits the requested game.'])
            result=inspect_proposal(c,m2,proposal='Implement docking at space stations',**args)
            self.assertTrue(result['accepted'])
            self.assertFalse(result['verified'])
            cached=Model([])
            self.assertEqual(result,inspect_proposal(c,cached,proposal='Implement docking at space stations',**args))
            self.assertEqual(cached.prompts,[])

    def test_long_original_root_and_relevant_requirement(self):
        original='Create a space strategy game.\n'+('economic rule\n'*400)+'Alien diplomacy and docking.'
        text=review_source(original,'docking','Alien diplomacy and docking.')
        self.assertIn('Create a space strategy game.',text)
        self.assertIn('Alien diplomacy and docking.',text)
        with self.assertRaises(PlanError):
            review_source(original,'docking','Invented requirement')

    def test_large_proposal_reviews_every_portion_beyond_old_ceiling(self):
        from deepthort_local.specification_guard import MAX_PROPOSAL_CHARS
        from deepthort_local.reasoning_council import sha
        class Audit:
            def __init__(self):self.prompts=[]
            def _run(self,client,**kw):
                self.prompts.append(kw['prompt'])
                return '{"verdict":"ACCEPT","reason":"Visible source aligns."}'
        proposal='value = 1\n'*29000+'last_value = 42'
        self.assertGreater(len(proposal),280000)
        council=Audit()
        result=inspect_proposal(council,None,original='Implement values',project='.',
            session='large',focus='Value definitions',proposal=proposal,kind='code')
        self.assertTrue(result['accepted'])
        self.assertFalse(result['verified'])
        self.assertEqual(result['proposal_sha'],sha(proposal))
        self.assertEqual(len(council.prompts),(len(proposal)+MAX_PROPOSAL_CHARS-1)//MAX_PROPOSAL_CHARS)
        self.assertIn('last_value = 42',council.prompts[-1])

    def test_every_proposal_chunk_and_ambiguous_rejection(self):
        with tempfile.TemporaryDirectory() as t:
            c=ReasoningCouncil(Path(t)/'c.sqlite')
            m=Model(['ACCEPT\nVisible portion aligns.','Possibly acceptable'])
            result=inspect_proposal(c,m,original='Build a space game',project=t,session='code',
                focus='Game logic',proposal='a'*2200+'railway logic',kind='code')
            self.assertFalse(result['accepted'])
            self.assertEqual(len(m.prompts),2)
            self.assertIn('railway logic',m.prompts[1])

    def test_memory_use_hook_requires_actual_included_memory_and_valid_review(self):
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as t:
            c=ReasoningCouncil(Path(t)/'c.sqlite')
            callback=Mock()
            args=dict(original='Preserve ownership',project=t,session='use',focus='owner',
                      proposal='Check owner',memory_use=callback)
            result=inspect_proposal(c,Model(['ACCEPT\nOwnership check is appropriate.']),**args)
            self.assertTrue(result['accepted'])
            callback.assert_not_called()
            result=inspect_proposal(c,Model(['ACCEPT\nPrevious owner failure motivated the check.']),memory='Historical owner failure.',**args)
            self.assertTrue(result['accepted'])
            callback.assert_called_once()
            self.assertEqual(callback.call_args.args[0],'Historical owner failure.')
            callback.reset_mock()
            inspect_proposal(c,Model(['Possibly acceptable']),memory='Different historical failure.',**args)
            callback.assert_not_called()

if __name__=='__main__':
    unittest.main()
