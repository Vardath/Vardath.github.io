import json
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock,patch

from deepthort_local import sentinel_rebuild_plan as guardian
from deepthort_local.agent_plan import PlanError
from deepthort_local.reasoning_council import sha
from deepthort_local.specification_guard import inspect_proposal


class GuardianPlanTest(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.state=Path(temp.name)
        self.original='Inspect the source. Upgrade the interface. Deliver a tested Windows installer.'
        self.request={'id':81,'project':str(self.state/'Rebuild'),'chat_id':'owner','prompt':self.original}
        self.plan={'milestones':[
            {'requirement':'Inspect the source','deliverable':'Write a concrete source audit','verify':'Cite working files and functions'},
            {'requirement':'Upgrade the interface','deliverable':'Implement interface improvements','verify':'Check usability regressions'},
            {'requirement':'Deliver a tested Windows installer','deliverable':'Package the upgraded source','verify':'Verify the Windows installer'}]}
        self.calls=[]

    def ask(self,role,session,prompt,tokens):
        self.calls.append((role,prompt))
        return json.dumps(self.plan) if role=='janus' else role+' advice'

    def review(self,proposal,focus):
        self.assertIn('Full rebuild coverage',focus)
        self.assertEqual(json.loads(proposal),self.plan)
        return dict(accepted=True,verified=False,original_sha=sha(self.original),proposal_sha=sha(proposal))

    def test_sentinel_uses_team_advice_and_saves_exact_roadmap(self):
        wrote=guardian.create(self.state,self.request,self.ask,self.review)
        self.assertEqual(wrote,self.plan)
        self.assertEqual([x[0] for x in self.calls],['implementation','janus'])
        self.assertTrue(all(self.original in x[1] for x in self.calls))
        self.assertIn('implementation advice',self.calls[-1][1])
        self.assertIn('JANUS',self.calls[-1][1])
        saved=json.loads(next((self.state/'sentinel-rebuild-plans').glob('*.json')).read_text('utf-8'))
        self.assertEqual(saved['original'],self.original)
        self.assertEqual(json.loads(saved['janus_proposal']),self.plan)
        self.assertEqual(guardian.load(self.state,self.request),self.plan)
        reuse=guardian.create(self.state,self.request,Mock(side_effect=AssertionError),self.review)
        self.assertEqual(reuse,self.plan)
        for changed in (dict(self.request,prompt=self.original+' Changed.'),dict(self.request,chat_id='other')):
            with self.assertRaises(PlanError):guardian.load(self.state,changed)
        self.assertIn('Verify the Windows installer',json.dumps(wrote))
        self.assertIn('Package the upgraded source',guardian.context(wrote))

    def test_live_failure_shape_is_retried_without_accepting_prose_or_template(self):
        first = json.dumps({'milestones':[{'requirement':self.original,
            'deliverable':'concrete outcome','verify':'observable completion check'}]})
        first += '\n\n**Milestones:**\n\n1. Source inspection\n2. Build the installer.'
        corrected = '\n'.join(' | '.join(row[k] for k in ('requirement','deliverable','verify'))
            for row in self.plan['milestones'])
        ask=Mock(side_effect=['Inspect, then implement and verify',first,corrected])
        review=Mock(side_effect=self.review)
        self.assertEqual(guardian.create(self.state,self.request,ask,review),self.plan)
        review.assert_called_once()
        self.assertIn('invalid or extra text',ask.call_args.args[2])
        self.assertIn('No heading, numbering, JSON, Markdown or notes',ask.call_args.args[2])
        self.assertEqual(guardian.load(self.state,self.request),self.plan)
        stored=json.loads(next((self.state/'sentinel-rebuild-plans').glob('*.json')).read_text('utf-8'))
        self.assertEqual(stored['janus_proposal'],corrected)

    def test_compact_roadmap_does_not_admit_non_owner_quotes_or_prose(self):
        good='Inspect the source | Write an audit | Cite source'
        with self.assertRaisesRegex(PlanError,'not in the exact owner brief'):
            guardian._parse(good+'\nInvented brief | Build package | Run test',self.original)
        with self.assertRaisesRegex(PlanError,'three pipe-delimited'):
            guardian._parse(good+'\nNotes: the work is finished.',self.original)

    def test_one_file_cannot_masquerade_as_full_roadmap(self):
        self.plan['milestones']=self.plan['milestones'][:1]
        with self.assertRaisesRegex(PlanError,'No source job was queued'):
            guardian.create(self.state,self.request,self.ask,Mock(side_effect=AssertionError))
        self.assertIsNone(guardian.load(self.state,self.request,optional=True))

    def test_rejected_or_unbound_roadmap_never_persists(self):
        with self.assertRaises(PlanError):
            guardian.create(self.state,self.request,self.ask,lambda *_:dict(accepted=True,verified=False))
        self.assertIsNone(guardian.load(self.state,self.request,optional=True))

    def test_whole_plan_review_requires_a_verdict_with_reason(self):
        council=Mock()
        spec=dict(original=self.original,project=self.request['project'],session='roadmap',
                  focus='coverage',proposal=json.dumps(self.plan),kind='roadmap')
        council._run.return_value='ACCEPT'
        self.assertFalse(inspect_proposal(council,None,**spec)['accepted'])
        council._run.return_value='ACCEPT\nInspect, implement, and verify the complete installer.'
        self.assertTrue(inspect_proposal(council,None,**spec)['accepted'])
        packet=council._run.call_args.kwargs['prompt']
        self.assertIn('FULL JANUS roadmap',packet)
        self.assertIn('Verify the Windows installer',packet)
        long_original=self.original+' '+('text '*685)+' Do not touch the live installation.'
        self.assertTrue(inspect_proposal(council,None,**dict(spec,original=long_original))['accepted'])
        self.assertIn(long_original,council._run.call_args.kwargs['prompt'])

    def test_source_reviewer_sees_saved_roadmap_and_original(self):
        council=Mock()
        council._run.return_value='{"verdict":"ACCEPT","reason":"source implements audit output"}'
        base=dict(original=self.original,project=self.request['project'],session='job',focus='audit',
                  proposal='Evidence-backed audit.',kind='code')
        receipt=inspect_proposal(council,None,**base,plan_context=guardian.context(self.plan))
        call=council._run.call_args.kwargs
        self.assertIn(self.original,call['prompt'])
        self.assertIn('Package the upgraded source',call['prompt'])
        self.assertNotEqual(receipt['evidence_sha'],inspect_proposal(council,None,**base)['evidence_sha'])

    def test_existing_planner_retries_audit_only_instead_of_queueing_it_as_rebuild(self):
        from deepthort_local.agent_plan import generate_model_plan
        project=Path(self.request['project'])
        project.mkdir()
        replies=iter([
            {'files':[{'path':'source_analysis.txt','description':'Audit the existing source'}]},
            {'files':[{'path':'desktop_app.py','description':'Implement the upgraded interface'},
                      {'path':'deepthort_local/installer_project.py','description':'Update installer source and prepare the verification check'}]}
        ])
        packets=[]
        class Model:
            def chat(self,session,prompt,max_tokens):
                packets.append(prompt)
                return json.dumps(next(replies))
        _,files=generate_model_plan(Model(),'fixture',self.original,project,self.original,max_rounds=2,
                                    final_reviewer=lambda steps:guardian.file_plan_evidence(steps,1200))
        self.assertEqual([f['path'] for f in files],['source_analysis.txt','desktop_app.py','deepthort_local/installer_project.py'])
        self.assertIn('This plan stops at analysis',packets[1])
        with self.assertRaisesRegex(PlanError,'stops at analysis'):
            guardian.file_plan_evidence([{'path':'tests/test_only.py','description':'Audit'}],1200)

    def test_registered_rebuild_cannot_queue_without_sentinel_roadmap(self):
        from desktop_app import DeepThorTDesktop
        ui=SimpleNamespace(conversations=SimpleNamespace(direct_source=lambda _:True),
            jobs=Mock(),_project_work_is_enabled=lambda:True)
        with patch('desktop_app.STATE',self.state),patch.object(DeepThorTDesktop,'_registered_rebuild',return_value=True):
            with self.assertRaisesRegex(PlanError,'original Sentinel roadmap is missing'):
                DeepThorTDesktop._commit_direct_source(ui,self.request,1,[{'path':'audit.txt'}])
        ui.jobs.submit_approved_build.assert_not_called()


if __name__=='__main__':unittest.main()
