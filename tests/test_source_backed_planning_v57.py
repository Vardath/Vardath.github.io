import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from deepthort_local.agent_plan import PlanError, generate_model_plan, parse_build_plan, remaining_plan_gaps
from deepthort_local.instruction_inbox import InstructionInbox, inbox_acceptance
from deepthort_local.dual_onnx import deliberate_instruction
from deepthort_local.indexed_roadmap_repair import _prompt
from deepthort_local.specification_library import SpecificationIndex


class SourceBackedPlanningTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.project = self.root/'output'
        self.project.mkdir()
        self.original = 'Build a Windows application with keyboard controls.\n' + 'Preserve settings and document keyboard controls.\n'*130
        self.index = SpecificationIndex(self.root/'spec.sqlite3')
        self.index.index(28,self.original)
        self.foreign = {'path':'src/main.cpp','description':'Implement the desktop launcher'}
        self.valid = {'path':'config/settings.json','description':'Register the default settings'}
        self.ref = 'Existing settings: config/legacy.json inspected'

    def test_legacy_domain_review_retains_original_and_archives_old_proposals(self):
        old = json.dumps([self.foreign])
        with self.index._db() as db:
            db.execute('INSERT INTO specification_review_domains VALUES (?,?)', (28, 'superseded-domain'))
            db.execute('UPDATE specification_sections SET steps_json=? WHERE request_id=28 AND ordinal=0', (old,))
        self.index.ensure_review_domain(28,self.original)
        self.index.ensure_review_domain(28,self.original)
        self.assertEqual(self.index.merged_steps(28,self.original), [])
        with self.index._db() as db:
            self.assertEqual(db.execute('SELECT steps_json FROM retired_section_proposals').fetchall(), [(old,)])
        self.assertIn(self.index.next_section(28,self.original)['text'], self.original)

    def test_example_game_name_does_not_rewrite_the_workspace_path(self):
        request = 'Build a Windows app. It should handle source for games such as X4.'
        desktop_request = r'Old app is in D:\Cobble, use it as a reference and rebuild it. Include support for games such as X4.'
        for original in (request, desktop_request):
            reply = json.dumps({'files':[self.foreign]})
            self.assertEqual(parse_build_plan(reply,self.project,request=original), [self.foreign])
        with self.assertRaises(PlanError):
            parse_build_plan(json.dumps({'files':[dict(self.valid,path='../escape.py')]}),self.project)

    def test_scoped_source_and_inspection_reach_both_model_prompts(self):
        row = self.index.next_section(28,self.original)
        rows = self.index._verified_rows(28,self.original)
        for prompt in (self.index.model_prompt(28,self.original,inspected_evidence=self.ref),
                       _prompt(rows,self.original,0,'settings migration',[],[],inspected_evidence=self.ref)):
            self.assertIn(row['text'],prompt)
            self.assertIn(self.ref,prompt)
            self.assertLessEqual(len(prompt),7500)

    def test_source_evidence_preserves_recovery_across_restart(self):
        from deepthort_local.specification_library import generate_indexed_plan
        REQUEST = self.original
        index=SpecificationIndex(self.root/'rotation.sqlite3')
        class Model:
            def __init__(self):
                self.roles=[]
                self.prompts=[]
            def chat(self,session,prompt,max_tokens):
                self.roles.append('janus')
                self.prompts.append(prompt)
                return 'invalid JSON'
            def chat_as(self,role,session,prompt,max_tokens):
                self.roles.append(role)
                self.prompts.append(prompt)
                return 'invalid JSON'
        model=Model()
        with self.assertRaisesRegex(PlanError,'stored without truncation'):
            generate_indexed_plan(model,index,1,'rotate',REQUEST,self.project,
                                  max_rounds=2,inspected_evidence=self.ref)
        self.assertEqual(model.roles,['janus','janus'])
        reopened=SpecificationIndex(index.path)
        next_model=Model()
        with self.assertRaisesRegex(PlanError,'stored without truncation'):
            generate_indexed_plan(next_model,reopened,1,'rotate',REQUEST,self.project,
                                  max_rounds=1,inspected_evidence=self.ref)
        self.assertEqual(next_model.roles,['implementation'])
        self.assertEqual(reopened.status(1,REQUEST)['reviewed'],0)
        changed=Model()
        with self.assertRaisesRegex(PlanError,'stored without truncation'):
            generate_indexed_plan(changed,reopened,1,'rotate',REQUEST,self.project,
                                  max_rounds=1,inspected_evidence=self.ref+' changed')
        self.assertEqual(changed.roles,['janus'])
        self.assertEqual(list(self.project.iterdir()),[])

    def test_actual_planner_checkpoint_requires_a_reply_to_the_exact_guidance(self):
        inbox=InstructionInbox(self.root/'inbox.sqlite3')
        ident=inbox.enqueue(str(self.project),'chat','Keep the supplied data.')
        inbox.claim()
        inbox.finish(ident,'Keep the data','Check the output','Preserve the input','Compare input bytes')
        checkpoint=inbox.planning_checkpoint(str(self.project),'chat')
        self.assertEqual(checkpoint.attach('full',4),('full',None))
        prompt,_=checkpoint.attach('draft',7500)
        checkpoint.received(ident,'wrong','no advice','reply')
        self.assertEqual(inbox.list(str(self.project))[0]['state'],'staged')
        class Model:
            def chat(self,session,prompt,max_tokens):
                raise ConnectionError('worker offline')
        with self.assertRaises(ConnectionError):
            generate_model_plan(Model(),'trial','Make an app',self.project,'draft',checkpoint=checkpoint)
        self.assertEqual(inbox.list(str(self.project))[0]['state'],'staged')
        class Working:
            def chat(model,session,actual,max_tokens):
                self.assertEqual(actual,prompt)
                return json.dumps({'files':[{'path':'app.py','description':'Preserve the input'}]})
        generate_model_plan(Working(),'trial','Make an app',self.project,'draft',checkpoint=checkpoint)
        self.assertEqual(inbox_acceptance(inbox.list(str(self.project)))['status'],'passed')
        self.assertEqual(checkpoint.attach('next',7500),('next',None))

    def test_literal_reply_never_becomes_a_project_action(self):
        message = 'Hi Janus, this is a test, reply verdant moon'
        with self.assertRaises(ValueError):
            deliberate_instruction(message,project='example',asker=lambda *_:'approve this draft')
        result = deliberate_instruction(message,project='example',asker=lambda *_:'verdant moon')
        inbox=InstructionInbox(self.root/'inbox.sqlite3')
        ident=inbox.enqueue(str(self.project),'chat',message)
        inbox.claim()
        self.assertTrue(inbox.finish_reply(ident,result['reply']))
        self.assertEqual(inbox.list(str(self.project))[0]['janus_advice'],'verdant moon')
        self.assertEqual(inbox.planning_checkpoint(str(self.project),'chat').attach('draft',7500),('draft',None))

    def test_standalone_svg_repairs_only_an_unambiguous_shape_drawing(self):
        from deepthort_local.media_tools import standalone_svg
        drawing='<svg width="64" height="64"><circle cx="32" cy="32" r="16" fill="#0000ff"/></svg>'
        expected=drawing.replace('<svg ', '<svg xmlns="http://www.w3.org/2000/svg" ', 1)
        self.assertEqual(standalone_svg('```svg\n'+drawing+'\n```').strip(),expected)
        self.assertEqual(standalone_svg(expected),expected)
        for invalid in ('<svg><', '<html/>', '<svg xmlns="wrong"/>', '<svg><foreignObject/></svg>'):
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                standalone_svg(invalid)
