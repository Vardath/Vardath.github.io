"""Hosted installed actual receptionist subject review. Only synthetic owner records."""
from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import ExitStack,closing
from unittest.mock import patch
import sqlite3,json,time

def probe(process,health,temp):
    from deepthort_local.memory_observer import MemoryObserver
    from deepthort_local import conversation_memory
    from ci_live_broker_memory import wait_for_broker
    import desktop_app
    wait_for_broker(health,pid=process.pid,alive=lambda:process.poll() is None,stable_front=True)
    with TemporaryDirectory(prefix='cobble-subject-recall-',dir=temp) as folder,ExitStack() as stack:
        state=Path(folder)/'state'
        stack.enter_context(patch.object(desktop_app,'STATE',state))
        stack.enter_context(patch.object(MemoryObserver,'start_duty',lambda *a,**kw:None))
        for name in ('_refresh_inventory','_auto_start_if_installed','_start_sentinel','_start_approved_process_host',
                     '_scheduler','_automatic_tool_tick','_tool_probe_tick','_project_work_tick',
                     '_poll_server','_council_tick','_plain_model_status_tick','_process_snapshot','_refresh_janus_view'):
            stack.enter_context(patch.object(desktop_app.DeepThorTDesktop,name,lambda *a,**kw:None))
        def forbidden(*args,**kw):raise RuntimeError('Subject review must not invoke a team or memory/advisory route')
        stack.enter_context(patch.object(conversation_memory,'advice',forbidden))
        app=desktop_app.DeepThorTDesktop()
        def close():
            app.node=None;app._quit()
        stack.callback(close);app.update();app.node=process;app.node_ready=True;app.last_server_health=health()
        app._new_chat();chat=app.current_chat;project=app._project_key()
        job=app.jobs.submit(project,chat,'plan','Synthetic ongoing verification')
        app.jobs.change(job,'running','Synthetic work record remains unchanged');app.active_job=job
        before=app.jobs.get(job)
        def history(scope,thread,prompt,response,stamp):
            ident=app.conversations.submit(thread,scope,'chat',prompt,discussion=True)
            app.conversations.change(ident,'responded','Synthetic retained discussion',response=response,allowed=('pending',))
            with closing(sqlite3.connect(app.conversations.path)) as db,db:
                db.execute('UPDATE conversation_requests SET created_at=?,updated_at=? WHERE id=?',(stamp,stamp,ident))
            return ident
        first=history(project,'historical-jan',
            'My cosmology theory of 8 used the name Sapphire River. It was a tentative hypothesis.',
            'An earlier AI suggestion mentioned rotation.','2026-01-03 12:00:00')
        correction=history(project,'historical-jan',
            'Correction to my cosmology theory of 8: use Amber Gate instead of Sapphire River. This is still speculation.',
            'The new label supersedes the old one.','2026-08-03 12:00:00')
        another=history(str(Path(folder)/'other-project'),'historical-other',
            'My cosmology of eight also uses Violet Star as a metaphor.',
            'This was an analogy, not a measurement.','2026-11-03 12:00:00')
        for n in range(70):
            history(project,'unrelated-fixture','A separate note about gardening and 18 flowers.','Unrelated.', '2026-09-03 12:00:00')
        # Actual simple workspace Send, no direct queue submission of current request.
        question='Receptionist, review the subject of cosmology and 8'
        composer=app._simple_view.chat.composer;composer.insert('1.0',question)
        next(w for w in composer.master.winfo_children() if w.winfo_class()=='Button' and w.cget('text')=='Send').invoke()
        app.update()
        request=[r for r in app.conversations.thread(chat) if r['prompt']==question]
        if len(request)!=1 or request[0]['state']!='pending' or not app.conversations.discussion_chat(request[0]['id']) or app.conversations.semantic_owner(request[0]):
            raise RuntimeError('Subject review did not enter the dedicated read-only lane')
        ident=request[0]['id'];calls=[];original=app.planner_client.chat_as
        def observe(role,session,prompt,max_tokens=96,*,library_request=None):
            if role!='receptionist' or not session.startswith('subject-recall-') or library_request!=question:
                raise RuntimeError('Subject review attempted a non-receptionist model')
            answer=original(role,session,prompt,max_tokens,library_request=library_request)
            calls.append((role,prompt,answer))
            return answer
        with patch.object(app.planner_client,'chat_as',side_effect=observe):
            if not app._interactive_chat_tick(app._queue_view()):raise RuntimeError('Dedicated receptionist did not claim subject review')
            composer.insert('1.0','Subject review status')
            next(w for w in composer.master.winfo_children() if w.winfo_class()=='Button' and w.cget('text')=='Send').invoke()
            status=app.conversations.thread(chat)[-1]
            if status['state']!='responded' or 'Subject review #' not in status['response'] or not any(word in status['response'] for word in ('scanning','reviewing')):
                raise RuntimeError('Subject review progress did not answer directly during the review')
            deadline=time.monotonic()+900
            while time.monotonic()<deadline:
                app._handle_events();app.update()
                saved=app.conversations.get(ident)
                if saved['state']!='running':break
                time.sleep(.08)
        if saved['state']!='responded' or not calls or saved['response'] not in app._simple_view.chat.transcript.get('1.0','end-1c'):
            raise RuntimeError('Native subject recall did not appear in transcript')
        packet='\n'.join(c[1] for c in calls).casefold();answer='\n'.join(c[2] for c in calls).casefold()
        if not all(marker in packet for marker in ('sapphire river','amber gate','violet star')) or '18 flowers' in packet:
            raise RuntimeError('Subject retrieval omitted a retained source or included unrelated numeric terms')
        if not all(marker in answer for marker in ('sapphire','amber','violet')) or not any(term in answer for term in ('correction','instead','replac','supersed','changed','earlier')):
            print('CI_SUBJECT_SYNTHETIC_ANSWER '+answer[:1500],flush=True)
            raise RuntimeError('Native subject reply failed to retain historical labels and correction')
        ledger=list((state/'subject-reviews').glob(f'subject-{ident}-*.sqlite3'))
        if len(ledger)!=1:raise RuntimeError('Subject source ledger missing')
        with closing(sqlite3.connect(ledger[0])) as db,db:
            refs={r[0] for r in db.execute('SELECT ref FROM sources WHERE matched=1')}
            coverage=json.loads(db.execute("SELECT value FROM metadata WHERE key='coverage'").fetchone()[0])
        if refs!={'C'+str(first),'C'+str(correction),'C'+str(another)} or not coverage['complete_scan'] or not coverage['complete_model_review']:
            raise RuntimeError('Native subject ledger evidence mismatch')
        if len(app.jobs.items(project))!=1 or app.jobs.get(job)!=before or app.active_job!=job:
            raise RuntimeError('Subject review changed the existing job or queued a team task')
        if process.poll() is not None:raise RuntimeError('Existing broker was interrupted')
        composer.insert('1.0','Open subject review evidence')
        next(w for w in composer.master.winfo_children() if w.winfo_class()=='Button' and w.cget('text')=='Send').invoke()
        app.update()
        evidence_response=app.conversations.thread(chat)[-1]
        windows=[w for w in app.winfo_children() if w.winfo_class()=='Toplevel' and 'Subject review evidence' in w.title()]
        if evidence_response['state']!='responded' or not windows or 'Opened the local subject review evidence' not in evidence_response['response']:
            raise RuntimeError('Local subject review evidence did not open in its originating conversation')
        for window in windows:window.destroy()
        return {'broker_pid':process.pid,'role':'receptionist','through_desktop_composer':True,
                'conversation_rows_scanned':coverage['conversation_rows_scanned'],'matched_sources':len(refs),
                'native_batches':coverage['batches_completed'],'correction_and_cross_project_labels_verified':True,
                'fixture_job_unchanged':True,'no_team_or_memory_model_route':True,
                'complete_subject_ledger':True,'direct_progress_during_review':True,'local_evidence_view_verified':True,'native_full_team_concurrency_verified':False,'whole_release_verified':False}
