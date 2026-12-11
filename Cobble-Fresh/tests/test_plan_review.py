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
