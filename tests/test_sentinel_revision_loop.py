import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch

from deepthort_local.mixed_roadmap import ArtifactPlanExhausted,MixedRoadmaps,assess
from deepthort_local.specification_guard import SpecificationRejected
from deepthort_local.specification_library import SpecificationIndex,generate_indexed_plan,sha


def artifact(output,goal='Render the requested scene'):
    return json.dumps({'artifacts':[{'after':0,'goal':goal,'output':output}]})


class SentinelRevisionTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        self.prompt='Render a star map. Render a separate moon map.'
        split=len('Render a star map. ')
        self.rows=[(i,a,b,sha(self.prompt[a:b]),0,'[]')
                   for i,(a,b) in enumerate(((0,split),(split,len(self.prompt))))]
        self.store=MixedRoadmaps(self.root/'mixed.sqlite3')
        self.request={'id':7,'project':str(self.root),'prompt':self.prompt}
        self.code='a'*64
        self.hierarchy=SimpleNamespace(_checked=lambda *_:(None,self.rows,None,None))
        patcher=patch('deepthort_local.mixed_roadmap.code_manifest',
                      return_value={'manifest_sha256':self.code,'project':str(self.root),'schedule':[]})
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_assess(self,answers,review,**options):
        council=SimpleNamespace(_run=Mock(side_effect=answers))
        with self.subTest('JANUS calls'):
            plan=assess(self.store,self.hierarchy,None,self.request,council,None,review,**options)
        return plan,council._run.call_args_list

    def test_feedback_survives_interrupted_session_and_prior_section_stays_accepted(self):
        review=Mock(side_effect=[None,SpecificationRejected('Moon map needs readable labels.')])
        model=SimpleNamespace(_run=Mock(side_effect=[artifact('star.png'),artifact('moon.png'),TimeoutError('transport')]))
        with self.assertRaises(TimeoutError):
            assess(self.store,self.hierarchy,None,self.request,model,None,review)
        self.assertEqual(self.store.rejection((7,self.code,1,self.rows[1][3])),
                         (1,'Sentinel review: Moon map needs readable labels.'))
        self.store=MixedRoadmaps(self.store.path)
        plan,calls=self.run_assess([artifact('moon.png','Render moon map with readable labels')],Mock())
        self.assertEqual(len(calls),1)
        self.assertEqual(calls[0].kwargs['role'],'JANUS_ARTIFACTS_1')
        self.assertIn('Moon map needs readable labels.',calls[0].kwargs['prompt'])
        self.assertIn(self.prompt[self.rows[1][1]:],calls[0].kwargs['prompt'])
        self.assertEqual({x['output'] for x in plan['tasks']},{'star.png','moon.png'})

    def test_logged_failure_shape_uses_another_model_and_keeps_reviewed_sections(self):
        from deepthort_local.reasoning_council import ReasoningCouncil
        from contextlib import closing
        # Shape of the installed failure: absolute source path, another JSON
        # object, and an incomplete tail. None can be accepted or executed.
        bad=artifact(r'D:\Source\ui.py')+'\n'+artifact(r'D:\Source')+'\n{"artifacts":'
        key=(7,self.code,1,self.rows[1][3])
        with closing(sqlite3.connect(self.store.path)) as db, db:
            db.execute('INSERT INTO mixed_section_rejections VALUES(?,?,?,?,5,?)',
                       (*key,'Artifact proposal validation: Extra data: line 3 column 1'))
        first=artifact('star.png')
        from deepthort_local.mixed_roadmap import parse_tasks
        plan={'project':str(self.root),'schedule':[]}
        self.store.save_section(7,self.code,0,self.rows[0][3],parse_tasks(first,plan,1))
        class Client:
            def __init__(self):self.calls=[]
            def chat_as(self,role,session,prompt,max_tokens):
                self.calls.append((role,prompt,max_tokens))
                if role=='janus':return bad
                return '```json\n'+artifact('moon.png')+'\n```'
        client=Client()
        review=Mock()
        council=ReasoningCouncil(self.root/'council.db')
        result=assess(self.store,self.hierarchy,None,self.request,council,client,review)
        self.assertEqual([r for r,_,_ in client.calls],['janus','implementation'])
        self.assertTrue(all(budget>240 for _,_,budget in client.calls))
        self.assertIn('exactly one complete JSON object',client.calls[-1][1])
        self.assertEqual(review.call_count,1)
        self.assertEqual(review.call_args.args[2],2)
        self.assertEqual({item['output'] for item in result['tasks']},{'star.png','moon.png'})
        self.assertEqual(self.store.rejection(key)[0],1)
        with closing(sqlite3.connect(self.store.path)) as db:
            self.assertEqual(db.execute('SELECT failures FROM mixed_section_rejections WHERE '
                                        'request_id=? AND code_sha=? AND ordinal=? AND section_sha=?',
                                        key).fetchone(),(5,))
        self.assertFalse((self.root/'moon.png').exists())

    def test_chat_interface_replay_reconciles_only_planned_source(self):
        # Reproduce the installed handoff shape, without the private brief.
        from deepthort_local.reasoning_council import ReasoningCouncil
        self.rows=self.rows[:1]
        source={"path":"src/ui/chat_interface.py","description":"Build chat UI and its colour options"}
        row=list(self.rows[0])
        row[-1]=json.dumps([source])
        self.rows=[tuple(row)]
        approved={'manifest_sha256':self.code,'project':str(self.root),
                  'schedule':[{'ordinal':1,'steps':[source]}]}
        duplicate={"after":0,"goal":"Create the Nordic chat interface","output":source['path']}
        unplanned={**duplicate,'output':'src/ui/interface_border.py'}
        required={"after":1,"goal":"Render the requested texture","output":"assets/map.png"}
        class Client:
            def __init__(self):self.roles=[]
            def chat_as(self,role,session,prompt,max_tokens):
                self.roles.append(role)
                entries=[duplicate,unplanned] if role=='janus' else [duplicate,required]
                return json.dumps({'artifacts':entries})
        c=Client()
        reviewer=Mock()
        with patch('deepthort_local.mixed_roadmap.code_manifest',return_value=approved):
            plan=assess(self.store,self.hierarchy,None,self.request,
                        ReasoningCouncil(self.root/'council.db'),c,reviewer)
        self.assertEqual(c.roles,['janus','implementation'])
        reviewer.assert_called_once()
        self.assertEqual(reviewer.call_args.args[3],[source])
        self.assertEqual([a['output'] for a in reviewer.call_args.args[1]],[required['output']])
        self.assertEqual([a['output'] for a in plan['tasks']],[required['output']])
        self.assertTrue(all(not (self.root/p).exists() for p in (source['path'],required['output'])))

    def test_sentinel_can_reject_empty_artifacts_after_source_reconciliation(self):
        row=list(self.rows[0])
        row[-1]='[{"path":"src/ui.py","description":"Build UI"}]'
        self.rows=[tuple(row)]
        roadmap={'manifest_sha256':self.code,'project':str(self.root),
                 'schedule':[{'ordinal':1,'steps':json.loads(row[-1])}]}
        review=Mock(side_effect=[SpecificationRejected('A rendered PNG is explicitly required.'),None])
        with patch('deepthort_local.mixed_roadmap.code_manifest',return_value=roadmap):
            plan,calls=self.run_assess([artifact('src/ui.py'),
                '{"artifacts":[{"after":1,"goal":"Render the requested texture","output":"texture.png"}]}'],review)
        self.assertEqual(review.call_args_list[0].args[1],[])
        self.assertIn('A rendered PNG is explicitly required.',calls[-1].kwargs['prompt'])
        self.assertEqual([a['output'] for a in plan['tasks']],['texture.png'])

    def test_later_conflict_is_revised_before_becoming_an_accepted_checkpoint(self):
        review=Mock()
        plan,calls=self.run_assess([artifact('star.png'),
            artifact('star.png','Different artifact at same path'),artifact('moon.png')],review)
        self.assertIn('already has a different accepted obligation from section 1',calls[-1].kwargs['prompt'])
        self.assertEqual(review.call_count,2)
        self.assertEqual({x['output'] for x in plan['tasks']},{'star.png','moon.png'})

    def test_fifth_rejection_keeps_original_and_reports_specific_reason(self):
        review=Mock(side_effect=[None,*[SpecificationRejected('No labels in the plan')]*5])
        model=SimpleNamespace(_run=Mock(side_effect=[artifact('star.png'),*[artifact('moon.png')]*5]))
        with self.assertRaisesRegex(ArtifactPlanExhausted,'failed after 5 proposals.*No labels'):
            assess(self.store,self.hierarchy,None,self.request,model,None,review)
        self.assertIsNone(self.store.get(7,self.code))
        self.assertIsNotNone(self.store.section(7,self.code,0,self.rows[0][3]))
        self.assertIsNone(self.store.section(7,self.code,1,self.rows[1][3]))
        self.assertEqual(model._run.call_count,6)
        with self.assertRaises(ArtifactPlanExhausted):
            assess(self.store,self.hierarchy,None,self.request,model,None,review)
        self.assertEqual(model._run.call_count,6)

    def test_indexed_sentinel_rejections_keep_janus_in_charge_of_revision(self):
        original='Write a local reporting tool with readable CSV output.'
        index=SpecificationIndex(self.root/'index.sqlite')
        class Client:
            def __init__(self):
                self.prompts=[]
            def chat(self,session,prompt,max_tokens):
                self.prompts.append(prompt)
                return json.dumps({'files':[{'path':'report.py','description':'Write CSV results'}]})
            def chat_as(self,*a,**k):
                raise AssertionError('Sentinel correction must go to JANUS')
        client=Client()
        review=Mock(side_effect=[SpecificationRejected('Sentinel rejected the plan: CSV needs stable headers.'),
                                 SpecificationRejected('Sentinel rejected the plan: name the stable headers.'), None])
        _,plan=generate_indexed_plan(client,index,4,'job',original,self.root,reviewer=review,section_attempt_limit=5)
        self.assertEqual(plan[0]['path'],'report.py')
        self.assertIn('CSV needs stable headers.',client.prompts[1])
        self.assertIn('name the stable headers.',client.prompts[2])
        self.assertTrue(all(original in p for p in client.prompts))

    def test_ordinary_plan_fifth_sentinel_rejection_stops_with_reason(self):
        from deepthort_local.agent_plan import PlanAttemptsExhausted,generate_model_plan
        prompt='Write a local reporting tool with readable CSV output.'
        class Client:
            def __init__(self):self.prompts=[]
            def chat(self,session,packet,max_tokens):
                self.prompts.append(packet)
                return json.dumps({'files':[{'path':'report.py','description':f'Write CSV revision {len(self.prompts)}'}]})
            def chat_as(self,*a,**k):
                raise AssertionError('Sentinel correction must go to JANUS')
        client=Client()
        reviewer=Mock(side_effect=[SpecificationRejected(f'Sentinel rejected the plan: missing heading option {i}.')
                                   for i in range(1,6)])
        with self.assertRaisesRegex(PlanAttemptsExhausted,'after 5 attempts.*heading option 5'):
            generate_model_plan(client,'job',prompt,self.root,prompt,reviewer=reviewer)
        self.assertEqual(len(client.prompts),5)
        for i,packet in enumerate(client.prompts[1:],1):
            self.assertIn(f'missing heading option {i}.',packet)
            self.assertIn(prompt,packet)
