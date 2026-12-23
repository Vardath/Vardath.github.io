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

    def test_video_review_scopes_outline_and_scene_without_waiving_requirements(self):
        with tempfile.TemporaryDirectory() as t:
            c=ReasoningCouncil(Path(t)/'c.sqlite')
            args=dict(original='Create a 30 second video finding a brass lantern then crossing a river.',
                      project=t,session='video',kind='plan')
            m=Model(['{"verdict":"ACCEPT","reason":"Both requested events appear in order."}','{"verdict":"REJECT","reason":"Second scene omits the river."}'])
            self.assertTrue(inspect_proposal(c,m,focus='Video production outline',
                proposal='30 seconds: lantern, then river.',**args)['accepted'])
            self.assertFalse(inspect_proposal(c,m,focus='Video scene 2 narration and imagery',
                proposal='Narrator finds a lamp.',**args)['accepted'])
            self.assertIn('Reject actual contradictions or omitted outline-level events',m.prompts[0])
            self.assertIn('Do not require later-stage products',m.prompts[0])
            self.assertIn('Reject a concrete mismatch',m.prompts[1])
            self.assertIn('Acquisition and final audiovisual validation remain required',m.prompts[1])
            self.assertIn(args['original'],m.prompts[1])
            from deepthort_local.chat_action_router import typed_generation_schema
            import json
            schema=json.loads(typed_generation_schema([{'role':'user','content':m.prompts[0]}]))
            self.assertEqual(schema['properties']['verdict']['enum'],['ACCEPT','REJECT'])
            self.assertFalse(schema['additionalProperties'])
            self.assertFalse(inspect_proposal(c,Model(['ACCEPT']),focus='Video production outline',
                proposal='Another outline without a reason.',**args)['accepted'])
            other=Model(['REJECT\nUnrelated project.'])
            inspect_proposal(c,other,focus='World map',proposal='A railway map',**args)
            self.assertNotIn('VIDEO STAGE CONTRACT',other.prompts[0])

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

    def test_small_complete_app_review_uses_whole_source_and_strict_native_schema(self):
        from deepthort_local.chat_action_router import typed_generation_schema
        import json
        with tempfile.TemporaryDirectory() as t:
            c=ReasoningCouncil(Path(t)/'c.sqlite')
            model=Model(['{"verdict":"ACCEPT","reason":"Controls match actual callbacks."}'])
            proposal='x'*2300+'end control'
            result=inspect_proposal(c,model,original='Build a media player',project=t,session='whole',
                focus='Complete app',proposal=proposal,kind='code',whole_small_source=True)
            self.assertTrue(result['accepted']);self.assertEqual(len(model.prompts),1)
            self.assertIn(proposal,model.prompts[0])
            schema=json.loads(typed_generation_schema([{'role':'user','content':model.prompts[0]}]))
            self.assertEqual(schema['properties']['verdict']['enum'],['ACCEPT','REJECT'])
            self.assertFalse(schema['additionalProperties'])
            with self.assertRaises(PlanError):
                inspect_proposal(c,model,original='Build app',project=t,session='large',focus='Complete app',
                    proposal='x'*4001,kind='code',whole_small_source=True)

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

    def test_desktop_review_preserves_fitted_memory_when_peer_advice_is_available(self):
        import ast
        from unittest.mock import Mock,patch
        from types import SimpleNamespace
        # Execute the exact desktop method without importing Qt or starting
        # native models. CI's existing AST scope check isolates this method.
        path=Path(__file__).resolve().parents[1]/'desktop_app.py'
        tree=ast.parse(path.read_text(encoding='utf-8'))
        cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='DeepThorTDesktop')
        method=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='_sentinel_alignment')
        namespace={'STATE':Path('.'),'record':Mock()}
        exec(compile(ast.Module(body=[method],type_ignores=[]),str(path),'exec'),namespace)
        run=namespace['_sentinel_alignment']
        review={'accepted':True,'reason':'Accepted','original_sha':'o',
                'evidence_sha':'e','proposal_sha':'p'}
        app=SimpleNamespace(_planning_council_client=lambda:None,client=Mock(),
            memory_observer=Mock(),jobs=Mock())
        app.jobs.path='jobs.sqlite3'
        args=dict(original='Preserve ownership',project='p',session='use',focus='owner',
                  proposal='Check owner',kind='plan',memory_job={'id':1,'chat_id':'c'})
        with patch('deepthort_local.reasoning_council.ReasoningCouncil'), \
             patch('deepthort_local.specification_guard.inspect_proposal',return_value=review) as inspect, \
             patch('deepthort_local.workflow_attention.advice',
                   side_effect=lambda *a,budget,**kw:'x'*budget) as live:
            for memory,expected_room in [('m'*400,200),('m'*550,0),('',500)]:
                live.reset_mock()
                app.memory_observer.advice.return_value=''
                run(app,**args,memory_override=memory)
                sent=inspect.call_args.kwargs['memory']
                self.assertTrue(sent.startswith(memory))
                self.assertLessEqual(len(sent),600)
                if expected_room:
                    self.assertEqual(live.call_args.kwargs['budget'],expected_room)
                    self.assertEqual(len(sent),len(memory)+expected_room)
                else:
                    live.assert_not_called()
                    self.assertEqual(sent,memory)

if __name__=='__main__':
    unittest.main()
