"""Regression for 2026-11-21 15:57 diagnostics: four attempts are insufficient.

Use scripted local-model replies only. A passing test proves planner control
flow, not real ONNX model intelligence or that the Xenon PE mod runs in X4.
"""
import inspect
import json
import tempfile
import unittest
from pathlib import Path

from deepthort_local.agent_plan import (
    MAX_PLAN_ATTEMPTS, PlanError, build_plan_prompt, generate_model_plan,
)
from test_model_planning_v13 import ScriptedLocalModel, files
from test_x4_plan_guard import REQUEST, VALID


class PlanningAttemptsV15(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.project = Path(self.temp.name)

    def run_plan(self, model, *, rounds=None, stage=None):
        kwargs = {'stage': stage} if stage else {}
        if rounds is not None:
            kwargs['max_rounds'] = rounds
        return generate_model_plan(
            model, 'forty-pass-test', REQUEST, self.project,
            build_plan_prompt(REQUEST), **kwargs,
        )

    def test_default_allows_forty_failures_and_reports_correct_count(self):
        self.assertEqual(MAX_PLAN_ATTEMPTS, 40)
        model = ScriptedLocalModel(['not-json'] * MAX_PLAN_ATTEMPTS)
        stages = []
        with self.assertRaisesRegex(PlanError, 'after 40 attempts'):
            self.run_plan(model, stage=stages.append)
        self.assertEqual(len(model.prompts), 40)
        self.assertIn('pass 40/40', stages[-1])
        self.assertTrue(all(REQUEST in prompt for prompt in model.prompts))
        self.assertTrue(all(len(prompt) <= 7500 for prompt in model.prompts))
        self.assertTrue(any('repeats an earlier rejected' in s for s in stages))

    def test_success_on_first_pass_stops_without_extras(self):
        model = ScriptedLocalModel([files(VALID)])
        _, steps = self.run_plan(model)
        self.assertEqual(steps, VALID)
        self.assertEqual(len(model.prompts), 1)

    def test_success_on_late_pass_stops_before_forty(self):
        model = ScriptedLocalModel(['not-json'] * 16 + [files(VALID)])
        stages = []
        result, steps = self.run_plan(model, stage=stages.append)
        self.assertEqual(json.loads(result)['files'], VALID)
        self.assertEqual(steps, VALID)
        self.assertEqual(len(model.prompts), 17)
        self.assertIn('pass 17/40', stages[-1])

    def test_oversized_candidate_does_not_poison_future_revisions(self):
        junk = [
            {'path': f'docs/unrelated_{i:02d}.txt',
             'description': 'Unrelated example candidate that cannot repair PE XML'}
            for i in range(20)
        ]
        model = ScriptedLocalModel([
            files(VALID[:6]), files(junk), files(VALID[6:]),
        ])
        result, steps = self.run_plan(model, rounds=3)
        self.assertEqual(json.loads(result)['files'], VALID)
        self.assertEqual(steps, VALID)
        self.assertEqual(len(model.prompts), 3)

    def test_overflow_handoff_preserves_every_candidate_across_restart(self):
        from deepthort_local.agent_plan import IndexedPlanRequired
        from deepthort_local.plan_continuation import PlanContinuation
        original='Build a modular Python application with thirty separate components.'
        prompt=build_plan_prompt(original)
        candidates=[{'path':f'component_{i:02d}.py','description':f'Implement component {i}'} for i in range(30)]
        store=PlanContinuation(self.project/'state')
        checked=[]
        kwargs=dict(allow_indexed=True,continuation=store,reviewer=lambda items:checked.extend(items))
        model=ScriptedLocalModel([files(candidates)])
        with self.assertRaises(IndexedPlanRequired) as handoff:
            generate_model_plan(model,'overflow',original,self.project,prompt,**kwargs)
        self.assertEqual(list(handoff.exception.steps),candidates)
        self.assertEqual(checked,candidates)
        self.assertEqual(store.load(self.project,original,'',context=prompt),candidates)
        self.assertEqual(store.load(self.project,original+' Changed.','',context=prompt),[])
        restarted=ScriptedLocalModel([])
        with self.assertRaises(IndexedPlanRequired) as resumed:
            generate_model_plan(restarted,'overflow',original,self.project,prompt,**kwargs)
        self.assertEqual(list(resumed.exception.steps),candidates)
        self.assertEqual(restarted.prompts,[])

    def test_oversized_context_can_request_indexed_route_without_inference(self):
        from deepthort_local.agent_plan import IndexedPlanRequired
        model=ScriptedLocalModel([])
        with self.assertRaises(IndexedPlanRequired) as handoff:
            generate_model_plan(model,'context','Original specification',self.project,
                'x'*7501,allow_indexed=True)
        self.assertEqual(handoff.exception.steps,())
        self.assertEqual(model.prompts,[])

    def test_revision_context_overflow_hands_off_partial_candidates(self):
        from deepthort_local.agent_plan import IndexedPlanRequired
        from deepthort_local.plan_continuation import PlanContinuation
        store=PlanContinuation(self.project/'state')
        # A compact initial request fits; the mandatory original plus
        # correction instructions and validator findings do not.
        prompt=REQUEST
        model=ScriptedLocalModel([files(VALID[:1])])
        checked=[]
        with self.assertRaises(IndexedPlanRequired) as handoff:
            generate_model_plan(model,'correction-overflow',REQUEST,self.project,prompt,
                max_chars=len(prompt)+100,allow_indexed=True,continuation=store,
                reviewer=lambda items:checked.extend(items))
        self.assertEqual(list(handoff.exception.steps),VALID[:1])
        self.assertEqual(store.load(self.project,REQUEST,'',context=prompt),VALID[:1])
        self.assertEqual(checked,VALID[:1])
        self.assertEqual(model.prompts,[prompt])

    def test_revision_context_overflow_respects_disabled_indexed_route(self):
        from deepthort_local.agent_plan import RevisionContextTooLarge
        model=ScriptedLocalModel(['not-json'])
        with self.assertRaisesRegex(RevisionContextTooLarge,'no specification was truncated'):
            generate_model_plan(model,'no-handoff',REQUEST,self.project,REQUEST,
                max_chars=len(REQUEST)+100,allow_indexed=False)
        self.assertEqual(model.prompts,[REQUEST])

    def test_revision_context_overflow_can_transfer_empty_candidate_set(self):
        from deepthort_local.agent_plan import IndexedPlanRequired
        model=ScriptedLocalModel(['not-json'])
        with self.assertRaises(IndexedPlanRequired) as handoff:
            generate_model_plan(model,'empty-handoff',REQUEST,self.project,REQUEST,
                max_chars=len(REQUEST)+100,allow_indexed=True)
        self.assertEqual(handoff.exception.steps,())
        self.assertEqual(model.prompts,[REQUEST])

    def test_ordinary_planner_uses_granite_after_stall_and_adapts_output(self):
        class RoleModel(ScriptedLocalModel):
            def __init__(self, replies):
                super().__init__(replies)
                self.calls=[]
            def chat(self, session, prompt, **kwargs):
                self.calls.append(('janus',session,kwargs['max_tokens']))
                return super().chat(session,prompt,**kwargs)
            def chat_as(self, role, session, prompt, **kwargs):
                self.calls.append((role,session,kwargs['max_tokens']))
                return super().chat(session,prompt,**kwargs)
        model=RoleModel(['bad json','bad json',files(VALID)])
        reviewed=[]
        result,steps=generate_model_plan(model,'roles',REQUEST,self.project,
            build_plan_prompt(REQUEST),max_rounds=3,reviewer=lambda items:reviewed.extend(items))
        self.assertEqual(steps,VALID)
        self.assertEqual(reviewed,VALID)
        self.assertEqual([call[0] for call in model.calls],['janus','janus','implementation'])
        self.assertEqual([call[2] for call in model.calls],[1024,2048,4096])
        self.assertTrue(model.calls[2][1].endswith('-granite'))
        self.assertTrue(all(REQUEST in p for p in model.prompts))

    def test_ordinary_planner_resets_stall_on_closed_requirement(self):
        class RoleModel(ScriptedLocalModel):
            def __init__(self,replies):
                super().__init__(replies)
                self.alternates=[]
            def chat_as(self,role,session,prompt,**kwargs):
                self.alternates.append(role)
                return super().chat(session,prompt,**kwargs)
        model=RoleModel(['bad json',files(VALID[:1]),files(VALID[1:])])
        _,steps=self.run_plan(model,rounds=3)
        self.assertEqual(steps,VALID)
        self.assertEqual(model.alternates,[])

    def test_desktop_uses_same_forty_attempt_budget(self):
        import desktop_app
        source = inspect.getsource(desktop_app.DeepThorTDesktop._execute_conversation)
        self.assertIn('max_rounds=MAX_PLAN_ATTEMPTS', source)
        self.assertEqual(desktop_app.MAX_PLAN_ATTEMPTS, 40)


if __name__ == '__main__':
    unittest.main()
