"""Hosted installed actual receptionist subject review. Only synthetic owner records."""
from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import ExitStack,closing
from unittest.mock import patch
import sqlite3,json,time

def probe(process,health,temp):
    from deepthort_local.memory_observer import MemoryObserver
    from deepthort_local import conversation_memory
    from deepthort_local.permanent_memory import preferred_conversation_refs
    from deepthort_local.reasoning_council import ReasoningCouncil
    from deepthort_local.client import LocalModelClient
    from ci_broker_memory_evidence import snapshots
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
        saved_advice=conversation_memory.advice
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
            'Use Sapphire River as the cosmology theory of 8 name.',
            'It was a tentative hypothesis; an earlier AI suggestion mentioned rotation.','2026-01-03 12:00:00')
        correction=history(project,'historical-jan',
            'Correction: use Amber Gate as the cosmology theory of 8 name, not Sapphire River.',
            'The new tentative label supersedes the old one; this is speculation.','2026-08-03 12:00:00')
        another=history(str(Path(folder)/'other-project'),'historical-other',
            'My cosmology of eight also uses Violet Star as a metaphor.',
            'This was an analogy, not a measurement.','2026-11-03 12:00:00')
        related=history(project,'historical-later',
            'Amber Gate was linked to a silver orchard in the fictional story.',
            'A later related thought.','2026-11-05 12:00:00')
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
        if not all(marker in packet for marker in ('sapphire river','amber gate','violet star','silver orchard')) or '18 flowers' in packet:
            raise RuntimeError('Subject retrieval omitted a retained source or included unrelated numeric terms')
        if not all(marker in answer for marker in ('sapphire','amber','violet','silver orchard')) or not any(term in answer for term in ('correction','instead','replac','supersed','changed','earlier')):
            print('CI_SUBJECT_SYNTHETIC_ANSWER '+answer[:1500],flush=True)
            raise RuntimeError('Native subject reply failed to retain historical labels and correction')
        ledger=list((state/'subject-reviews').glob(f'subject-{ident}-*.sqlite3'))
        if len(ledger)!=1:raise RuntimeError('Subject source ledger missing')
        with closing(sqlite3.connect(ledger[0])) as db,db:
            refs={r[0] for r in db.execute('SELECT ref FROM sources WHERE matched=1')}
            coverage=json.loads(db.execute("SELECT value FROM metadata WHERE key='coverage'").fetchone()[0])
        if refs!={'C'+str(first),'C'+str(correction),'C'+str(another),'C'+str(related)} or not coverage['complete_scan'] or not coverage['complete_model_review'] or coverage.get('alias_sources_added',0)<1:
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
        # Explicit native subject review must have archived actual cited
        # primary records, then a real background Memory selection must use
        # the corrected source in that same historical scope.
        useful=preferred_conversation_refs(app.jobs.path,project,'historical-jan',
            ident+1,conversation_memory.terms('cosmology theory of 8 name'))
        related_useful=preferred_conversation_refs(app.jobs.path,project,'historical-later',
            ident+1,conversation_memory.terms('Amber Gate silver orchard'))
        if correction not in useful or related not in related_useful or not coverage.get('useful_memory_promoted'):
            raise RuntimeError('Native explicit subject review did not promote its corrected source to Useful Memory')
        requested=app.conversations.submit('historical-jan',project,'chat',
            'What is the current name of our cosmology theory of 8?')
        reopened=type(app.conversations)(app.conversations.path)
        packet=conversation_memory._packet(app.jobs.path,requested)
        if not packet or 'C'+str(correction) not in packet['candidates'].preferred_ids:
            raise RuntimeError('Reopened Useful Memory candidate was not preferred')
        if any(r['id'] in ('C'+str(first),'C'+str(another)) for r in packet['candidates']):
            raise RuntimeError('Useful Memory recall offered stale or foreign source')
        council=ReasoningCouncil(state/'useful-native-reasoning.sqlite3')
        client=LocalModelClient(state/'useful-native-sessions.sqlite3',timeout=None)
        worker_calls=[]
        def select(evidence,prompt,tokens):
            worker_calls.append(prompt)
            return council._run(client,role='MEMORY_SELECT',session='observer-useful-'+evidence[:24],
                                evidence_sha=evidence,prompt=prompt,max_tokens=tokens)
        before_memory=health()
        # Pick one exact existing packet; the actual worker ranking, inference,
        # receipt validation and stored delivery are not replaced.
        with closing(sqlite3.connect(conversation_memory._path(app.jobs.path))) as memory_db,memory_db:conversation_memory._ensure(memory_db)
        with patch.object(conversation_memory,'_next',lambda path:conversation_memory._packet(path,requested)):
            body=conversation_memory.run_once(app.jobs.path,select)
        native_memory=snapshots(before_memory,health(),'long_term',generations=1)
        if not body or len(worker_calls)!=1 or [r['id'] for r in body['selected']]!=['C'+str(correction)]:
            raise RuntimeError('Native Memory did not use the exact corrected Useful Memory source')
        advice=saved_advice(app.jobs.path,reopened.get(requested))
        if 'use Amber Gate' not in advice or 'Use Sapphire River as' in advice:
            raise RuntimeError('Reopened conversation did not read the corrected retained source')
        if app.jobs.get(job)!=before or app.active_job!=job:
            raise RuntimeError('Useful Memory operation changed the existing workspace job')
        app.conversations.change(requested,'responded','Synthetic native Memory selection observed',
            response=advice,allowed=('pending',))
        nonliteral=history(project,'nonliteral-history',
            'Electric automobiles used amber paint.','Historical fictional design.','2026-11-06 12:00:00')
        question2='What do you remember about vehicles?'
        composer.insert('1.0',question2)
        next(w for w in composer.master.winfo_children() if w.winfo_class()=='Button' and w.cget('text')=='Send').invoke()
        app.update()
        second=[r for r in app.conversations.thread(chat) if r['prompt']==question2]
        if len(second)!=1 or not app.conversations.discussion_chat(second[0]['id']):
            raise RuntimeError('Nonliteral subject request did not enter dedicated receptionist lane')
        second_id=second[0]['id']
        pending=app.delegations.next_foreground(priority=app._queue_view())
        if pending and pending['id']==second_id:raise ValueError('Pending subject review fell into the normal planner lane')
        app._new_chat();offscreen=app.current_chat
        if offscreen==chat or not app._interactive_chat_tick(app._queue_view()):
            raise RuntimeError('Offscreen subject request did not reach dedicated receptionist')
        deadline=time.monotonic()+900
        while time.monotonic()<deadline:
            app._handle_events();app.update()
            second_saved=app.conversations.get(second_id)
            if second_saved['state']!='running':break
            time.sleep(.08)
        if app.current_chat!=offscreen:raise ValueError('Offscreen recall changed desktop chat selection')
        if second_saved['state']!='responded' or 'amber paint' not in second_saved['response'].casefold():
            raise RuntimeError('Native alternate-term recall did not find the recorded source')
        second_ledger=list((state/'subject-reviews').glob(f'subject-{second_id}-*.sqlite3'))
        if len(second_ledger)!=1:raise RuntimeError('Alternate-term source ledger missing')
        with closing(sqlite3.connect(second_ledger[0])) as db,db:
            second_coverage=json.loads(db.execute("SELECT value FROM metadata WHERE key='coverage'").fetchone()[0])
            second_refs={r[0] for r in db.execute("SELECT ref FROM sources WHERE matched=1")}
        if (not second_coverage.get('generated_search_terms_count') or 'C'+str(nonliteral) not in second_refs
                or nonliteral not in preferred_conversation_refs(app.jobs.path,project,'nonliteral-history',second_id+1,
                    conversation_memory.terms('automobiles')) or app.jobs.get(job)!=before or app.active_job!=job):
            raise RuntimeError('Native alternate-term source/Useful Memory or ongoing job mismatch')
        return {'broker_pid':process.pid,'role':'receptionist','through_desktop_composer':True,
                'conversation_rows_scanned':coverage['conversation_rows_scanned'],'matched_sources':len(refs),
                'native_batches':coverage['batches_completed'],
                'related_source_alias_verified':True,'related_sources_added':coverage['alias_sources_added'],
                'nonliteral_native_recall_verified':True,'nonliteral_generated_search_terms':second_coverage['generated_search_terms_count'],
                'offscreen_subject_recall_verified':True,
                'useful_memory_promoted':coverage['useful_memory_promoted'],
                'useful_memory_reopen_and_native_selector_verified':True,
                'useful_memory_worker_pid':native_memory['memory_worker_pid'],
                'useful_memory_completed_generations':native_memory['completed_generations'],'correction_and_cross_project_labels_verified':True,
                'fixture_job_unchanged':True,'no_team_or_memory_model_route':True,
                'complete_subject_ledger':True,'direct_progress_during_review':True,'local_evidence_view_verified':True,'native_full_team_concurrency_verified':False,'whole_release_verified':False}
