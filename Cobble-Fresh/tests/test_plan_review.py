from unittest import TestCase
from cobble.plan_review import missing, verify_or_revise

TASKS={'setup':('report','data.csv',()),'export':('video','scene.json',('setup',))}
REQUIRED=('export',)

class PlanReview(TestCase):
    def test_incomplete_plan_is_repaired_only_with_required_dependency(self):
        logs=[]
        class Planner:
            def answer(self,frames,question,**settings):
                self.called=question
                return '["setup","export"]'
        planner=Planner()
        accepted=verify_or_revise(TASKS,REQUIRED,('export',),planner,progress=logs.append)
        self.assertEqual(tuple(accepted),('setup','export'))
        self.assertIn('Dependency of export missing: setup',planner.called)
        self.assertIn('Plan 1 rejected',logs[0])
        self.assertIn('Plan 2 checked',logs[-1])

    def test_five_failed_checks_never_dispatch_or_expand_scope(self):
        logs=[]
        class Planner:
            def answer(self,*a,**k):
                return '["unknown"]'
        with self.assertRaisesRegex(ValueError,'Five plan checks failed'):
            verify_or_revise(TASKS,REQUIRED,('setup',),Planner(),progress=logs.append)
        self.assertEqual(len([line for line in logs if 'rejected:' in line]),5)
        self.assertFalse(any('checked:' in line for line in logs))
        self.assertIn('not approved',missing(('outside',),TASKS,REQUIRED))

    def test_checked_dependency_order_helps_the_model_and_fenced_json_stays_data_only(self):
        import json
        from cobble.plan_review import required_order
        self.assertEqual(required_order(TASKS,REQUIRED),('setup','export'))
        class Planner:
            def answer(self,frames,text,**settings):
                self.test_input=text
                return '```json\n'+json.dumps(['setup','export'])+'\n```'
        planner=Planner()
        result=verify_or_revise(TASKS,REQUIRED,('export',),planner)
        self.assertEqual(tuple(result),('setup','export'))
        self.assertIn('["setup", "export"]',planner.test_input)

    def test_last_error_explains_invalid_model_result_and_retries_change_method(self):
        prompts=[]
        class Planner:
            def answer(self,frames,question,**kwargs):
                prompts.append(question)
                return 'not a JSON plan'
        with self.assertRaisesRegex(ValueError,'Last: The planning model did not return a valid JSON task list'):
            verify_or_revise(TASKS,REQUIRED,('setup',),Planner())
        self.assertEqual(len(prompts),4)
        self.assertEqual(len(set(prompts)),4)
        self.assertIn('Reconstruct the minimum plan',prompts[1])
        self.assertIn('missing prerequisites',prompts[2])

    def test_optional_tasks_cannot_be_inserted_and_dependencies_control_order(self):
        tasks={**TASKS,'optional':('vision','unneeded.json',())}
        seen=[]
        class Planner:
            def answer(self,frames,text,**kwargs):
                seen.append(text)
                return '["export","setup"]'
        result=verify_or_revise(tasks,REQUIRED,('setup','export','optional'),Planner())
        self.assertEqual(tuple(result),('setup','export'))
        self.assertIn('Task is not needed for the requested result: optional',seen[0])
        self.assertNotIn('"optional":',seen[0])

    def test_initial_model_candidate_cannot_start_work_before_independent_scope_check(self):
        calls=[]
        logs=[]
        class Planner:
            def answer(self,frames,text,**options):
                calls.append(text)
                return '["export"]' if len(calls)==1 else '["setup","export"]'
        result=verify_or_revise(TASKS,REQUIRED,None,Planner(),progress=logs.append)
        self.assertEqual(tuple(result),('setup','export'))
        self.assertIn('Drafting the initial local plan',logs[0])
        self.assertIn('Dependency of export missing',logs[1])
        self.assertNotIn('scene.json',calls[0])
        self.assertNotIn('data.csv',calls[1])
