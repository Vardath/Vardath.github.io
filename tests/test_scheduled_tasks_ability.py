import tempfile
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from deepthort_local.conversation_workflow import ConversationStore
from deepthort_local.scheduled_tasks import ScheduledTasks

class ScheduleTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/'conversations.sqlite3'
        self.c=ConversationStore(self.path);self.s=ScheduledTasks(self.c)
    def create(self,project='p',chat='c',prompt='Review the report.',due=110):
        return self.s.create(project,chat,prompt,due,now=100,user_approved=True)
    def test_due_admission_actual_conversation(self):
        n=self.create()
        self.assertIsNone(self.s.release_due('p',['c'],now=109,enabled=True))
        self.assertIsNone(self.s.release_due('p',['c'],now=110,enabled=False))
        r=self.s.release_due('p',['c'],now=110,enabled=True)
        self.assertEqual(r['schedule_id'],n)
        req=self.c.get(r['request_id'])
        self.assertEqual((req['prompt'],req['mode'],req['state'],req['attachments']),('Review the report.','chat','pending','[]'))
        self.assertEqual(self.s.rows('p','c')[0]['state'],'released')
    def test_restart_and_concurrent_exactly_once(self):
        self.create()
        recovered=ScheduledTasks(ConversationStore(self.path))
        with ThreadPoolExecutor(max_workers=4) as pool:
            receipts=list(pool.map(lambda _:recovered.release_due('p',['c'],now=111,enabled=True),range(4)))
        self.assertEqual(sum(x is not None for x in receipts),1)
        self.assertEqual(len(self.c.thread('c')),1)
    def test_scope_and_cancellation(self):
        n=self.create();other=self.create(chat='other');self.create(project='q')
        self.assertIsNone(self.s.release_due('p',['closed'],now=200,enabled=True))
        self.assertFalse(self.s.cancel(n,'q','c',now=105))
        self.assertTrue(self.s.cancel(n,'p','c',now=105))
        self.assertEqual(self.s.cancel_chat('p','other',now=105),1)
        self.assertIsNone(self.s.release_due('p',['c','other'],now=200,enabled=True))
        self.assertIsNotNone(self.s.release_due('q',['c'],now=200,enabled=True))
    def test_validation_and_authority(self):
        for due in (99,100,253402300800,True):
            with self.assertRaises(ValueError):self.create(due=due)
        with self.assertRaises(ValueError):self.s.create('p','c','run',110,now=100)
        with self.assertRaises(ValueError):self.create(prompt=' ')
        self.assertEqual(self.s.rows('p','c'),[])

    def test_natural_time_preview_preserves_phrase_and_checks_exact_utc(self):
        from unittest.mock import patch
        from deepthort_local.intelligence_temporal import preview
        from deepthort_local.intelligence_calendar import parse_utc_due
        base=parse_utc_due('2026-12-01 00:00')
        due=parse_utc_due('2026-12-01 23:00')
        phrase='tomorrow at 9 AM'
        result={'due_utc':due,'local_iso':'2026-12-02T09:00:00+10:00',
                'zone':'Australia/Brisbane','base_utc':base,'phrase':phrase}
        with patch('deepthort_local.intelligence_runtime.invoke',return_value=result) as run:
            self.assertEqual(preview(phrase,base,'Australia/Brisbane'),result)
            run.assert_called_once_with('--parse-schedule-time',{'text':phrase,'base':base,'zone':'Australia/Brisbane'})
        for bad in (dict(result,due_utc=due+1),dict(result,phrase='different'),
                    dict(result,zone='UTC'),dict(result,base_utc=base+1),dict(result,local_iso='2026-12-02T09:00:00')):
            with patch('deepthort_local.intelligence_runtime.invoke',return_value=bad):
                with self.assertRaises(ValueError):preview(phrase,base,'Australia/Brisbane')
        self.assertEqual(self.s.rows('p','c'),[])


    def test_schedule_count_and_future_horizon_not_arbitrarily_limited(self):
        from deepthort_local.scheduled_tasks import PAGE_SIZE
        for _ in range(140):self.create(due=100+400*86400)
        first=self.s.rows('p','c')
        second=self.s.rows('p','c',offset=PAGE_SIZE)
        self.assertEqual(len(first)+len(second),140)
        self.assertFalse({x['id'] for x in first}&{x['id'] for x in second})
        self.assertIsNotNone(self.s.release_due('p',['c'],now=100+400*86400,enabled=True))

    def test_old_closed_chats_do_not_hide_eligible_schedule(self):
        for i in range(140):self.create(chat='closed',due=110+i)
        target=self.create(chat='open',due=300)
        receipt=self.s.release_due('p',['open'],now=400,enabled=True)
        self.assertEqual(receipt['schedule_id'],target)


    def test_conversational_intent_keeps_task_and_timing_separate(self):
        from deepthort_local.scheduled_tasks_dialog import conversation_intent
        self.assertEqual(conversation_intent('Check my email every 2 hours starting tomorrow at 9 AM'),
            {'task':'Check my email','phrase':'tomorrow at 9 AM','interval_seconds':7200,'wall_clock':None})
        self.assertEqual(conversation_intent('Schedule review the report for tomorrow at 9 AM')['phrase'],'tomorrow at 9 AM')
        self.assertEqual(conversation_intent('Check my email every morning')['wall_clock'],'every morning')
        self.assertIsNone(conversation_intent('Can you check my email every morning?'))
        self.assertIsNone(conversation_intent('Explain how to check email every day'))
        self.assertIsNone(conversation_intent('Check my email'))

    def test_plain_language_half_hour_schedule(self):
        from deepthort_local.scheduled_tasks_dialog import conversation_intent
        for request,task in (
            ('Send progress updates every half hour','Send progress updates'),
            ('Send progress updates every half an hour','Send progress updates'),
            ('Send progress updates every half-hour','Send progress updates'),
            ('Keep me updated half-hourly','Keep me updated'),
            ('Give me progress reports half hourly','Give me progress reports')):
            self.assertEqual(conversation_intent(request),
                {'task':task,'phrase':None,'interval_seconds':1800,'wall_clock':None})
        self.assertEqual(conversation_intent('Send updates hourly starting tomorrow at 9 AM'),
            {'task':'Send updates','phrase':'tomorrow at 9 AM','interval_seconds':3600,'wall_clock':None})
        self.assertIsNone(conversation_intent('Can you send progress updates every half hour?'))
        self.assertIsNone(conversation_intent('Explain half-hourly scheduling'))
        self.assertIsNone(conversation_intent('Keep me updated'))
        self.assertIsNone(conversation_intent('I read the report every half hour'))

    def test_half_hour_chat_persists_and_releases_once_after_restart(self):
        from unittest.mock import Mock,patch
        from deepthort_local.scheduled_tasks_dialog import offer_from_chat
        app=Mock();app.attachments=[];app.imported_spec_source=None
        app._project_key.return_value='p';app.current_chat='c';app.chats.list.return_value=[('c','Chat')]
        app.scheduled_tasks=self.s
        original='Send progress updates every half hour starting in 30 minutes'
        observed={'due_utc':1900,'local_iso':'1970-01-01T00:31:40+00:00',
                  'zone':'UTC','base_utc':100,'phrase':'in 30 minutes'}
        with patch('deepthort_local.scheduled_tasks_dialog.time.time',return_value=100), \
             patch('deepthort_local.scheduled_tasks_dialog.simpledialog.askstring',return_value='UTC'), \
             patch('deepthort_local.intelligence_temporal.preview',return_value=observed), \
             patch('deepthort_local.scheduled_tasks_dialog.messagebox.askyesno',return_value=True):
            self.assertTrue(offer_from_chat(app,original))
        recovered=ScheduledTasks(ConversationStore(self.path))
        row=recovered.rows('p','c')[0]
        self.assertEqual((row['prompt'],row['interval_seconds'],row['due_utc'],row['original_request']),
                         ('Send progress updates',1800,1900,original))
        self.assertIsNone(recovered.release_due('p',['c'],now=1899,enabled=True))
        with ThreadPoolExecutor(max_workers=4) as pool:
            receipts=list(pool.map(lambda _:recovered.release_due('p',['c'],now=1900,enabled=True),range(4)))
        self.assertEqual(sum(r is not None for r in receipts),1)
        self.assertEqual(recovered.rows('p','c')[0]['due_utc'],3700)
        self.assertTrue(recovered.cancel(row['id'],'p','c',now=1901))
        self.assertIsNone(recovered.release_due('p',['c'],now=3700,enabled=True))

    def test_original_request_and_time_evidence_persist_and_match(self):
        import json
        from deepthort_local.intelligence_calendar import parse_utc_due
        now=parse_utc_due('2026-12-01 00:00');due=parse_utc_due('2026-12-01 23:00')
        observed={'due_utc':due,'local_iso':'2026-12-02T09:00:00+10:00',
                  'zone':'Australia/Brisbane','base_utc':now,'phrase':'tomorrow at 9 AM'}
        original='Schedule check email for tomorrow at 9 AM'
        ident=self.s.create('p','c','check email',due,now=now,user_approved=True,
                            original_request=original,time_interpretation=observed)
        recovered=ScheduledTasks(ConversationStore(self.path))
        row=recovered.rows('p','c')[0]
        self.assertEqual(row['id'],ident)
        self.assertEqual(row['original_request'],original)
        self.assertEqual(json.loads(row['time_interpretation']),observed)
        with self.assertRaises(ValueError):
            self.s.create('p','c','wrong',due+60,now=now,user_approved=True,time_interpretation=observed)

    def test_conversational_schedule_confirmed_and_cancelled(self):
        from unittest.mock import Mock,patch
        from deepthort_local.scheduled_tasks_dialog import offer_from_chat
        app=Mock();app.attachments=[];app.imported_spec_source=None
        app._project_key.return_value='p';app.current_chat='c';app.chats.list.return_value=[('c','Chat')]
        app.scheduled_tasks=self.s
        observed={'due_utc':200,'local_iso':'1970-01-01T00:03:20+00:00','zone':'UTC','base_utc':100,'phrase':'in 100 seconds'}
        with patch('deepthort_local.scheduled_tasks_dialog.time.time',return_value=100), \
             patch('deepthort_local.scheduled_tasks_dialog.simpledialog.askstring',side_effect=['in 100 seconds','UTC']), \
             patch('deepthort_local.intelligence_temporal.preview',return_value=observed), \
             patch('deepthort_local.scheduled_tasks_dialog.messagebox.askyesno',return_value=False):
            self.assertTrue(offer_from_chat(app,'Schedule check my report'))
        self.assertEqual(self.s.rows('p','c'),[]);app.input.delete.assert_not_called()
        with patch('deepthort_local.scheduled_tasks_dialog.time.time',return_value=100), \
             patch('deepthort_local.scheduled_tasks_dialog.simpledialog.askstring',return_value='UTC'), \
             patch('deepthort_local.intelligence_temporal.preview',return_value=observed), \
             patch('deepthort_local.scheduled_tasks_dialog.time.time',return_value=100), \
             patch('deepthort_local.scheduled_tasks_dialog.messagebox.askyesno',return_value=True):
            self.assertTrue(offer_from_chat(app,'Check my report every 2 hours starting in 100 seconds'))
        row=self.s.rows('p','c')[0]
        self.assertEqual(row['prompt'],'Check my report')
        self.assertEqual(row['interval_seconds'],7200)
        self.assertEqual(row['remaining_runs'],-1)
        app.input.delete.assert_called_once_with('1.0','end')

    def test_local_daily_recurrence_restart_coalescing_and_edit(self):
        from datetime import datetime,timezone
        def epoch(day):return int(datetime(2026,12,day,9,tzinfo=timezone.utc).timestamp())
        now=epoch(1)-60
        evidence={'due_utc':epoch(1),'local_iso':'2026-12-01T09:00:00+00:00',
                  'zone':'UTC','base_utc':now,'phrase':'9 AM'}
        ident=self.s.create('p','c','Check email',epoch(1),now=now,user_approved=True,
                            local_daily=True,occurrences=None,time_interpretation=evidence)
        recovered=ScheduledTasks(ConversationStore(self.path))
        self.assertEqual(recovered.rows('p','c')[0]['daily_zone'],'UTC')
        receipt=recovered.release_due('p',['c'],now=epoch(3)+60,enabled=True)
        self.assertEqual(receipt['next_due_utc'],epoch(4))
        self.assertEqual(receipt['remaining_runs'],-1)
        self.assertEqual(len(recovered.occurrences(ident,'p','c')),1)
        with self.assertRaises(ValueError):
            recovered.edit(ident,'p','c','Changed',epoch(5)+60,now=epoch(3),user_approved=True)
        self.assertTrue(recovered.edit(ident,'p','c','Changed',epoch(5),now=epoch(3),user_approved=True))
        self.assertIsNone(recovered.release_due('p',['c'],now=epoch(5),enabled=True))
        self.assertTrue(recovered.cancel(ident,'p','c',now=epoch(3)))

    def test_local_daily_dst(self):
        from datetime import datetime,timezone
        from deepthort_local.scheduled_tasks import daily_zone,daily_next,daily_candidate
        try:zone=daily_zone('America/New_York')
        except ValueError:self.skipTest('IANA timezone data not present in this source-test environment')
        def epoch(y,m,d,h):return int(datetime(y,m,d,h,tzinfo=timezone.utc).timestamp())
        self.assertEqual(daily_next('America/New_York',9*3600,epoch(2026,3,7,14)),epoch(2026,3,8,13))
        self.assertEqual(daily_next('America/New_York',9*3600,epoch(2026,10,31,13)),epoch(2026,11,1,14))
        self.assertIsNone(daily_candidate(datetime(2026,3,8).date(),2*3600+1800,zone))
        self.assertIsNone(daily_candidate(datetime(2026,11,1).date(),3600+1800,zone))
        self.assertEqual(daily_next('America/New_York',2*3600+1800,epoch(2026,3,7,8)),
                         epoch(2026,3,9,6)+1800)

    def test_daily_conversation_saves_named_wall_clock_cadence(self):
        from unittest.mock import Mock,patch
        from deepthort_local.scheduled_tasks_dialog import offer_from_chat
        app=Mock();app.attachments=[];app.imported_spec_source=None
        app._project_key.return_value='p';app.current_chat='c';app.chats.list.return_value=[('c','Chat')]
        app.scheduled_tasks=self.s
        observed={'due_utc':32400,'local_iso':'1970-01-01T09:00:00+00:00','zone':'UTC','base_utc':100,'phrase':'9 AM'}
        with patch('deepthort_local.scheduled_tasks_dialog.time.time',return_value=100), \
             patch('deepthort_local.scheduled_tasks_dialog.simpledialog.askstring',return_value='UTC'), \
             patch('deepthort_local.intelligence_temporal.preview',return_value=observed), \
             patch('deepthort_local.scheduled_tasks_dialog.messagebox.askyesno',return_value=True):
            self.assertTrue(offer_from_chat(app,'Check my email every day at 9 AM'))
        row=self.s.rows('p','c')[0]
        self.assertEqual((row['daily_zone'],row['daily_seconds'],row['remaining_runs']),('UTC',32400,-1))
        self.assertIsNone(row['interval_seconds'])

    def test_cross_project_schedules_respect_registry_holds_storage_and_scope(self):
        from deepthort_local.job_queue import ChatRegistry
        from deepthort_local.project_queue import QueuePolicy
        chats=ChatRegistry(self.path.parent/'chats.sqlite3')
        policy=QueuePolicy(self.path.parent/'queue.sqlite3')
        scopes={p:chats.create(p) for p in ('held','closed','missing','blocked','other','active')}
        policy.sync(scopes.items())
        policy.hold('held',held=True)
        chats.close(scopes['closed'],'closed')
        chats.delete(scopes['missing'],'missing')
        for index,(project,chat) in enumerate(scopes.items()):
            self.create(project,chat,prompt='Exact '+project,due=110+index)
        recovered=ScheduledTasks(ConversationStore(self.path))
        storage=lambda project:project!='blocked'
        self.assertIsNone(recovered.release_across_projects(chats,policy.snapshot(),storage,now=120))
        receipt=recovered.release_across_projects(chats,policy.snapshot(),storage,now=120,enabled=True)
        self.assertEqual(receipt['project'],'other')
        request=self.c.get(receipt['request_id'])
        self.assertEqual((request['project'],request['chat_id'],request['prompt']),
                         ('other',scopes['other'],'Exact other'))
        self.assertEqual(request['state'],'pending')
        self.assertEqual(len(recovered.occurrences(receipt['schedule_id'],'other',scopes['other'])),1)
        receipt=recovered.release_across_projects(chats,policy.snapshot(),storage,now=120,enabled=True)
        self.assertEqual(receipt['project'],'active')
        self.assertIsNone(recovered.release_across_projects(chats,policy.snapshot(),storage,now=120,enabled=True))
        policy.hold('held',held=False)
        policy.hold('held',scopes['held'],held=True)
        self.assertIsNone(recovered.release_across_projects(chats,policy.snapshot(),storage,now=120,enabled=True))
        policy.hold('held',scopes['held'],held=False)
        self.assertEqual(recovered.release_across_projects(chats,policy.snapshot(),storage,now=120,enabled=True)['project'],'held')

    def test_cross_project_admission_concurrent_exactly_once(self):
        from deepthort_local.job_queue import ChatRegistry
        from deepthort_local.project_queue import View
        chats=ChatRegistry(self.path.parent/'chats.sqlite3')
        chat=chats.create('other');ident=self.create('other',chat)
        with ThreadPoolExecutor(max_workers=4) as pool:
            results=list(pool.map(lambda _:self.s.release_across_projects(chats,View({},{}),
                             lambda p:True,now=120,enabled=True),range(4)))
        self.assertEqual(sum(x is not None for x in results),1)
        self.assertEqual(len(self.s.occurrences(ident,'other',chat)),1)

    def test_desktop_scheduler_admits_other_project_without_switching_workspace(self):
        from unittest.mock import Mock
        from deepthort_local.job_queue import ChatRegistry
        from deepthort_local.project_queue import QueuePolicy
        from desktop_app import DeepThorTDesktop
        import time
        chats=ChatRegistry(self.path.parent/'desktop-chats.sqlite3')
        policy=QueuePolicy(self.path.parent/'desktop-queue.sqlite3')
        chat=chats.create('other');current=chats.create('selected')
        policy.sync([('other',chat),('selected',current)])
        self.create('other',chat,due=110)
        ui=Mock()
        ui.chats=chats;ui.scheduled_tasks=self.s;ui.current_chat=current
        ui._project_key.return_value='selected'
        ui._reviewed_git_pending.return_value=False;ui._storage_ready.return_value=True
        ui._queue_view.side_effect=policy.snapshot
        ui._verification_preflight=False;ui._dispatch_memory_busy.return_value=False
        ui._rebuild_replacement_pending=False
        ui.tool_workflows.busy.return_value=False
        ui.tool_process=ui.install_process=ui.media_process=None
        ui.node.poll.return_value=None;ui.node_ready=True
        ui.active_job=ui.active_conversation=None
        ui._model_transport_waiting=False;ui.queue_paused=False
        ui._last_queue_gate='dispatch_enabled';ui._last_queue_gate_at=time.monotonic()
        ui._latest_test_thread=None;ui._mcp_discovery_active=False
        ui._quitting=False;ui._explicit_model_stop=False;ui.janus.status.return_value={}
        ui._last_schedule_check=-1000000000
        ui._creative_lane_thread=None;ui._project_midi_pending=None
        ui.jobs.next_any_queued.return_value=None
        ui.delegations.next_foreground.side_effect=lambda **kw:self.c.next_pending()
        DeepThorTDesktop._scheduler_once(ui)
        req=self.c.next_pending()
        self.assertEqual((req['project'],req['chat_id']),('other',chat))
        ui._execute_conversation.assert_called_once_with(req)
        ui._reload_chat.assert_not_called()
        ui.event_triggers.release_across_projects.assert_not_called()
        self.assertEqual(ui._project_key(),'selected')

    def test_desktop_timed_admission_alternates_successful_lanes(self):
        from unittest.mock import Mock
        from desktop_app import DeepThorTDesktop
        from deepthort_local.project_queue import View
        import time
        ui=Mock()
        ui._project_key.return_value='selected';ui.current_chat='current'
        ui._reviewed_git_pending.return_value=False;ui._storage_ready.return_value=True
        ui._queue_view.return_value=View({},{})
        ui._verification_preflight=False;ui._dispatch_memory_busy.return_value=False
        ui._rebuild_replacement_pending=False
        ui.tool_workflows.busy.return_value=False
        ui.tool_process=ui.install_process=ui.media_process=None
        ui.node.poll.return_value=None;ui.node_ready=True
        ui.active_job=ui.active_conversation=None
        ui._model_transport_waiting=False;ui.queue_paused=False
        ui._last_queue_gate='dispatch_enabled';ui._last_queue_gate_at=time.monotonic()
        ui._latest_test_thread=None;ui._mcp_discovery_active=False
        ui._quitting=False;ui._explicit_model_stop=False;ui.janus.status.return_value={}
        ui._creative_lane_thread=None;ui._project_midi_pending=None
        ui.jobs.next_any_queued.return_value=None
        ui.delegations.next_foreground.return_value={'id':1,'project':'selected','chat_id':'current','mode':'chat'}
        calls=[]
        def admit(kind):
            calls.append(kind)
            return {'project':'other','chat_id':'bound','request_id':1,
                    'schedule_id':2,'trigger_id':3}
        ui.scheduled_tasks.release_across_projects.side_effect=lambda *a,**k:admit('schedule')
        ui.event_triggers.release_across_projects.side_effect=lambda *a,**k:admit('event')
        for i in range(4):
            ui._last_schedule_check=-1000000000
            DeepThorTDesktop._scheduler_once(ui)
        self.assertEqual(calls,['schedule','event','schedule','event'])
        ui._reload_chat.assert_not_called()

    def test_weekly_and_monthly_local_cadences_survive_restart(self):
        from datetime import datetime,timezone
        def epoch(y,m,d,h=9):return int(datetime(y,m,d,h,tzinfo=timezone.utc).timestamp())
        for first,next_due,flags in ((epoch(2026,12,7),epoch(2026,12,21),{'local_weekly':True}),
                                    (epoch(2027,1,31),epoch(2027,3,31),{'local_monthly':True})):
            now=first-60
            evidence={'due_utc':first,'local_iso':datetime.fromtimestamp(first,timezone.utc).isoformat(),
                      'zone':'UTC','base_utc':now,'phrase':'confirmed date'}
            ident=self.s.create('p','c','Review',first,now=now,user_approved=True,
                                occurrences=None,time_interpretation=evidence,**flags)
            recovered=ScheduledTasks(ConversationStore(self.path))
            receipt=recovered.release_due('p',['c'],now=next_due-60,enabled=True)
            self.assertEqual(receipt['schedule_id'],ident)
            self.assertEqual(receipt['next_due_utc'],next_due)
            with self.assertRaises(ValueError):
                recovered.edit(ident,'p','c','Review',next_due+86400,now=next_due-60,user_approved=True)
            self.assertTrue(recovered.cancel(ident,'p','c',now=next_due-60))

    def test_local_calendar_month_end_and_weekly_dst(self):
        from datetime import datetime,timezone
        from deepthort_local.scheduled_tasks import daily_next,daily_zone
        def epoch(y,m,d,h=9):return int(datetime(y,m,d,h,tzinfo=timezone.utc).timestamp())
        self.assertEqual(daily_next('UTC',9*3600,epoch(2028,1,31),monthday=31),epoch(2028,2,29))
        self.assertEqual(daily_next('UTC',9*3600,epoch(2028,2,29),monthday=31),epoch(2028,3,31))
        try:daily_zone('America/New_York')
        except ValueError:self.skipTest('IANA timezone data unavailable')
        self.assertEqual(daily_next('America/New_York',9*3600,epoch(2026,3,1,14),weekday=6),epoch(2026,3,8,13))
        self.assertEqual(daily_next('America/New_York',2*3600+1800,epoch(2026,3,1,8),weekday=6),epoch(2026,3,15,6)+1800)

    def test_conversational_weekly_monthly_intent_and_named_day(self):
        from deepthort_local.scheduled_tasks_dialog import conversation_intent
        self.assertEqual(conversation_intent('Review reports every Monday at 9 AM'),
                         {'task':'Review reports','phrase':'Monday at 9 AM','interval_seconds':None,'wall_clock':'weekly','weekday':0})
        self.assertEqual(conversation_intent('Review reports monthly starting 31 January at 9 AM')['wall_clock'],'monthly')
        self.assertEqual(conversation_intent('Review reports every week')['wall_clock'],'weekly')
        self.assertEqual(conversation_intent('Review reports every 2 weeks')['interval_seconds'],1209600)

    def test_conversation_creates_weekly_and_monthly_schedule(self):
        from datetime import datetime,timezone
        from unittest.mock import Mock,patch
        from deepthort_local.scheduled_tasks_dialog import offer_from_chat
        app=Mock();app.attachments=[];app.imported_spec_source=None
        app._project_key.return_value='p';app.current_chat='c';app.chats.list.return_value=[('c','Chat')]
        app.scheduled_tasks=self.s
        base=int(datetime(2026,12,1,tzinfo=timezone.utc).timestamp())
        for prompt,phrase,day,weekday,monthday in (
            ('Review reports every Monday at 9 AM','Monday at 9 AM',7,0,None),
            ('Review reports monthly starting 31 December at 9 AM','31 December at 9 AM',31,None,31)):
            local=datetime(2026,12,day,9,tzinfo=timezone.utc)
            observed={'due_utc':int(local.timestamp()),'local_iso':local.isoformat(),
                      'zone':'UTC','base_utc':base,'phrase':phrase}
            with patch('deepthort_local.scheduled_tasks_dialog.time.time',return_value=base), \
                 patch('deepthort_local.scheduled_tasks_dialog.simpledialog.askstring',return_value='UTC'), \
                 patch('deepthort_local.intelligence_temporal.preview',return_value=observed), \
                 patch('deepthort_local.scheduled_tasks_dialog.messagebox.askyesno',return_value=True):
                self.assertTrue(offer_from_chat(app,prompt))
            row=next(row for row in self.s.rows('p','c') if row['original_request']==prompt)
            self.assertEqual((row['local_weekday'],row['local_monthday'],row['remaining_runs']),(weekday,monthday,-1))

    def test_full_occurrence_history_cursor_stable(self):
        ident=self.s.create('p','c','Review',200,now=100,user_approved=True,interval_seconds=60,occurrences=None)
        for i in range(105):
            r=self.s.release_due('p',['c'],now=200+i*60,enabled=True)
            self.c.change(r['request_id'],'responded','done','OK')
        first=self.s.occurrences(ident,'p','c')
        self.assertEqual(len(first),100)
        before=first[-1]['due_utc']
        older=self.s.occurrences(ident,'p','c',before=before)
        self.assertEqual(len(older),5)
        r=self.s.release_due('p',['c'],now=200+105*60,enabled=True)
        self.assertIsNotNone(r)
        self.assertEqual(self.s.occurrences(ident,'p','c',before=before),older)
        self.assertEqual(self.s.occurrences(ident,'p','other',before=before),[])
        with self.assertRaises(ValueError):self.s.occurrences(ident,'p','c',before=-1)
