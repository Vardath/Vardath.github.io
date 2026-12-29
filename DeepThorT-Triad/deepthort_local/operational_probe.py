"""Installed workflow diagnostics using production entry points and isolated state.

Only synthetic fixtures are submitted. No generated code is executed, no live
project is queued or modified, and no live application update is installed.
"""
import json
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from .agent_plan import generate_model_plan, build_plan_prompt, PlanError
from .client import LocalModelClient
from .conversation_workflow import ConversationStore
from .job_queue import JobStore
from .reasoning_council import ReasoningCouncil
from .specification_guard import inspect_proposal
from .triad_acceptance import resident_roles

SPEC='Create exactly one file, settings.json, containing a JSON object with integer count equal to 7. Do not add other files.'

def planning(health,pid,cancelled,notify=lambda message:None,client_factory=LocalModelClient):
    stages={}
    def result(status,detail):
        return {'status':status,'detail':detail,'evidence':{'production_stages':stages}}
    try:
        initial=health();roles=resident_roles(initial,pid)
        if any(m.get('busy') for m in roles.values()):return result('inconclusive','Real inference is active')
        with tempfile.TemporaryDirectory(prefix='triad-installed-planning-') as folder:
            root=Path(folder);project=root/'project';project.mkdir()
            state=root/'state';state.mkdir()
            chat='diagnostic-planning'
            conversations=ConversationStore(state/'conversations.sqlite3')
            jobs=JobStore(state/'jobs.sqlite3')
            client=client_factory(state/'sessions.sqlite3',role='janus',timeout=180)
            council=ReasoningCouncil(state/'council.sqlite3')
            ident=conversations.submit(chat,str(project),'draft_plan',SPEC)
            if not conversations.change(ident,'running','Synthetic diagnostic',allowed=('pending',)):
                raise ValueError('Conversation dispatch failed')
            def review(items):
                for item in items:
                    if cancelled():raise PlanError('Diagnostic stopped')
                    notify('Sentinel reviewing JANUS file intent')
                    receipt=inspect_proposal(council,client,original=SPEC,project=project,
                        session='diagnostic-plan-review',focus=item['path'],proposal=json.dumps(item),
                        cancelled=cancelled)
                    stages['sentinel']={'status':'passed' if receipt['accepted'] else 'failed',
                        'verdict':receipt.get('verdict'),'response_chars':receipt.get('response_chars')}
                    if not receipt['accepted']:raise PlanError('Independent plan review rejected')
            notify('JANUS production planner')
            answer,steps=generate_model_plan(client,'diagnostic-plan',SPEC,project,
                build_plan_prompt(SPEC),max_rounds=2,reviewer=review,cancelled=cancelled,
                stage=notify)
            if [item['path'] for item in steps]!=['settings.json']:
                stages['janus']={'status':'failed','file_count':len(steps)}
                return result('failed','Native plan did not match the exact single-file task')
            stages['janus']={'status':'passed','file_count':len(steps)}
            if cancelled():return result('cancelled','Stopped before synthetic draft approval')
            conversations.change(ident,'responded','Synthetic diagnostic plan',response=answer,allowed=('running',))
            draft=conversations.save_draft(ident,steps)
            if jobs.items(str(project)):raise ValueError('Unapproved plan queued executable work')
            job=jobs.submit_approved_build(str(project),chat,SPEC,steps,approval_key=f'draft:{draft}')
            if not conversations.approve(draft,job):raise ValueError('Synthetic draft approval not persisted')
            if len(JobStore(jobs.path).steps(job))!=1 or ConversationStore(conversations.path).draft(draft)['state']!='approved':
                raise ValueError('Approved job did not survive reopen')
            if list(project.iterdir()):raise ValueError('Planning unexpectedly wrote source')
            stages['queue']={'status':'passed','count':1}
        final=resident_roles(health(),pid)
        if any(final[k]['pid']!=roles[k]['pid'] for k in roles):
            return result('inconclusive','Native worker identity changed during test')
        return result('passed','Real JANUS plan, independent Sentinel review and persisted approval/queue transition passed in isolated state. Job execution not exercised here.')
    except Exception as error:
        import traceback
        frame=traceback.extract_tb(error.__traceback__)[-1]
        stages['error']={'error_type':type(error).__name__,'file':Path(frame.filename).name,'line':frame.lineno}
        return result('cancelled' if cancelled() else 'failed','Native planning or queue path: '+type(error).__name__+' at '+Path(frame.filename).name+':'+str(frame.lineno))

