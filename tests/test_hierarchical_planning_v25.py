"""v25 exact-source hierarchical roadmaps, stage approvals, and verified gating."""
from contextlib import closing
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from deepthort_local.agent_plan import PlanError
from deepthort_local.hierarchical_planning import HierarchicalPlanStore
from deepthort_local.job_queue import JobStore
from deepthort_local.specification_library import SpecificationIndex, generate_indexed_plan


class RoadmapCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.project = self.root / 'game'
        self.project.mkdir()
        self.index = SpecificationIndex(self.root / 'spec.sqlite3')
        self.hierarchy = HierarchicalPlanStore(self.root / 'hierarchy.sqlite3')
        self.jobs = JobStore(self.root / 'jobs.sqlite3')
        self.chat = 'my-chat'
        self.req = 17
        # Four exact, individually recognizable source sections.
        self.original = ''.join(f'Work package {i}. Build a small verified software component. '
                                + 'Requirement detail '+str(i)+' ' * 3015+'\n'
                                for i in range(1,5))
        self.index.index(self.req,self.original)

    def _populate(self, specs=None):
        specs=specs or [[{'path':f'src/module{i}.py','description':f'Implement module {i} with tests'}]
                        for i in range(1,5)]
        for set_of_steps in specs:
            row=self.index.next_section(self.req,self.original)
            self.assertIsNotNone(row)
            self.index.save_response(self.req,self.original,row['ordinal'],
                json.dumps({'files':set_of_steps}),project=self.project)
        self.assertIsNone(self.index.next_section(self.req,self.original))

    def _roadmap(self,steps=None,max_files=2):
        self._populate(steps)
        return self.hierarchy.prepare(self.index,self.req,self.original,
                                      self.project,chat_id=self.chat,max_files=max_files)

    def _approve_first(self):
        milestone=self.hierarchy.milestone(self.index,self.req,self.original,1)
        job=self.jobs.submit_approved_milestone_build(
            milestone['project'],milestone['chat_id'],milestone['scope_prompt'],
            milestone['steps'],milestone['approval_key'],master_prompt=self.original,
            master_steps=milestone['master_steps'])
        self.hierarchy.link_job(self.index,self.req,self.original,1,job)
        return job

    def _verify(self,job):
        for step in self.jobs.steps(job):
            self.jobs.set_step(step['id'],'saved','Code saved, not yet tested')
        self.jobs.change(job,'running','Generating',allowed=('queued',))
        self.jobs.change(job,'complete','Verified: test command exited 0 (approved local check)',allowed=('running',))
        return self.hierarchy.reconcile_jobs(self.index,self.req,self.original,self.jobs)

    def test_invalid_requirement_claim_retries_the_current_section_before_review(self):
        prompt='Build a small document converter.\nREQ-2: Keep text in its original order.'
        model=Mock(spec=["chat"])
        model.chat.side_effect=[
            json.dumps({'files':[{'path':'src/main.py','description':'Implement the converter; verifies: REQ-1'}]}),
            json.dumps({'files':[{'path':'tests/test_converter.py','description':'Exercise the converter with repeated lines; verifies: REQ-2'}]})]
        review=Mock()
        generate_indexed_plan(model,self.index,81,'req-retry',prompt,self.project,
            hierarchy=self.hierarchy,chat_id=self.chat,reviewer=review,
            inspected_evidence='\n'.join(f'evidence {i}: '+('x'*60) for i in range(150)),
            section_attempt_limit=5)
        self.assertEqual(model.chat.call_count,2)
        self.assertIn("missing explicit requirement 'REQ-1'",model.chat.call_args.args[1])
        self.assertLessEqual(len(model.chat.call_args.args[1]),7500)
        self.assertEqual(review.call_count,1)
        self.assertIn('verifies: REQ-2',review.call_args.args[0][0]['description'])
        self.assertEqual(self.index.status(81,prompt)['reviewed'],1)
        self.assertTrue(self.hierarchy.has_roadmap(81))

    def test_five_invalid_references_do_not_save_or_queue_a_section(self):
        prompt='Build a small document converter, and include its tests.'
        model=Mock(spec=["chat"])
        model.chat.return_value=json.dumps({'files':[{'path':'tests/test_converter.py',
            'description':'Exercise the converter; verifies: REQ-1'}]})
        review=Mock()
        with self.assertRaisesRegex(PlanError,'failed after 5 proposals.*REQ-1'):
            generate_indexed_plan(model,self.index,82,'req-five',prompt,self.project,
                hierarchy=self.hierarchy,chat_id=self.chat,reviewer=review,
                section_attempt_limit=5)
        self.assertEqual(model.chat.call_count,5)
        self.assertEqual(self.index.status(82,prompt)['reviewed'],0)
        review.assert_not_called()
        self.assertFalse(self.hierarchy.has_roadmap(82))

    def test_saved_review_repairs_only_bad_metadata_and_can_link_first_source_job(self):
        plans=[[{'path':'src/main.py','description':'Implement entry point; verifies: REQ-1'}]]
        plans += [[{'path':f'src/module{i}.py','description':f'Implement module {i} with tests'}]
                  for i in range(1,4)]
        self._populate(plans)
        before=self.index._verified_rows(self.req,self.original)
        self.assertEqual(len(before),4)
        with self.assertRaisesRegex(PlanError,'claims to verify missing explicit requirement'):
            self.hierarchy.prepare(self.index,self.req,self.original,self.project,chat_id=self.chat)
        review=Mock()
        model=Mock()
        generate_indexed_plan(model,self.index,self.req,'req-resume',self.original,self.project,
            hierarchy=self.hierarchy,chat_id=self.chat,reviewer=review)
        model.chat.assert_not_called()
        after=self.index._verified_rows(self.req,self.original)
        self.assertEqual(before[1:],after[1:])
        self.assertEqual(before[0][:5],after[0][:5])
        self.assertEqual(review.call_args.args[1],self.original[before[0][1]:before[0][2]])
        self.assertEqual(json.loads(after[0][5]),[{'path':'src/main.py','description':'Implement entry point'}])
        self.assertEqual(self.jobs.get(self._approve_first())['state'],'queued')

    def test_saved_review_is_preserved_if_sentinel_rejects_the_correction(self):
        plans=[[{'path':'src/main.py','description':'Implement entry point; verifies: REQ-1'}]]
        plans += [[{'path':f'src/module{i}.py','description':f'Implement module {i} with tests'}]
                  for i in range(1,4)]
        self._populate(plans)
        before=self.index._verified_rows(self.req,self.original)
        model=Mock()
        with self.assertRaisesRegex(PlanError,'Sentinel did not accept'):
            generate_indexed_plan(model,self.index,self.req,'req-denied',self.original,self.project,
                hierarchy=self.hierarchy,chat_id=self.chat,
                reviewer=Mock(side_effect=PlanError('Sentinel did not accept')))
        self.assertEqual(before,self.index._verified_rows(self.req,self.original))
        self.assertFalse(self.hierarchy.has_roadmap(self.req))
        model.chat.assert_not_called()

    def test_split_into_bounded_stages(self):
        summary=self._roadmap(max_files=2)
        self.assertEqual(summary['milestones_total'],4)
        self.assertEqual(summary['sections_reviewed'],4)
        self.assertEqual(summary['next_approvable'],1)
        self.assertFalse(summary['complete'])
        self.assertEqual(len(self.hierarchy.milestone(self.index,self.req,self.original,1)['steps']),1)

    def test_every_original_section_is_traced(self):
        self._roadmap()
        links=self.hierarchy.coverage(self.index,self.req,self.original)
        self.assertEqual(set(x['section_ordinal'] for x in links),set(range(4)))
        self.assertEqual(set(x['path'] for x in links),{f'src/module{i}.py' for i in range(1,5)})

    def test_scoped_prompt_contains_unmodified_sections(self):
        self._roadmap()
        first=self.hierarchy.milestone(self.index,self.req,self.original,1)
        for i in first['source_sections']:
            rows=self.index._verified_rows(self.req,self.original)
            r=rows[i-1]
            self.assertIn(self.original[r[1]:r[2]],first['scope_prompt'])
        self.assertIn('Full original remains in local storage',first['scope_prompt'])
        self.assertLessEqual(len(first['scope_prompt']),6500)

    def test_milestones_cannot_advance_without_approved_verification(self):
        self._roadmap()
        first=self._approve_first()
        current=self.hierarchy.reconcile_jobs(self.index,self.req,self.original,self.jobs)
        self.assertEqual(current['milestones_verified'],0)
        self.assertIsNone(current['next_approvable'])
        with self.assertRaises(PlanError):
            self.hierarchy.link_job(self.index,self.req,self.original,2,first)
        self.assertEqual(self._verify(first)['next_approvable'],2)

    def test_saving_files_does_not_verify(self):
        self._roadmap()
        job=self._approve_first()
        for s in self.jobs.steps(job):
            self.jobs.set_step(s['id'],'saved')
        self.jobs.change(job,'running','Generating',allowed=('queued',))
        self.jobs.change(job,'waiting_verification','Saved files not verified',allowed=('running',))
        summary=self.hierarchy.reconcile_jobs(self.index,self.req,self.original,self.jobs)
        self.assertEqual(summary['milestones_verified'],0)
        self.assertIsNone(summary['next_approvable'])

    def test_unapproved_or_failed_result_never_verifies(self):
        self._roadmap()
        job=self._approve_first()
        self.jobs.change(job,'running','Generating',allowed=('queued',))
        self.jobs.change(job,'needs_input','Build test failed with exit 1',allowed=('running',))
        self.assertEqual(self.hierarchy.reconcile_jobs(self.index,self.req,self.original,self.jobs)['milestones_verified'],0)

    def test_incomplete_stage_files_do_not_verify_even_with_complete_status(self):
        self._roadmap()
        job=self._approve_first()
        self.jobs.change(job,'complete','Verified: test command exited 0 (test)',allowed=('queued',))
        self.assertEqual(self.hierarchy.reconcile_jobs(self.index,self.req,self.original,self.jobs)['milestones_verified'],0)

    def test_verification_of_each_stage_finishes_roadmap(self):
        self._roadmap()
        first=self._approve_first()
        self._verify(first)
        for ordinal in range(2,5):
            next_stage=self.hierarchy.milestone(self.index,self.req,self.original,ordinal)
            job=self.jobs.submit_approved_milestone_build(
                next_stage['project'],next_stage['chat_id'],next_stage['scope_prompt'],
                next_stage['steps'],next_stage['approval_key'],master_prompt=self.original,
                master_steps=next_stage['master_steps'])
            self.hierarchy.link_job(self.index,self.req,self.original,ordinal,job)
            result=self._verify(job)
        self.assertTrue(result['complete'])
        self.assertEqual(result['milestones_verified'],4)

    def test_recover_roadmap_and_approval_after_restart(self):
        self._roadmap()
        job=self._approve_first()
        new=HierarchicalPlanStore(self.root/'hierarchy.sqlite3')
        self.assertIsNone(new.status(self.index,self.req,self.original)['next_approvable'])
        self.assertEqual(new.milestone(self.index,self.req,self.original,1)['job_id'],job)
        self.assertEqual(new.latest_for_chat(self.chat,self.project),self.req)

    def test_replay_is_idempotent(self):
        one=self._roadmap()
        two=self.hierarchy.prepare(self.index,self.req,self.original,self.project,chat_id=self.chat)
        self.assertEqual(one['milestones_total'],4)
        self.assertEqual(two['milestones_total'],4)  # existing milestone grouping preserved
        self.assertEqual(self.hierarchy.milestone(self.index,self.req,self.original,1)['ordinal'],1)
        first=self._approve_first()
        m=self.hierarchy.milestone(self.index,self.req,self.original,1)
        retry=self.jobs.submit_approved_milestone_build(
            m['project'],m['chat_id'],m['scope_prompt'],m['steps'],m['approval_key'],
            master_prompt=self.original,master_steps=m['master_steps'])
        self.assertEqual(first,retry)
        self.hierarchy.link_job(self.index,self.req,self.original,1,retry)

    def test_modified_source_invalidates_roadmap(self):
        self._roadmap()
        with self.assertRaises((PlanError,ValueError)):
            self.hierarchy.status(self.index,self.req,self.original+'CHANGED')

    def test_tampered_requirement_trace_is_rejected(self):
        self._roadmap()
        with closing(sqlite3.connect(self.hierarchy.path)) as db, db:
            db.execute('DELETE FROM hierarchy_trace WHERE request_id=? AND section_ordinal=0',(self.req,))
        with self.assertRaisesRegex(PlanError,'trace'):
            self.hierarchy.status(self.index,self.req,self.original)

    def test_conflicting_repeated_file_blocks_approval(self):
        steps=[[{'path':'src/common.py','description':f'Contradictory semantics {i}'}]
               for i in range(1,5)]
        self._populate(steps)
        with self.assertRaisesRegex(PlanError,'Conflicting'):
            self.hierarchy.prepare(self.index,self.req,self.original,self.project,chat_id=self.chat)

    def test_completed_review_repairs_overlapping_entrypoint_without_restarting(self):
        from deepthort_local.specification_library import generate_indexed_plan
        self._populate([
            [{'path':'src/main.py','description':'Start the application and assemble its services'}],
            [{'path':'src/main.py','description':'Manage conversation persistence'},
             {'path':'src/errors.py','description':'Provide the error domain'}],
            [{'path':'src/settings.py','description':'Implement preference changes'}],
            [{'path':'src/commands.py','description':'Implement command dispatch'}],
        ])
        old=self.index._verified_rows(self.req,self.original)
        calls=[]
        revised={'path':'src/conversations.py','description':'Manage conversation persistence'}
        def generate(session,prompt,*,max_tokens):
            calls.append(prompt)
            return json.dumps({'files':[revised]})
        from types import SimpleNamespace
        reviewed=[]
        def review(files,exact):
            if any('_section_' in f['description'] for f in files):
                raise PlanError('Synthetic Sentinel rejects the deterministic integration')
            reviewed.append((files,exact))
        output,_=generate_indexed_plan(SimpleNamespace(chat=generate),
            self.index,self.req,'fixture',self.original,self.project,
            hierarchy=self.hierarchy,chat_id=self.chat,
            reviewer=review)
        saved=self.index._verified_rows(self.req,self.original)
        self.assertEqual(len(calls),1)
        self.assertEqual(saved[0],old[0])
        self.assertEqual(saved[2:],old[2:])
        self.assertIn('Manage conversation persistence',calls[0])
        self.assertEqual(reviewed[0][1],self.original[old[1][1]:old[1][2]])
        self.assertEqual(reviewed[0][0][-1],revised)
        self.assertEqual(json.loads(output)['hierarchy_ready']['sections_reviewed'],4)
        self.assertEqual({r['path'] for r in self.hierarchy.coverage(self.index,self.req,self.original)},
                        {'src/main.py','src/conversations.py','src/errors.py','src/settings.py','src/commands.py'})
        first=self._approve_first()
        self.assertEqual(self.jobs.get(first)['state'],'queued')

    def test_fresh_23_section_review_allocates_one_owner_and_queues_build(self):
        import re
        from deepthort_local.requirements_intelligence import declared_dependencies
        prompt=''.join(f'Build software component {i}. '+('Independent functionality. '*115)+'\n'
                       for i in range(23))
        from deepthort_local.specification_library import sections
        self.assertEqual(len(sections(prompt)),23)
        work='src/worker/worker.py'
        model=Mock(spec=['chat'])
        def answer(session,packet,max_tokens):
            m=re.search(r'-spec-(\d+)-',session)
            self.assertIsNotNone(m,'Do not ask the model to fix duplicate filenames')
            i=int(m[1])
            file=work if i in (9,10) else f'src/unit_{i}.py'
            return json.dumps({'files':[{'path':file,'description':f'Implement independent functionality {i}'}]})
        model.chat.side_effect=answer
        review=Mock()
        for req in (37,38):
            with patch.object(self.index,'inherit_exact_progress',side_effect=AssertionError('fresh request reuses old work')):
                output,_=generate_indexed_plan(model,self.index,req,'fresh',prompt,self.project,
                    hierarchy=self.hierarchy,chat_id=self.chat,reviewer=review)
            self.assertEqual(json.loads(output)['hierarchy_ready']['sections_reviewed'],23)
            first=self.hierarchy.milestone(self.index,req,prompt,1)
            steps=first['master_steps']
            self.assertEqual(len(steps),len({s['path'].casefold() for s in steps}))
            recovered='src/worker/worker_section_11.py'
            self.assertEqual(declared_dependencies(steps)[work],(recovered,))
            self.assertIn('functionality 10',next(s for s in steps if s['path']==recovered)['description'])
            job=self.jobs.submit_approved_milestone_build(first['project'],first['chat_id'],first['scope_prompt'],
                first['steps'],first['approval_key'],master_prompt=prompt,master_steps=steps)
            self.assertEqual(self.jobs.get(job)['state'],'queued')
        self.assertEqual(model.chat.call_count,46)
        self.assertEqual(review.call_count,50)

    def test_deterministic_split_will_not_move_named_or_structurally_linked_file(self):
        from deepthort_local.indexed_file_ownership import _deterministic_revisions
        steps=[{'path':'src/shared.py','description':f'Implement duty {i}'} for i in range(2)]
        rows=[(i,i*3200,(i+1)*3200,'digest',1,json.dumps([s])) for i,s in enumerate(steps)]
        owners=list(zip(rows,steps))
        paths={'src/shared.py':owners}
        self.assertIsNone(_deterministic_revisions(owners,rows,paths,self.project,
            'The file shall be src/shared.py.',{}))
        self.assertIsNone(_deterministic_revisions(owners,rows,paths,self.project,
            self.original,{'src/shared.py':steps[0]}))
        folder=self.project/'src';folder.mkdir()
        (folder/'shared_section_2.py').write_text('Existing work')
        self.assertIsNone(_deterministic_revisions(owners,rows,paths,self.project,self.original,{}))

    def test_ownership_repair_keeps_prior_reviews_after_rejections_and_restart(self):
        from deepthort_local.specification_library import generate_indexed_plan
        from types import SimpleNamespace
        self._populate([[{'path':'src/main.py','description':f'Different duties in component {i}'}]
                        for i in range(4)])
        old=self.index._verified_rows(self.req,self.original)
        calls=[]
        def generate(*args,**kwargs):
            calls.append(args)
            return json.dumps({'files':[{'path':'src/other.py','description':'Unknown component'}]})
        def deny(steps,exact):
            raise PlanError('Sentinel rejected changed requirements')
        for _ in range(2):
            reopened=SpecificationIndex(self.index.path)
            with self.assertRaisesRegex(PlanError,'ownership repair exhausted'):
                generate_indexed_plan(SimpleNamespace(chat=generate),reopened,self.req,
                    'fixture',self.original,self.project,hierarchy=self.hierarchy,chat_id=self.chat,
                    reviewer=deny,section_attempt_limit=2)
            self.assertEqual(reopened._verified_rows(self.req,self.original),old)
            self.assertFalse(self.hierarchy.has_roadmap(self.req))
        self.assertEqual(len(calls),2)

    def test_shared_file_with_too_many_requirements_blocks_approval(self):
        same={'path':'src/common.py','description':'Provide shared implementation for every requirement'}
        self._populate([[same] for _ in range(4)])
        with self.assertRaisesRegex(PlanError,'reconcile or split'):
            self.hierarchy.prepare(self.index,self.req,self.original,
                                   self.project,chat_id=self.chat)

    def test_approval_must_reference_correct_master_step(self):
        self._roadmap()
        m=self.hierarchy.milestone(self.index,self.req,self.original,1)
        with self.assertRaisesRegex(ValueError,'does not belong'):
            self.jobs.submit_approved_milestone_build(m['project'],m['chat_id'],
                m['scope_prompt'],[{'path':'evil.py','description':'Wrong file'}],
                m['approval_key'],master_prompt=self.original,master_steps=m['master_steps'])

    def test_repeated_key_with_different_scope_rejected(self):
        self._roadmap()
        m=self.hierarchy.milestone(self.index,self.req,self.original,1)
        self._approve_first()
        with self.assertRaisesRegex(ValueError,'different milestone'):
            self.jobs.submit_approved_milestone_build(m['project'],m['chat_id'],
                m['scope_prompt']+'Alteration',m['steps'],m['approval_key'],
                master_prompt=self.original,master_steps=m['master_steps'])

    def test_no_unapproved_work_on_generate_indexed_plan(self):
        # Responses are authored by a scripted model, never canned fallback files.
        model=Mock()
        model.completed_exchange=None
        model.chat.side_effect=[json.dumps({'files':[{'path':f'src/module{i}.py',
                         'description':f'Implement module {i} with tests'}]}) for i in range(1,5)]
        response,steps=generate_indexed_plan(model,self.index,self.req,'s',self.original,
                            self.project,max_rounds=40,hierarchy=self.hierarchy,chat_id=self.chat)
        self.assertEqual(steps,[])
        self.assertIn('hierarchy_ready',json.loads(response))
        self.assertIsNone(self.jobs.next_any_queued())
        self.assertEqual(model.chat.call_count,4)

    def test_indexed_recovery_survives_restart_and_uses_alternate_role(self):
        original='Build a small utility to preserve an exact file format.'
        ident=98
        calls=[]
        class Client:
            def chat(self,session,prompt,max_tokens):
                calls.append(('janus',session,prompt,max_tokens))
                return '{"files":['
            def chat_as(self,role,session,prompt,max_tokens):
                calls.append((role,session,prompt,max_tokens))
                return json.dumps({'files':[{'path':'src/utility.py','description':'Preserve exact file format'}]})
        model=Client()
        review=Mock()
        for _ in range(2):
            with self.assertRaisesRegex(PlanError,'stored without truncation'):
                generate_indexed_plan(model,SpecificationIndex(self.index.path),ident,'recovery',original,
                                      self.project,max_rounds=1,reviewer=review)
        self.assertEqual(self.index.status(ident,original)['reviewed'],0)
        review.assert_not_called()
        self.assertNotEqual(calls[0][2],calls[1][2])
        self.assertGreater(calls[1][3],calls[0][3])
        _,steps=generate_indexed_plan(model,SpecificationIndex(self.index.path),ident,'recovery',original,
                                      self.project,max_rounds=1,reviewer=review)
        self.assertEqual(calls[-1][0],'implementation')
        self.assertTrue(all(original in call[2] for call in calls))
        self.assertEqual(steps,[{'path':'src/utility.py','description':'Preserve exact file format'}])
        review.assert_called_once_with(steps,original)
        self.assertEqual(self.index.status(ident,original)['reviewed'],1)
        self.assertIsNone(self.jobs.next_any_queued())

    def test_no_stale_spurious_project_roadmap(self):
        self._roadmap()
        self.assertIsNone(self.hierarchy.latest_for_chat('other',self.project))
        self.assertIsNone(self.hierarchy.latest_for_chat(self.chat,self.root/'another'))

    def test_scope_rejects_overloaded_shared_file(self):
        self._populate([[{'path':'src/shared.py','description':'Implement both modules with tests'}]]*4)
        with self.assertRaisesRegex(PlanError,'reconcile or split'):
            self.hierarchy.prepare(self.index,self.req,self.original,self.project,
                                   chat_id=self.chat,max_files=1)


    def test_invalid_hierarchy_job_cannot_forge_verification(self):
        self._roadmap()
        good=self.hierarchy.milestone(self.index,self.req,self.original,1)
        wrong=self.jobs.submit_approved_build(
            str(self.project),self.chat,'A separate general programming task',
            [{'path':'src/module1.py','description':'Implement module 1 with tests'}],
            'draft:44')
        # The caller must not attach arbitrary unrelated jobs as milestone proof.
        self.hierarchy.link_job(self.index,self.req,self.original,1,wrong)
        for step in self.jobs.steps(wrong):self.jobs.set_step(step['id'],'saved')
        self.jobs.change(wrong,'complete','Verified: test command exited 0 (test)',allowed=('queued',))
        progress=self.hierarchy.reconcile_jobs(self.index,self.req,self.original,self.jobs)
        self.assertEqual(progress['milestones_verified'],0)

    def test_batched_file_proposals_stay_below_24_file_executor_limit(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);project=p/'workspace';project.mkdir()
            original='Create a program using these design constraints: '+'x'*2800
            index=SpecificationIndex(p/'spec.sqlite3');index.index(1,original)
            rows=index._verified_rows(1,original)
            self.assertEqual(len(rows),1)
            proposed=[{'path':f'src/file_{n:02}.py','description':f'Implement module {n} with tests'}
                      for n in range(24)]
            index.save_response(1,original,0,json.dumps({'files':proposed}),project=project)
            store=HierarchicalPlanStore(p/'h.sqlite3')
            status=store.prepare(index,1,original,project,chat_id='chat',max_files=12)
            self.assertEqual(status['milestones_total'],2)
            self.assertEqual(len(store.milestone(index,1,original,1)['steps']),12)
            self.assertEqual(len(store.milestone(index,1,original,2)['steps']),12)

    def test_ordinary_overflow_handoff_keeps_all_files_and_exact_source(self):
        from deepthort_local.agent_plan import IndexedPlanRequired,build_plan_prompt,generate_model_plan
        from deepthort_local.plan_continuation import PlanContinuation
        original='Create a modular Python utility with thirty independent components.'
        candidates=[{'path':f'part_{i:02d}.py','description':f'Implement component {i}'} for i in range(30)]
        client=Mock()
        client.completed_exchange.return_value=None
        client.chat.return_value=json.dumps({'files':candidates})
        reviews=[]
        def review(items,section=''):
            reviews.append((items,section))
        prompt=build_plan_prompt(original)
        with self.assertRaises(IndexedPlanRequired) as handoff:
            generate_model_plan(client,'ordinary',original,self.project,prompt,
                allow_indexed=True,continuation=PlanContinuation(self.root),reviewer=review)
        client.chat.reset_mock()
        answer,steps=generate_indexed_plan(client,self.index,29,'indexed',original,self.project,
            hierarchy=self.hierarchy,chat_id=self.chat,reviewer=review,
            handoff_steps=handoff.exception.steps)
        self.assertIn('hierarchy_ready',json.loads(answer))
        self.assertEqual(steps,[])
        self.assertEqual(self.index.merged_steps(29,original),candidates)
        self.assertEqual(self.index.status(29,original)['pending'],0)
        self.assertEqual([items[0] for items,section in reviews if section==original],candidates)
        self.assertEqual(self.jobs.items(str(self.project)),[])
        status=self.hierarchy.status(self.index,29,original)
        self.assertGreater(status['milestones_total'],1)
        self.assertEqual(self.hierarchy.milestone(self.index,29,original,1)['master_steps'],candidates)
        # Same exact durable handoff after restart requires no further inference.
        self.index=SpecificationIndex(self.index.path)
        self.hierarchy=HierarchicalPlanStore(self.hierarchy.path)
        answer2,_=generate_indexed_plan(client,self.index,29,'indexed',original,self.project,
            hierarchy=self.hierarchy,chat_id=self.chat,reviewer=review)
        self.assertEqual(json.loads(answer2),json.loads(answer))
        client.chat.assert_not_called()

    def test_handoff_requires_review_and_retains_rejected_candidates(self):
        original='Implement a modular utility.'
        candidates=[{'path':f'part_{i}.py','description':f'Implement component {i}'} for i in range(25)]
        def reject(items,section):
            raise PlanError('Independent review rejected candidate')
        with self.assertRaisesRegex(PlanError,'Independent review rejected'):
            generate_indexed_plan(Mock(),self.index,30,'handoff',original,self.project,
                hierarchy=self.hierarchy,chat_id=self.chat,reviewer=reject,handoff_steps=candidates)
        self.assertEqual(self.index.handoff_candidates(30,original,self.project,self.chat),candidates)
        self.assertEqual(self.index.status(30,original)['reviewed'],0)
        self.assertFalse(self.hierarchy.has_roadmap(30))
        with self.assertRaises(PlanError):
            self.index.handoff_candidates(30,original,self.project,'other-chat')
        self.assertEqual(self.jobs.items(str(self.project)),[])

    def test_multisection_handoff_never_silently_discards_unmapped_candidates(self):
        original='Create a modular utility.\n'+('Preserve every component requirement.\n'*95)
        candidates=[{'path':f'part_{i}.py','description':f'Implement component {i}'} for i in range(25)]
        model=Mock()
        model.completed_exchange.return_value=None
        model.chat.return_value=json.dumps({'files':[candidates[0]]})
        with self.assertRaisesRegex(PlanError,'unresolved ordinary candidate'):
            generate_indexed_plan(model,self.index,31,'multi-handoff',original,self.project,
                hierarchy=self.hierarchy,chat_id=self.chat,reviewer=lambda *_:None,
                handoff_steps=candidates)
        self.assertGreater(self.index.status(31,original)['sections'],1)
        self.assertEqual(self.index.handoff_candidates(31,original,self.project,self.chat),candidates)
        self.assertFalse(self.hierarchy.has_roadmap(31))
        self.assertEqual(self.jobs.items(str(self.project)),[])

    def test_25_files_spanning_sections_no_longer_hit_single_plan_cap(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td); project=p/'workspace';project.mkdir()
            original=''.join(f'Scope {i}: '+'a'*3100+'\n' for i in range(26))
            index=SpecificationIndex(p/'spec.sqlite3')
            index.index(1,original)
            total=index.status(1,original)['sections']
            self.assertGreater(total,24)
            model=Mock();model.completed_exchange=None
            model.chat.side_effect=[json.dumps({'files':[{'path':f'src/{i:03}.py',
                  'description':f'Implement system {i} and validate it'}]}) for i in range(total)]
            hierarchy=HierarchicalPlanStore(p/'h.sqlite3')
            answer,files=generate_indexed_plan(model,index,1,'session',original,project,
                max_rounds=40,hierarchy=hierarchy,chat_id='chat')
            roadmap=json.loads(answer)['hierarchy_ready']
            self.assertGreater(roadmap['milestones_total'],1)
            self.assertEqual(files,[])
            self.assertEqual(len(hierarchy.coverage(index,1,original)),total)
            self.assertTrue(all(len(hierarchy.milestone(index,1,original,i)['steps'])<=24
                           for i in range(1,roadmap['milestones_total']+1)))

    def test_model_description_changed_after_roadmap_is_rejected(self):
        self._roadmap()
        with closing(sqlite3.connect(self.index.path)) as db, db:
            db.execute('UPDATE specification_sections SET steps_json=? WHERE request_id=? AND ordinal=1',
                (json.dumps([{'path':'src/module2.py','description':'Rewritten unapproved intent'}]),self.req))
        with self.assertRaisesRegex(PlanError,'stale'):
            self.hierarchy.status(self.index,self.req,self.original)

    def test_approval_requires_aggregate_android_game_plan(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);project=p/'game';project.mkdir()
            original='Create an Android game for galaxy sector simulation and an interactive map UI. '+'x'*2700
            index=SpecificationIndex(p/'spec.sqlite3');index.index(1,original)
            index.save_response(1,original,0,json.dumps({'files':[
                {'path':'README.md','description':'Describe future features'}]}),project=project)
            h=HierarchicalPlanStore(p/'h.sqlite3')
            with self.assertRaisesRegex(PlanError,'Game plan is incomplete'):
                h.prepare(index,1,original,project,chat_id='chat')

    def test_no_stage_can_be_approved_from_a_different_chat(self):
        self._roadmap()
        with self.assertRaisesRegex(PlanError,'does not match'):
            self.hierarchy.prepare(self.index,self.req,self.original,self.project,chat_id='another')

    def test_faction_command_inspired_by_x4_is_android_game_not_x4_extension(self):
        from deepthort_local.agent_plan import project_kind,validate_project_plan
        request=('Build Faction Command as a complete Android game inspired by X4. '
                 'Include sector simulation, station management, a touch map UI, '
                 'Gradle build, deterministic tests and APK packaging.')
        self.assertEqual(project_kind(request),'android_game')
        files=[
            {'path':'app/src/main/AndroidManifest.xml','description':'Configure Android build and application lifecycle'},
            {'path':'app/src/main/java/world/Sectors.kt','description':'Implement galaxy sectors and economy simulation gameplay'},
            {'path':'app/src/main/java/world/MapScreen.kt','description':'Implement game touch map screen interface'},
            {'path':'app/src/test/java/world/SectorsTest.kt','description':'Implement deterministic automated acceptance tests'},
        ]
        self.assertEqual(validate_project_plan(files,request),files)

    def test_unsafe_model_path_rejected(self):
        unsafe=[[{'path':'../outside.py','description':'Write outside workspace'}]]*4
        with self.assertRaises(ValueError):
            self._populate(unsafe)


if __name__=='__main__':
    unittest.main()
