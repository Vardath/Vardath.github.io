"""Additional independently timed installed scheduler case, using only synthetic data."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
from unittest.mock import Mock, patch

def require(condition, reason):
    if not condition: raise ValueError(reason)

def varied_scheduler():
    from deepthort_local.conversation_workflow import ConversationStore
    from deepthort_local.scheduled_tasks import ScheduledTasks
    from deepthort_local.scheduled_tasks_dialog import conversation_intent,offer_from_chat
    phrases=('Review greenhouse readings every 17 minutes',
             'Send aquarium log every 3 hours',
             'Monitor seed trials every 2 days',
             'Check archive integrity every 2 weeks',
             'Please schedule a task to review inventory every 17 minutes')
    for phrase,interval in zip(phrases,(1020,10800,172800,1209600,1020)):
        spec=conversation_intent(phrase)
        require(spec and spec['interval_seconds']==interval,'Invalid numeric recurrence')
    for phrase in ('Can you review readings every 17 minutes?', 'The pump runs every 17 minutes'):
        require(conversation_intent(phrase) is None,'Nonrequest scheduled')
    # Fixed-offset arithmetic independent of scheduler, using non-UTC UI receipt.
    epoch=int(datetime(2027,1,2,12,0,tzinfo=timezone.utc).timestamp())
    due=epoch+7*60;interval=17*60
    original='Review greenhouse readings every 17 minutes starting in 7 minutes'
    local=datetime.fromtimestamp(due,timezone(timedelta(hours=10)))
    observed=dict(due_utc=due,local_iso=local.isoformat(),zone='Australia/Brisbane',base_utc=epoch,phrase='in 7 minutes')
    task='Review greenhouse readings'
    project='greenhouse-fixture';chat='notes'
    with tempfile.TemporaryDirectory(prefix='cobble-varied-scheduler-') as td:
        path=Path(td)/'conversations.sqlite3'
        app=Mock();app.attachments=[];app.imported_spec_source=None
        app._project_key.return_value=project;app.current_chat=chat
        app.chats.list.return_value=[(chat,'Greenhouse')]
        app.scheduled_tasks=ScheduledTasks(ConversationStore(path))
        for approved in (False,True):
            with patch('deepthort_local.scheduled_tasks_dialog.time.time',return_value=epoch), \
                 patch('deepthort_local.scheduled_tasks_dialog.simpledialog.askstring',return_value=observed['zone']), \
                 patch('deepthort_local.intelligence_temporal.preview',return_value=observed), \
                 patch('deepthort_local.scheduled_tasks_dialog.messagebox.askyesno',return_value=approved):
                require(offer_from_chat(app,original),'Scheduling intent not recognized')
                require(len(app.scheduled_tasks.rows(project,chat))==int(approved),'Consent handling failed')
        store=ConversationStore(path);reopened=ScheduledTasks(store)
        row=reopened.rows(project,chat)[0];ident=row['id']
        require((row['prompt'],row['interval_seconds'],row['due_utc'],row['original_request'])==(task,interval,due,original),'Persisted recurrence differs')
        require(json.loads(row['time_interpretation'])==observed,'Confirmed local time not retained')
        require(reopened.release_due(project,[chat],now=due-1,enabled=True) is None,'Premature release')
        require(reopened.release_due(project,[chat],now=due,enabled=False) is None,'Disabled release')
        require(reopened.release_due('unrelated',[chat],now=due,enabled=True) is None,'Wrong project released')
        require(reopened.release_due(project,['unrelated'],now=due,enabled=True) is None,'Wrong chat released')
        # Emulate downtime of three full intervals plus 37 seconds: only one
        # occurrence, next due anchored to original cadence (not now+interval).
        late=due+3*interval+37;next_due=due+4*interval
        with ThreadPoolExecutor(max_workers=6) as pool:
            receipts=[r for r in pool.map(lambda _:reopened.release_due(project,[chat],now=late,enabled=True),range(6)) if r]
        require(len(receipts)==1,'Duplicate or absent late release')
        r=receipts[0];request=r['request_id']
        require(r['due_utc']==due and r['next_due_utc']==next_due and store.get(request)['prompt']==task,'Missed occurrence coalescing incorrect')
        require(reopened.release_due(project,[chat],now=next_due,enabled=True) is None,'Overlapping pending request released')
        require(store.change(request,'responded','Synthetic response complete','Readings logged',allowed={'pending'}),'Could not complete fixture response')
        reopened=ScheduledTasks(ConversationStore(path))
        require(reopened.pause(ident,project,chat,now=next_due-1),'Pause failed')
        require(reopened.release_due(project,[chat],now=next_due,enabled=True) is None,'Paused schedule released')
        require(reopened.resume(ident,project,chat,now=next_due),'Resume failed')
        second=reopened.release_due(project,[chat],now=next_due,enabled=True)
        require(second and second['request_id']!=request and second['next_due_utc']==next_due+interval,'Resumed recurrence incorrect')
        require(len(reopened.occurrences(ident,project,chat))==2,'Wrong occurrence history')
        require(reopened.cancel(ident,project,chat,now=next_due+1),'Cancel failed')
        require(ScheduledTasks(ConversationStore(path)).release_due(project,[chat],now=next_due+interval,enabled=True) is None,'Cancelled recurrence ran')
    return dict(status='passed',fixture_profile='varied',phrases=len(phrases),interval_seconds=interval,
                actual_admissions=2,reopened=True,cancelled=True,decline_respected=True,
                missed_coalesced=True,scope_isolation=True,pause_resume=True,overlap_blocked=True,
                original_offset='+10:00',first_due=due,second_due=next_due,ui_and_time_fixture=True,
                whole_release_verified=False)