def source_update(cancelled=lambda:False,notify=lambda message:None):
    from . import github_self_workspace as update
    stages={}
    def result(status,detail):
        return {'status':status,'detail':detail,'evidence':{'production_stages':stages}}
    try:
        with tempfile.TemporaryDirectory(prefix='triad-update-diagnostic-') as folder:
            base=Path(folder);root=base/'installed';root.mkdir()
            state=root/'state';state.mkdir()
            workspace=base/'workspace';workspace.mkdir()
            original=b'# fixed diagnostic fixture\nVALUE = 1\n'
            modified=b'# fixed diagnostic fixture\nVALUE = 2\n'
            (root/'desktop_app.py').write_bytes(original)
            (state/'preserve.txt').write_bytes(b'preserve diagnostic state')
            files={'desktop_app.py':{'size':len(original),'git_sha':update.git_blob(original)}}
            if cancelled():return result('cancelled','Stopped')
            notify('Source checkout, verified blob, separate workspace')
            # The tree is a known synthetic fixture; actual GitHub availability
            # is reported separately below, never claimed from this fixture.
            with patch.object(update,'source_tree',return_value=('a'*40,'b'*40,files)):
                update.prepare(root,state,workspace,stage=notify,cancelled=cancelled)
            if (workspace/'desktop_app.py').read_bytes()!=original:raise ValueError('Checkout mismatch')
            stages['checkout_fixture']={'status':'passed'}
            (workspace/'desktop_app.py').write_bytes(modified)
            notify('Review, export, validate update ZIP')
            plan=update.review(root,state,workspace)
            archive=update.export(root,state,plan,base/'update.zip')
            package,diff=update.package_plan(root,archive)
            if 'VALUE = 2' not in diff or (root/'desktop_app.py').read_bytes()!=original:
                raise ValueError('Review or export changed baseline')
            try:update.install(root,state,package,approval=False,idle=lambda:True)
            except PermissionError:pass
            else:raise ValueError('Unapproved fixture installation allowed')
            if cancelled():return result('cancelled','Stopped before isolated installation')
            receipt=update.install(root,state,package,approval=True,idle=lambda:not cancelled())
            if ((root/'desktop_app.py').read_bytes()!=modified or
                (receipt/'baseline'/'desktop_app.py').read_bytes()!=original or
                (state/'preserve.txt').read_bytes()!=b'preserve diagnostic state'):
                raise ValueError('Installed fixture or preserved state mismatch')
            stages['package_install_fixture']={'status':'passed','artifact_sha256':package['package_sha256']}
        if cancelled():return result('cancelled','Stopped')
        notify('Verify actual public GitHub application tree')
        try:
            commit,tree,files=update.source_tree()
            stages['github_tree']={'status':'passed','commit':commit,'count':len(files)}
        except Exception as error:
            stages['github_tree']={'status':'blocked','error_type':type(error).__name__}
            return result('blocked','Isolated checkout, ZIP, installation and backup passed; actual GitHub tree unavailable: '+type(error).__name__)
        return result('passed','Actual GitHub source tree verified; isolated checkout, reviewed ZIP, approved fixture installation, backup and state preservation passed. Running application not modified or restarted.')
    except Exception as error:
        import traceback
        frame=traceback.extract_tb(error.__traceback__)[-1]
        stages['error']={'error_type':type(error).__name__,'file':Path(frame.filename).name,'line':frame.lineno}
        return result('cancelled' if cancelled() else 'failed','Source update path: '+type(error).__name__+' at '+Path(frame.filename).name+':'+str(frame.lineno))
