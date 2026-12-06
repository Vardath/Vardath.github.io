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
        self.prose=('First inspect the source and cite the relevant functions. '
                    'Then upgrade the interface and exercise existing UI interactions. '
                    'Package the upgraded source and verify the Windows installer in an isolated workspace.')
        self.calls=[]

    def ask(self,role,session,prompt,tokens):
        self.calls.append((role,prompt))
        return self.prose if role=='janus' else role+' advice'

    def review(self,proposal,focus):
        self.assertIn('Full rebuild coverage',focus)
        self.assertEqual(proposal,self.prose)
        return dict(accepted=True,verified=False,original_sha=sha(self.original),proposal_sha=sha(proposal))

    def test_sentinel_uses_team_advice_and_saves_exact_roadmap(self):
        wrote=guardian.create(self.state,self.request,self.ask,self.review)
        self.assertEqual(wrote,{'narrative':self.prose})
        self.assertEqual([x[0] for x in self.calls],['implementation','janus'])
        self.assertTrue(all(self.original in x[1] for x in self.calls))
        self.assertIn('implementation advice',self.calls[-1][1])
        self.assertIn('JANUS',self.calls[-1][1])
        saved=json.loads(next((self.state/'sentinel-rebuild-plans').glob('*.json')).read_text('utf-8'))
        self.assertEqual(saved['original'],self.original)
        self.assertEqual(saved['janus_proposal'],self.prose)
        self.assertEqual(guardian.load(self.state,self.request),{'narrative':self.prose})
        reuse=guardian.create(self.state,self.request,Mock(side_effect=AssertionError),self.review)
        self.assertEqual(reuse,{'narrative':self.prose})
        for changed in (dict(self.request,prompt=self.original+' Changed.'),dict(self.request,chat_id='other')):
            with self.assertRaises(PlanError):guardian.load(self.state,changed)
        self.assertIn('verify the Windows installer',json.dumps(wrote))
        self.assertIn('Package the upgraded source',guardian.context(wrote))

    def test_repeated_separator_output_never_reaches_sentinel(self):
        first='Inspect the source '+ ' |'*80
        ask=Mock(side_effect=['Investigate before implementing',first,self.prose])
        review=Mock(side_effect=self.review)
        self.assertEqual(guardian.create(self.state,self.request,ask,review),{'narrative':self.prose})
        review.assert_called_once_with(self.prose,'Full rebuild coverage and dependency order, not one file')
        self.assertIn('repeated separators',ask.call_args.args[2])
        self.assertEqual(guardian.load(self.state,self.request),{'narrative':self.prose})

    def test_saved_structured_plan_is_backward_compatible(self):
        prior='\n'.join(' | '.join(row[k] for k in ('requirement','deliverable','verify'))
            for row in self.plan['milestones'])
        canonical=guardian._canonical(self.plan)
        path=guardian._path(self.state,self.request)
        path.parent.mkdir()
        path.write_text(json.dumps({'identity':guardian._identity(self.request),'original':self.original,
            'janus_proposal':prior,'plan':self.plan,'plan_sha':sha(canonical),
            'review':dict(accepted=True,verified=False,original_sha=sha(self.original),proposal_sha=sha(canonical))}))
        self.assertEqual(guardian.load(self.state,self.request),self.plan)

    def test_repeated_owner_quotes_cannot_masquerade_as_plan(self):
        self.prose=('"' + self.original + '"\n')*6
        with self.assertRaisesRegex(PlanError,'No source job was queued'):
            guardian.create(self.state,self.request,self.ask,Mock(side_effect=AssertionError))
        self.assertIsNone(guardian.load(self.state,self.request,optional=True))

    def test_rejected_or_unbound_roadmap_never_persists(self):
        with self.assertRaises(PlanError):
            guardian.create(self.state,self.request,self.ask,lambda *_:dict(accepted=True,verified=False))
        self.assertIsNone(guardian.load(self.state,self.request,optional=True))

    def test_five_rejections_terminate_with_last_reason_and_no_plan(self):
        notes=[]
        checks=[]
        def reject(proposal,focus):
            checks.append(proposal)
            raise PlanError(f'Sentinel rejected candidate {len(checks)}')
        with self.assertRaisesRegex(guardian.RebuildPlanExhausted,
                'failed after 5 attempts.*No source job was queued.*candidate 5'):
            guardian.create(self.state,self.request,self.ask,reject,stage=notes.append)
        self.assertEqual(len(checks),5)
        self.assertEqual(sum(role=='janus' for role,_ in self.calls),5)
        self.assertEqual(sum('did not pass. Retrying:' in n for n in notes),4)
        for count,(_,prompt) in enumerate(self.calls[2:],start=1):
            self.assertIn(f'Sentinel rejected candidate {count}',prompt)
            self.assertIn(self.original,prompt)
        self.assertIsNone(guardian.load(self.state,self.request,optional=True))

    def test_acceptance_on_fifth_attempt_persists_and_stops(self):
        outcomes=[PlanError('Concrete blocker')]*4+[self.review(self.prose,'Full rebuild coverage')]
        review=Mock(side_effect=outcomes)
        self.assertEqual(guardian.create(self.state,self.request,self.ask,review),{'narrative':self.prose})
        self.assertEqual(review.call_count,5)

    def test_cancel_during_rejection_does_not_report_five_failures(self):
        stop=[]
        def reject(*_):
            stop.append(True)
            raise PlanError('Unacceptable')
        with self.assertRaisesRegex(PlanError,'planning stopped'):
            guardian.create(self.state,self.request,self.ask,reject,cancelled=lambda:bool(stop))
        self.assertEqual(sum(role=='janus' for role,_ in self.calls),1)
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
