"""Exercise real desktop conversation routing without starting Tk or models."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch
import queue
import desktop_app as app
from deepthort_local.plan_continuation import PlanContinuation


class ImmediateThread:
    def __init__(self,*,target,**kwargs):self.target=target
    def start(self):self.target()


class DesktopPlanningHandoffTests(unittest.TestCase):
    def test_desktop_routes_overflow_to_durable_milestones(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);project=root/'project';project.mkdir()
            project=str(project.resolve())
            original='Create a modular Python utility with thirty independent components.'
            candidates=[{'path':f'part_{i:02d}.py','description':f'Implement component {i}'} for i in range(30)]
            ui=SimpleNamespace(
                conversations=app.ConversationStore(root/'conversations.sqlite3'),
                jobs=app.JobStore(root/'jobs.sqlite3'),
                specifications=app.SpecificationIndex(root/'specification_index.sqlite3'),
                hierarchies=app.HierarchicalPlanStore(root/'hierarchies.sqlite3'),
                plan_continuations=PlanContinuation(root),
                _queue_view=lambda:SimpleNamespace(allowed=lambda _:True),
                _storage_ready=lambda _:True,
                _render_reply_notice=Mock(),_log=Mock(),events=queue.Queue(),
                workflow_drafts=Mock(),tool_learning=Mock(),
                capabilities=Mock(),inspection_exclusions=Mock(),janus=Mock(),
                instruction_inbox=Mock(),disk_gate=Mock(),_quitting=False,
                inventory=None,planner_client=Mock(),client=Mock(),
                _governed_memory=Mock(return_value=''),
                _sentinel_alignment=Mock(return_value={'accepted':True}),
                _planning_council_client=Mock(return_value=None),
                _project_work_is_enabled=lambda:False)
            ui.workflow_drafts.get.return_value=None
            ui.tool_learning.learning_request.return_value=None
            ui.tool_learning.context.return_value=''
            ui.tool_learning.discovery_context.return_value=''
            ui.capabilities.retrieval_context.return_value=''
            ui.capabilities.inspect_project.return_value=dict(files_scanned=0,references_indexed=0,tools_detected=[])
            ui.inspection_exclusions.paths.return_value=[]
            ui.instruction_inbox.planning_checkpoint.return_value=None
            ui.disk_gate.gaming.return_value=True
            ui.planner_client.completed_exchange.return_value=None
            ui.planner_client.historical_plan_exchange.return_value=None
            ui.planner_client.chat.return_value=json.dumps({'files':candidates})
            ident=ui.conversations.submit('test-chat',project,'draft_plan',original)
            with patch.object(app,'ROOT',root),patch.object(app,'STATE',root),patch.object(app,'record'), \
                 patch.object(app.threading,'Thread',ImmediateThread), \
                 patch('deepthort_local.github_self_workspace.lookup',side_effect=ValueError('ordinary workspace')), \
                 patch('deepthort_local.conversation_memory.advice',return_value=''), \
                 patch('deepthort_local.queued_prompt_preparation.advice',return_value=''), \
                 patch('deepthort_local.supervision_policy.record'):
                app.DeepThorTDesktop._execute_conversation(ui,ui.conversations.get(ident))
            events=[]
            while not ui.events.empty():events.append(ui.events.get_nowait())
            self.assertFalse([e for e in events if e[0]=='conversation_error'],events)
            replies=[e for e in events if e[0]=='conversation_reply']
            self.assertEqual(len(replies),1,events)
            self.assertIn('hierarchy_ready',json.loads(replies[0][2]))
            self.assertEqual(ui.specifications.merged_steps(ident,original),candidates)
            self.assertTrue(ui.specifications.has_handoff(ident))
            self.assertTrue(ui.hierarchies.has_roadmap(ident))
            self.assertEqual(ui.jobs.items(project),[])
            self.assertEqual(ui.planner_client.chat.call_count,1)
            self.assertEqual(ui._sentinel_alignment.call_count,60)
            # The second review of each preserved candidate uses the exact
            # original section, not inferred offsets or an inherited approval.
            self.assertTrue(all(c.kwargs['section']==original
                                for c in ui._sentinel_alignment.call_args_list[30:]))


    def test_long_direct_source_review_recovers_then_queues_exact_first_milestone(self):
        from deepthort_local.direct_chat_work import link_origin
        from deepthort_local.mixed_roadmap import MixedRoadmaps,assess
        from deepthort_local.roadmap_runs import manifest,RoadmapRuns
        from deepthort_local.tool_workflows import digest
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder).resolve()
            project=root/'Intended';project.mkdir()
            sidebar=root/'Selected';sidebar.mkdir()
            spec=''.join(f'Feature {i+1}: Implement application behavior. '
                         + ('Detailed acceptance and behavior. '*90)+'\n\n'
                         for i in range(23))
            conversations=app.ConversationStore(root/'conversations.sqlite3')
            jobs=app.JobStore(root/'jobs.sqlite3')
            index=app.SpecificationIndex(root/'specification_index.sqlite3')
            hierarchy=app.HierarchicalPlanStore(root/'hierarchies.sqlite3')
            origin=conversations.submit('origin',str(sidebar),'chat',spec.strip())
            spec=spec.strip()+'\n\nSource only; do not run generated programs.'
            conversations.change(origin,'responded','Separate workspace result',response='Planning')
            ident=conversations.submit('direct',str(project),'draft_plan',spec,
                                       independent=True,direct_source=True)
            link_origin(conversations,origin,ident)
            conversations.change(ident,'running','Reviewing')
            index.index(ident,spec)
            self.assertEqual(index.status(ident,spec)['sections'],23)
            for i in range(23):
                step={'path':'src/main.py' if i in (0,21) else f'src/part_{i:02d}.py',
                      'description':f'Implement feature {i+1}'}
                index.save_response(ident,spec,i,json.dumps({'files':[step]}),project=project)
            writer=Mock(return_value=True)
            ui=SimpleNamespace(conversations=conversations,jobs=jobs,specifications=index,
                hierarchies=hierarchy,mixed_roadmaps=MixedRoadmaps(root/'mixed.sqlite3'),
                roadmap_runs=RoadmapRuns(root/'roadmaps.sqlite3'),tool_workflows=Mock(),project_midi=None,
                _auto_start_if_installed=Mock(),
                _project_work_is_enabled=lambda:True,_grant_project_job=writer,
                _refresh_jobs=Mock(),_reload_chat=Mock(),_set_reply_stage=Mock(),
                _render_reply_notice=Mock(),_log=Mock(),status=Mock(),active_conversation=ident,current_chat='origin')
            ui.tool_workflows.roadmap_members.return_value=[]
            reviewer=Mock()
            client=SimpleNamespace(chat=Mock(return_value=json.dumps({'files':[
                {'path':'src/feature22.py','description':'Implement feature 22'}]})))
            result,_=app.generate_indexed_plan(client,index,ident,'fixture',spec,project,
                                               hierarchy=hierarchy,chat_id='direct',reviewer=reviewer)
            req=conversations.get(ident)
            plan=manifest(hierarchy,index,req)
            _,indexed,_,_=hierarchy._checked(index,ident,spec)
            legacy={'after':0,'goal':'Godot','output':'src/game_logic/glb_package.zip'}
            key=plan['manifest_sha256']
            for ordinal,_,_,section_sha,_,_ in indexed:
                ui.mixed_roadmaps.save_section(ident,key,ordinal,section_sha,
                    [dict(legacy,section=15)] if ordinal==14 else [])
            ui.mixed_roadmaps.save({'request_id':ident,'code_sha':key,'tasks':[
                dict(legacy,id=digest(legacy),sections=[15])]})
            with patch.object(app,'ROOT',root/'Live'),patch.object(app,'STATE',root), \
                 patch('deepthort_local.github_self_workspace.lookup',return_value=None):
                app.DeepThorTDesktop._conversation_reply(ui,ident,result)
                self.assertIn('glb_package.zip',conversations.get(ident)['detail'])
                self.assertEqual(jobs.items(str(project)),[])
                ui.current_chat='direct'
                app.DeepThorTDesktop._retry_conversation(ui)
                self.assertEqual(conversations.get(ident)['state'],'pending')
                self.assertEqual(len(conversations.thread('direct')),1)
                self.assertEqual(manifest(hierarchy,index,req)['manifest_sha256'],key)
                model=SimpleNamespace(_run=Mock(side_effect=[
                    json.dumps({'artifacts':[legacy]}),'{"artifacts":[]}']))
                guard=Mock()
                assess(ui.mixed_roadmaps,hierarchy,index,req,model,None,guard)
                guard.assert_called_once()
                self.assertEqual(guard.call_args.args[2],15)
                self.assertIn('cannot block first source work',model._run.call_args.kwargs['prompt'])
                conversations.change(ident,'running','Artifact section repaired')
                ui.active_conversation=ident
                ui.current_chat='origin'
                app.DeepThorTDesktop._conversation_reply(ui,ident,result)
            client.chat.assert_not_called()
            # Both exact sections independently review the shared candidate.
            self.assertEqual(reviewer.call_count,2)
            from deepthort_local.specification_library import sections
            bounds=sections(spec)
            self.assertEqual({c.args[1] for c in reviewer.call_args_list},
                             {spec[bounds[i][0]:bounds[i][1]] for i in (0,21)})
            owners=[step for step in index.merged_steps(ident,spec) if step['path']=='src/main.py']
            self.assertEqual(len(owners),1)
            self.assertIn('Implement feature 1', owners[0]['description'])
            self.assertIn('depends-on: src/main_section_22.py', owners[0]['description'])
            self.assertTrue(any(step['path']=='src/main_section_22.py' and 'Implement feature 22' in step['description']
                                for step in index.merged_steps(ident,spec)))
            job,=jobs.items(str(project))
            self.assertEqual(job['state'],'queued')
            self.assertEqual(jobs.items(str(sidebar)),[])
            writer.assert_called_once_with(job['id'],source_only=True)
            self.assertIn(f'Job #{job["id"]}',conversations.get(origin)['response'])
            self.assertEqual(hierarchy.status(index,ident,spec)['milestones_queued'],1)
            self.assertFalse(list(project.iterdir()))

    def test_short_complete_game_uses_indexed_mixed_assessment_even_before_execution_enabled(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);project=root/'project';project.mkdir()
            project=str(project.resolve())
            original='Build a complete space strategy game for Android.'
            candidates=[{'path':f'part_{i:02d}.py','description':f'Implement component {i}'} for i in range(30)]
            ui=SimpleNamespace(
                conversations=app.ConversationStore(root/'conversations.sqlite3'),
                jobs=app.JobStore(root/'jobs.sqlite3'),
                specifications=app.SpecificationIndex(root/'specification_index.sqlite3'),
                hierarchies=app.HierarchicalPlanStore(root/'hierarchies.sqlite3'),
                plan_continuations=PlanContinuation(root),
                _queue_view=lambda:SimpleNamespace(allowed=lambda _:True),
                _storage_ready=lambda _:True,
                _render_reply_notice=Mock(),_log=Mock(),events=queue.Queue(),
                workflow_drafts=Mock(),tool_learning=Mock(),
                capabilities=Mock(),inspection_exclusions=Mock(),janus=Mock(),
                instruction_inbox=Mock(),disk_gate=Mock(),_quitting=False,
                inventory=None,planner_client=Mock(),client=Mock(),
                _governed_memory=Mock(return_value=''),
                _sentinel_alignment=Mock(return_value={'accepted':True}),
                _planning_council_client=Mock(return_value=None),
                _project_work_is_enabled=lambda:False)
            ui.workflow_drafts.get.return_value=None
            ui.tool_learning.learning_request.return_value=None
            ui.tool_learning.context.return_value=''
            ui.tool_learning.discovery_context.return_value=''
            ui.capabilities.retrieval_context.return_value=''
            ui.capabilities.inspect_project.return_value=dict(files_scanned=0,references_indexed=0,tools_detected=[])
            ui.inspection_exclusions.paths.return_value=[]
            ui.instruction_inbox.planning_checkpoint.return_value=None
            ui.disk_gate.gaming.return_value=False
            ui.planner_client.completed_exchange.return_value=None
            ui.planner_client.historical_plan_exchange.return_value=None
            ui.planner_client.chat.return_value=json.dumps({'files':candidates})
            ident=ui.conversations.submit('test-chat',project,'draft_plan',original)
            ui.hierarchies=Mock()
            ui.hierarchies.has_roadmap.return_value=True
            ui.mixed_roadmaps=Mock()
            with patch.object(app,'ROOT',root),patch.object(app,'STATE',root),patch.object(app,'record'), \
                 patch.object(app.threading,'Thread',ImmediateThread), \
                 patch('deepthort_local.github_self_workspace.lookup',side_effect=ValueError('ordinary workspace')), \
                 patch.object(app,'generate_indexed_plan',return_value=('{"hierarchy_ready":{}}',[])) as indexed, \
                 patch.object(app,'generate_model_plan') as ordinary, \
                 patch('deepthort_local.mixed_roadmap.assess') as assess:
                app.DeepThorTDesktop._execute_conversation(ui,ui.conversations.get(ident))
            events=[]
            while not ui.events.empty():events.append(ui.events.get_nowait())
            self.assertFalse([e for e in events if e[0]=='conversation_error'],events)
            self.assertEqual(indexed.call_count,1)
            self.assertEqual(indexed.call_args.args[4],original)
            ordinary.assert_not_called()
            assess.assert_called_once()
            self.assertEqual(assess.call_args.args[3]['prompt'],original)
            self.assertEqual(ui.jobs.items(project),[])


if __name__=='__main__':unittest.main()
