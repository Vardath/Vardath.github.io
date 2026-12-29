import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from desktop_app import DeepThorTDesktop as Desktop
from deepthort_local.conversation_workflow import ConversationStore
from deepthort_local.hierarchical_planning import HierarchicalPlanStore
from deepthort_local.interactive_chat import command
from deepthort_local.job_queue import JobStore
from deepthort_local.reasoning_council import sha
from deepthort_local.roadmap_runs import RoadmapRuns


class ProjectProgressTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base=Path(temp.name)
        self.project=str(base/'Blue Survey')
        self.chat='status-chat'
        self.conversations=ConversationStore(base/'conversations.db')
        self.jobs=JobStore(base/'jobs.db')
        self.hierarchies=HierarchicalPlanStore(base/'hierarchy.db')
        self.roadmaps=RoadmapRuns(base/'roadmaps.db')
        self.active=self.job('running','Import verification: 6 of 15 checks passed')
        self.blocked=self.job('failed','Missing approved source')
        other=self.jobs.submit(str(base/'Unrelated'),self.chat,'vision','Other project')
        self.jobs.change(other,'running','13 of 15 checks passed in private project')
        self.ui=SimpleNamespace(_project_key=lambda:self.project,current_chat=self.chat,
            jobs=self.jobs,conversations=self.conversations,hierarchies=self.hierarchies,
            roadmap_runs=self.roadmaps,active_job=self.active,active_conversation=None,
            imported_spec_source=None,attachments=[],input=Mock(),
            _clear_imported_specification=Mock(),_reload_chat=Mock())
        self.ui._direct_chat_notice=lambda p,r: Desktop._direct_chat_notice(self.ui,p,r)

    def job(self,state,detail):
        job=self.jobs.submit(self.project,self.chat,'vision','Synthetic fixture job')
        self.jobs.change(job,state,detail)
        return job

    def approve_fixture(self):
        prompt='A six-milestone survey with unequal sized deliverables'
        request=self.conversations.submit(self.chat,self.project,'draft_plan',prompt)
        self.conversations.change(request,'responded','Synthetic plan accepted')
        self.roadmaps.approve({'request_id':request,'project':self.project,
                               'chat_id':self.chat,'manifest_sha256':sha('fixture manifest')})
        with self.hierarchies._db() as db:
            db.execute('''INSERT INTO hierarchy_roots
             (request_id,chat_id,project,source_sha256,model_steps_sha256,section_count,milestone_count)
             VALUES(?,?,?,?,?,1,6)''',(request,self.chat,self.project,sha(prompt),sha('fixture')))
            for ordinal,title,state,job_id in (
                (1,'Discovery','verified',None),(2,'Planning','verified',None),
                (3,'Verification','queued',self.active),(4,'Source review','queued',self.blocked),
                (5,'Export','planned',None),(6,'Handoff','planned',None)):
                db.execute('''INSERT INTO hierarchy_milestones
                   (request_id,ordinal,title,steps_json,section_ordinals_json,scope_sha256,state,job_id)
                   VALUES(?,?,?,'[]','[]',?,?,?)''',(request,ordinal,title,sha(title),state,job_id))
        return request

    def send(self,prompt):
        Desktop._queue_input(self.ui,'chat',prompt_override=prompt)
        return self.conversations.thread(self.ui.current_chat)[-1]['response']

    def test_composer_uses_corrected_scope_and_reads_current_evidence(self):
        request=self.approve_fixture()
        before=self.jobs.count(self.project)
        initial=self.send('From the coverage so far to what remains, how far along are we?')
        self.assertIn('6 of 15 checks passed',initial)
        broader=self.send('I mean the whole project.')
        for expected in ('2 of 6 milestones recorded as verified','2 not started',
                         'Source review (failed): Missing approved source','Next unstarted milestone: Export'):
            self.assertIn(expected,broader)
        self.assertNotIn('13 of 15',broader)
        self.assertNotIn('40%',broader)
        self.jobs.change(self.active,'running','Import verification: 7 of 15 checks passed')
        follow=self.send('And now?')
        self.assertIn('2 of 6 milestones',follow)
        self.assertIn('7 of 15 checks passed',follow)
        self.assertIn('2 of 6 milestones',self.send('How about now?'))
        narrow=self.send("How's this Windows test going, then?")
        self.assertIn('7 of 15 checks passed',narrow)
        self.assertNotIn('2 of 6 milestones',narrow)
        self.assertEqual(before,self.jobs.count(self.project))
        self.assertEqual(self.roadmaps.get(request)['state'],'active')
        self.assertEqual(self.jobs.get(self.active)['state'],'running')
        self.assertTrue(all(row['state']=='responded' for row in self.conversations.thread(self.chat)))
        self.assertIsNone(self.conversations.next_pending())

    def test_composer_has_no_whole_project_claim_without_current_approved_roadmap(self):
        self.approve_fixture()
        new=self.conversations.submit(self.chat,self.project,'draft_plan','A replacement scope')
        self.conversations.change(new,'responded','Drafted but not approved')
        answer=self.send('I mean the whole project')
        self.assertIn('can’t estimate whole-project completion',answer)
        self.assertNotIn('2 of 6',answer)
        self.ui.current_chat='different-chat'
        self.assertFalse(Desktop._chat_work_control(self.ui,'And now?'))
        answer=self.send('I mean the whole project')
        self.assertNotIn('6 of 15',answer)

    def test_unrelated_directive_does_not_get_swallowed(self):
        self.assertEqual(command('I mean the whole project, rebuild all files'),(None,None))
