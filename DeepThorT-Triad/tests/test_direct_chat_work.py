import tempfile
import unittest
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch
from deepthort_local import direct_chat_work as direct, project_authority as authority
from deepthort_local.conversation_workflow import ConversationStore
from deepthort_local.job_queue import JobStore

class DirectChatWorkTests(unittest.TestCase):
    def test_explicit_small_local_build_chooses_new_directory(self):
        self.assertTrue(direct.fresh_request('Build a simple app to track books'))
        for raw in ('Explain how to build an app','Do not build an app','Make a new game',
                    'Build an app and upload it','Build an app in D:\\Other'):
            self.assertFalse(direct.fresh_request(raw))
        with tempfile.TemporaryDirectory() as folder:
            one=direct.new_workspace(folder);two=direct.new_workspace(folder)
            self.assertNotEqual(one,two)
            self.assertEqual(one.parent,Path(folder).resolve()/'projects'/'chat-work')
            self.assertEqual(list(one.iterdir()),[])

    def test_only_composer_intent_queues_bound_source_without_running_code(self):
        from desktop_app import DeepThorTDesktop
        with tempfile.TemporaryDirectory() as folder:
            base=Path(folder);state=base/'state'
            workspace=direct.new_workspace(base)
            conv=ConversationStore(state/'conversations.sqlite3')
            jobs=JobStore(state/'jobs.sqlite3')
            prompt='Build a simple app to track books'
            normal=conv.submit('normal',str(workspace),'draft_plan',prompt)
            self.assertFalse(conv.direct_source(conv.get(normal)))
            with self.assertRaises(ValueError):
                conv.submit('bad',str(workspace),'draft_plan',prompt,direct_source=True)
            ident=conv.submit('from-user',str(workspace),'draft_plan',prompt,independent=True,direct_source=True)
            req=conv.get(ident)
            self.assertTrue(conv.direct_source(req))
            self.assertFalse(conv.direct_source(dict(req,prompt='Modified brief')))
            steps=[{'path':'main.py','description':'Implement the book catalogue entry point and list view'}]
            draft=conv.save_draft(ident,steps)
            grants=state/'project-grants'
            app=SimpleNamespace(conversations=conv,jobs=jobs,_project_work_is_enabled=lambda:True,_log=Mock(),
                                _refresh_jobs=Mock(),_grant_project_job=lambda j,source_only:
                                     authority.issue_grant(grants,jobs.get(j),jobs.steps(j),source_only=source_only))
            with patch('desktop_app.STATE',state):
                jobid=DeepThorTDesktop._commit_direct_source(app,req,draft,steps)
            self.assertEqual(conv.draft(draft)['queued_job_id'],jobid)
            self.assertTrue(authority.is_source_only(grants,jobid))
            self.assertTrue(jobs.change(jobid,'running','fixture',allowed=('queued',)))
            job=jobs.get(jobid);rows=jobs.steps(jobid)
            authority.authorize_file(grants,job,rows,rows[0],enabled=True)
            dest=workspace/'main.py'
            dest.write_text('raise RuntimeError("must not execute")','utf-8')
            authority.record_file(grants,job,rows,rows[0],enabled=True)
            jobs.set_step(rows[0]['id'],'saved','fixture')
            self.assertEqual(direct.static_checks(workspace,steps),(1,[]))
            with self.assertRaisesRegex(ValueError,'did not authorize test-driven repair'):
                authority.authorize_repair(grants,job,rows,rows[0],enabled=True)
            jobs.change(jobid,'waiting_verification','fixture')
            with self.assertRaisesRegex(ValueError,'did not authorize executing'):
                authority.authorize_test(grants,jobs.get(jobid),jobs.steps(jobid),
                    [sys.executable,'-m','unittest','discover'],enabled=True)
            with self.assertRaises(ValueError):
                direct.preflight(workspace,[{'path':'side-effect.cmd'}])

    def test_separate_rebuild_starts_checkout_without_any_picker_or_draft_dialog(self):
        from desktop_app import DeepThorTDesktop
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)/'Cobble';root.mkdir()
            destination=root.parent/'CobbleUpgraded'
            mock=SimpleNamespace(_project_work_is_enabled=lambda:True,
                                 _direct_chat_notice=Mock(return_value=42),_run_github_self_update=Mock())
            with (patch('desktop_app.ROOT',root),patch('desktop_app.STATE',root/'state'),
                  patch('desktop_app.messagebox.askyesno',side_effect=AssertionError('no dialog')),
                  patch('desktop_app.filedialog.askdirectory',side_effect=AssertionError('no picker'))):
                DeepThorTDesktop._offer_separate_rebuild(mock,'original user brief',str(root),str(destination))
            mock._run_github_self_update.assert_called_once_with(brief='original user brief',
                workspace=(str(root),str(destination)),direct_request=42)
            self.assertFalse(destination.exists())

    def test_rebuild_job_is_reachable_from_initiating_chat(self):
        with tempfile.TemporaryDirectory() as folder:
            store=ConversationStore(Path(folder)/'conversation.sqlite')
            owner=store.submit('original','older-copy','chat','Rebuild here.')
            store.change(owner,'responded','Separate workspace result',response='Preparing')
            work=store.submit('separate','named-project','draft_plan','Rebuild here.\n\nScope notes',
                              independent=True,direct_source=True)
            direct.link_origin(store,owner,work)
            self.assertTrue(direct.publish_origin_job(store,store.get(work),5))
            self.assertIn('Open job 5',store.get(owner)['response'])
            self.assertIn('named-project',store.get(owner)['response'])
            self.assertFalse(direct.publish_origin_job(store,store.get(work),6))

    def test_exhausted_rebuild_is_saved_in_initiating_chat_even_if_another_chat_is_active(self):
        from desktop_app import DeepThorTDesktop
        from deepthort_local.sentinel_rebuild_plan import RebuildPlanExhausted
        with tempfile.TemporaryDirectory() as folder:
            store=ConversationStore(Path(folder)/'conversation.sqlite')
            owner=store.submit('original','older-copy','chat','Rebuild here.')
            store.change(owner,'responded','Separate workspace result',response='Preparing')
            work=store.submit('separate','named-project','draft_plan','Rebuild here.\n\nScope notes',
                              independent=True,direct_source=True)
            direct.link_origin(store,owner,work)
            store.change(work,'running','Planning')
            app=SimpleNamespace(conversations=store,active_conversation=900,
                current_chat='other',_log=Mock(),_reload_chat=Mock())
            message=str(RebuildPlanExhausted('Missing installer verification'))
            DeepThorTDesktop._conversation_error(app,work,message,rebuild_exhausted=True)
            self.assertEqual(store.get(work)['state'],'failed')
            self.assertEqual(store.get(owner)['response'],message)
            self.assertIn('No source job was queued',message)
            self.assertEqual(app.active_conversation,900)
            self.assertFalse(direct.publish_origin_job(store,store.get(work),8))

    def test_pinned_rebuild_audit_retries_false_packaging_blocker(self):
        from deepthort_local import github_self_workspace as checkout
        from deepthort_local.project_assignments import ProjectRoleClient
        from deepthort_local.worker_reports import WorkerReport
        with tempfile.TemporaryDirectory() as folder:
            base=Path(folder).resolve();live=base/'Cobble';live.mkdir()
            state=live/'state';state.mkdir()
            work=base/'CobbleUpgraded';work.mkdir()
            rows={'desktop_app.py':b'# fixture\nself._commit_direct_source(req, draft, steps)\n','START COBBLE.cmd':b'@echo off\n',
                  'deepthort_local/installer_project.py':b'"""Generate installer source only."""\n'}
            for n,raw in rows.items():
                p=live/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
            pins={n:{'size':len(raw),'git_sha':checkout.git_blob(raw)} for n,raw in rows.items()}
            with patch.object(checkout,'source_tree',return_value=('a'*40,'b'*40,pins)):
                checkout.prepare_direct(live,state,live,work)
            step={'path':'source_analysis.txt','description':'Initial analysis of Cobble source and documentation'}
            context=direct.rebuild_audit_context(live,state,work,step)
            self.assertIn('not a compiled installer',context)
            self.assertIn('START COBBLE.cmd',context)
            self.assertIn('2: self._commit_direct_source(req, draft, steps)',context)
            (work/'desktop_app.py').write_text('self._commit_direct_source(altered)',encoding='utf-8')
            self.assertNotIn('_commit_direct_source(',direct.rebuild_audit_context(live,state,work,step))
            no_start=direct.rebuild_audit_context(live,state,work,step,exclude={'start cobble.cmd'})
            self.assertNotIn('START COBBLE.cmd',no_start)
            (work/'deepthort_local'/'installer_project.py').write_text('changed local source','utf-8')
            self.assertNotIn('existing installer tool',direct.rebuild_audit_context(live,state,work,step))
            self.assertFalse(direct.rebuild_audit_context(live,state,work,
                {'path':'build.py','description':'Implement executable packaging'}))
            self.assertFalse(direct.rebuild_audit_context(live,state,base,step))
            blocked='DEEPTHORT_WORKER_REPORT: {"kind":"missing_dependency","need":"Windows installer and executable generation capability","reason":"No packager"}'
            actual='DEEPTHORT_WORKER_REPORT: {"kind":"evidence_gap","need":"Versioned integration documentation","reason":"Required source was not included"}'
            recorder=Mock()
            model=Mock()
            model.chat_as.side_effect=[blocked,'Source audit; binary packaging remains unverified.',actual]
            worker=ProjectRoleClient(model,{'assignee':'implementation'},report=recorder,handoff=context,
                resolve=lambda report,budget:direct.audit_report_retry(report,context,budget))
            brief='Audit the source, then deliver a Windows installer and executable.'
            self.assertEqual(worker.chat('audit',brief),'Source audit; binary packaging remains unverified.')
            self.assertIn(brief,model.chat_as.call_args_list[1].args[2])
            self.assertIn('No compiler or installer needs to run',model.chat_as.call_args_list[1].args[2])
            recorder.assert_not_called()
            with self.assertRaises(WorkerReport):worker.chat('audit',brief)
            self.assertEqual(model.chat_as.call_count,3)
            recorder.assert_called_once()
