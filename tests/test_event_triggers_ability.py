import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from deepthort_local.conversation_workflow import ConversationStore
from deepthort_local.website_monitor import WebsiteMonitors
from deepthort_local.condition_monitor import ConditionWatches,observe
from deepthort_local.event_triggers import EventTriggers

class EventTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name).resolve();self.root=self.base/'project';self.root.mkdir();self.project=str(self.root)
        self.c=ConversationStore(self.base/'c.db');self.web=WebsiteMonitors(self.c);self.cond=ConditionWatches(self.c);self.rules=EventTriggers(self.c)
        self.s={'path':'result.txt','kind':'exists'}
    def condition_check(self,now):
        return self.cond.finish(self.cond.due(self.project,['c'],now=now),observe(self.root,self.s),now=now)
    def web_check(self,now,digest):
        return self.web.finish(self.web.due(self.project,['c'],now=now),{'sha256':digest*64,'bytes':12,'mime':'text/html'},now=now)
    def release(self,now,enabled=True):
        return self.rules.release(self.project,['c'],now=now,enabled=enabled)
    def test_actual_condition_followup(self):
        n=self.cond.create(self.project,'c',self.s,60,4,approved=True,now=100)
        t=self.rules.create(self.project,'c','condition',n,'became_true','Inspect completed result.',1,approved=True,now=100)
        self.condition_check(100);self.assertIsNone(self.release(100))
        (self.root/'result.txt').write_text('complete')
        self.condition_check(160);self.assertIsNone(self.release(160,False))
        r=self.release(160);req=self.c.get(r['request_id'])
        self.assertEqual(r['trigger_id'],t);self.assertEqual(req['mode'],'chat');self.assertEqual(req['attachments'],'[]')
        self.assertTrue(req['prompt'].startswith('Inspect completed result.'))
        self.assertIn('became_true',req['prompt']);self.assertNotIn('complete\n',req['prompt'])
        self.assertIsNone(self.release(200));self.assertEqual(self.rules.rows(self.project,'c')[0]['state'],'finished')
    def test_no_historical_replay_and_coalesce(self):
        n=self.web.create(self.project,'c','https://example.org/',900,6,approved=True,now=100)
        self.web_check(100,'a');self.web_check(1000,'b')
        t=self.rules.create(self.project,'c','website',n,'changed','Review the change.',3,approved=True,now=1000)
        self.assertIsNone(self.release(1000))
        self.web_check(1900,'c');self.web_check(2800,'d')
        r=self.release(2800);self.assertEqual(r['observed_utc'],2800)
        self.assertIsNone(self.release(2800));self.assertEqual(len(self.rules.history(t,self.project,'c')),1)
        self.c.change(r['request_id'],'responded','done','OK');self.assertIsNone(self.release(2801))
    def test_restart_concurrent_exactly_once_and_failed_stop(self):
        n=self.web.create(self.project,'c','https://example.org/',900,4,approved=True,now=100)
        t=self.rules.create(self.project,'c','website',n,'changed','Review.',3,approved=True,now=100)
        self.web_check(100,'a');self.web_check(1000,'b')
        self.rules=EventTriggers(ConversationStore(self.c.path))
        with ThreadPoolExecutor(max_workers=4) as pool:rs=list(pool.map(lambda _:self.release(1000),range(4)))
        admitted=[r for r in rs if r is not None];self.assertEqual(len(admitted),1)
        self.c.change(admitted[0]['request_id'],'failed','fixture failure')
        self.web_check(1900,'c');self.assertIsNone(self.release(1900))
        self.assertEqual(self.rules.rows(self.project,'c')[0]['state'],'cancelled')
        self.assertEqual(len(self.rules.history(t,self.project,'c')),1)
    def test_consent_scope_cancel_and_source_cancel(self):
        n=self.web.create(self.project,'c','https://example.org/',900,4,approved=True,now=100)
        for kwargs in ({'approved':False},{'approved':True,'event':'baseline'},{'approved':True,'chat':'other'}):
            values=dict(project=self.project,chat='c',kind='website',source_id=n,event='changed',prompt='Check.',occurrences=1,now=100)
            values.update(kwargs)
            with self.assertRaises(ValueError):self.rules.create(**values)
        t=self.rules.create(self.project,'c','website',n,'changed','Check.',2,approved=True,now=100)
        self.assertFalse(self.rules.cancel(t,self.project,'other'))
        self.assertTrue(self.web.cancel(n,self.project,'c'));self.assertIsNone(self.release(200))
        self.assertEqual(self.rules.rows(self.project,'c')[0]['state'],'cancelled')

    def test_cross_project_monitor_and_event_scope(self):
        from deepthort_local.job_queue import ChatRegistry
        from deepthort_local.project_queue import QueuePolicy
        chats=ChatRegistry(self.base/'chats.db');policy=QueuePolicy(self.base/'queue.db')
        other=str(self.base/'other');Path(other).mkdir()
        first=chats.create(self.project);second=chats.create(other)
        policy.sync([(self.project,first),(other,second)])
        for project,chat in ((self.project,first),(other,second)):
            ident=self.web.create(project,chat,'https://example.org/',900,4,approved=True,now=100)
            self.rules.create(project,chat,'website',ident,'changed','Review '+project,2,approved=True,now=100)
            self.web.finish(self.web.due(project,[chat],now=100),
                {'sha256':'a'*64,'bytes':12,'mime':'text/html'},now=100)
        policy.hold(self.project,held=True)
        snap=self.web.due_across_projects(chats,policy.snapshot(),lambda p:True,now=1000)
        self.assertEqual(snap['project'],other)
        self.web.finish(snap,{'sha256':'b'*64,'bytes':12,'mime':'text/html'},now=1000)
        self.assertIsNone(self.rules.release_across_projects(chats,policy.snapshot(),lambda p:False,enabled=True,now=1000))
        with ThreadPoolExecutor(max_workers=4) as pool:
            results=list(pool.map(lambda _:self.rules.release_across_projects(chats,policy.snapshot(),lambda p:True,enabled=True,now=1000),range(4)))
        receipt=next(r for r in results if r)
        self.assertEqual(sum(r is not None for r in results),1)
        req=self.c.get(receipt['request_id'])
        self.assertEqual((receipt['project'],req['project'],req['chat_id']),(other,other,second))
        self.assertTrue(req['prompt'].startswith('Review '+other))
        self.assertIsNone(self.rules.release_across_projects(chats,policy.snapshot(),lambda p:True,enabled=True,now=1000))
        chats.close(second,other)
        self.assertIsNone(self.web.due_across_projects(chats,policy.snapshot(),lambda p:True,now=2000))

    def test_condition_controller_uses_bound_project_not_visible_project(self):
        from unittest.mock import Mock,patch
        from deepthort_local.job_queue import ChatRegistry
        from deepthort_local.project_queue import View
        from deepthort_local.condition_monitor_dialog import ConditionController
        chats=ChatRegistry(self.base/'chats.db');chat=chats.create(self.project)
        self.cond.create(self.project,chat,self.s,60,4,approved=True,now=100)
        app=Mock();app.chats=chats;app._queue_view.return_value=View({},{});app._storage_ready.return_value=True
        app._project_key.return_value='(general)'
        app._quitting=app.queue_paused=app._explicit_model_stop=False;app.janus.status.return_value={}
        app.inspection_exclusions.paths.return_value=[]
        controller=ConditionController(app,self.cond)
        with patch('deepthort_local.condition_monitor_dialog.observe',wraps=observe) as observed:
            controller.tick()
            self.assertIsNotNone(controller.thread)
            controller.thread.join(5);self.assertFalse(controller.thread.is_alive())
            app._project_key.return_value='some other project'
            controller.tick()
            self.assertEqual(observed.call_args.args[0],self.project)
        self.assertEqual(len(self.cond.history(1,self.project,chat)),1)

    def test_website_controller_survives_view_change_but_respects_hold(self):
        from unittest.mock import Mock,patch
        from deepthort_local.job_queue import ChatRegistry
        from deepthort_local.project_queue import QueuePolicy
        from deepthort_local.website_monitor_dialog import MonitorController
        chats=ChatRegistry(self.base/'chats.db');chat=chats.create(self.project)
        policy=QueuePolicy(self.base/'queue.db');policy.sync([(self.project,chat)])
        ident=self.web.create(self.project,chat,'https://example.org/',900,4,approved=True,now=100)
        app=Mock();app.chats=chats;app._queue_view.side_effect=policy.snapshot;app._storage_ready.return_value=True
        app._project_key.return_value='another'
        app._quitting=app.queue_paused=app._explicit_model_stop=False;app.janus.status.return_value={}
        controller=MonitorController(app,self.web)
        with patch('deepthort_local.website_monitor_dialog.fetch',return_value={'sha256':'a'*64,'bytes':12,'mime':'text/html'}):
            controller.tick()
            self.assertIsNotNone(controller.thread);controller.thread.join(5)
            app._project_key.return_value='changed'
            policy.hold(self.project,held=True)
            controller.tick()
        self.assertEqual(self.web.history(ident,self.project,chat),[])

    def test_desktop_dispatches_hidden_project_event(self):
        from unittest.mock import Mock
        from deepthort_local.job_queue import ChatRegistry
        from deepthort_local.project_queue import QueuePolicy
        from deepthort_local.scheduled_tasks import ScheduledTasks
        from desktop_app import DeepThorTDesktop
        import time
        chats=ChatRegistry(self.base/'chats.db');policy=QueuePolicy(self.base/'queue.db')
        chat=chats.create(self.project);selected=chats.create('(general)')
        policy.sync([(self.project,chat)])
        n=self.web.create(self.project,chat,'https://example.org/',900,4,approved=True,now=100)
        self.rules.create(self.project,chat,'website',n,'changed','Review the change.',1,approved=True,now=100)
        for now,digest in ((100,'a'),(1000,'b')):
            self.web.finish(self.web.due(self.project,[chat],now=now),
                {'sha256':digest*64,'bytes':12,'mime':'text/html'},now=now)
        ui=Mock();ui.chats=chats;ui.event_triggers=self.rules;ui.scheduled_tasks=ScheduledTasks(self.c)
        ui.current_chat=selected;ui._project_key.return_value='(general)'
        ui._reviewed_git_pending.return_value=False;ui._storage_ready.return_value=True
        ui._queue_view.side_effect=policy.snapshot
        ui._verification_preflight=False;ui._dispatch_memory_busy.return_value=False
        ui._rebuild_replacement_pending=False
        ui.tool_workflows.busy.return_value=False;ui.tool_process=ui.install_process=ui.media_process=None
        ui.node.poll.return_value=None;ui.node_ready=True;ui.active_job=ui.active_conversation=None
        ui._model_transport_waiting=False;ui.queue_paused=False
        ui._last_queue_gate='dispatch_enabled';ui._last_queue_gate_at=time.monotonic()
        ui._latest_test_thread=None;ui._mcp_discovery_active=False
        ui._quitting=False;ui._explicit_model_stop=False;ui.janus.status.return_value={}
        ui._last_schedule_check=-1000000000;ui._creative_lane_thread=None;ui._project_midi_pending=None
        ui.jobs.next_any_queued.return_value=None
        ui.delegations.next_foreground.side_effect=lambda **kw:self.c.next_pending()
        DeepThorTDesktop._scheduler_once(ui)
        req=self.c.next_pending()
        self.assertEqual((req['project'],req['chat_id']),(self.project,chat))
        ui._execute_conversation.assert_called_once_with(req)
        ui._reload_chat.assert_not_called()

    def test_indefinite_monitors_and_event_rules_keep_running_after_recovery(self):
        n=self.web.create(self.project,'c','https://example.org/',900,None,approved=True,now=100)
        rule=self.rules.create(self.project,'c','website',n,'changed','Review.',None,approved=True,now=100)
        self.web_check(100,'a');self.web_check(1000,'b')
        first=self.release(1000)
        self.assertEqual(first['remaining'],-1)
        self.c.change(first['request_id'],'responded','done','OK')
        self.web=WebsiteMonitors(ConversationStore(self.c.path))
        self.rules=EventTriggers(ConversationStore(self.c.path))
        self.web_check(1900,'c')
        second=self.release(1900)
        self.assertEqual(second['remaining'],-1)
        self.assertEqual(self.web.rows(self.project,'c')[0]['remaining'],-1)
        self.assertEqual(len(self.rules.history(rule,self.project,'c')),2)
        self.assertTrue(self.rules.cancel(rule,self.project,'c'))
        self.assertTrue(self.web.cancel(n,self.project,'c'))
        watch=self.cond.create(self.project,'c',self.s,60,None,approved=True,now=100)
        self.condition_check(100);self.condition_check(160)
        self.assertEqual(self.cond.rows(self.project,'c')[0]['remaining'],-1)
        self.assertTrue(self.cond.cancel(watch,self.project,'c'))

    def test_monitor_and_rule_counts_do_not_hide_eligible_work(self):
        for index in range(105):
            self.web.create(self.project,'closed','https://example.org/',900,None,approved=True,now=100)
        n=self.web.create(self.project,'c','https://example.org/',900,2000,approved=True,now=100)
        self.assertEqual(len(self.web.rows(self.project,'closed')),105)
        self.assertEqual(self.web.due(self.project,['c'],now=100)['id'],n)
        for index in range(105):
            self.rules.create(self.project,'c','website',n,'changed','Review '+str(index),None,approved=True,now=100)
        self.assertEqual(len(self.rules.rows(self.project,'c')),105)

    def test_full_history_cursor_scope_and_new_observation_stability(self):
        web=self.web.create(self.project,'c','https://example.org/',900,None,approved=True,now=100)
        rule=self.rules.create(self.project,'c','website',web,'changed','Review.',None,approved=True,now=100)
        cond=self.cond.create(self.project,'c',self.s,60,None,approved=True,now=100)
        for i in range(66):
            now=100+i*900
            self.web_check(now,'a' if i%2 else 'b')
            self.condition_check(now)
            r=self.release(now)
            if r:self.c.change(r['request_id'],'responded','done','OK')
        for store,ident,key in ((self.web,web,'due_utc'),(self.cond,cond,'due_utc'),(self.rules,rule,'event_due')):
            page=store.history(ident,self.project,'c')
            self.assertEqual(len(page),30)
            cursor=page[-1][key]
            old=store.history(ident,self.project,'c',before=cursor)
            self.assertEqual(len(old),30)
            self.assertEqual(len({r[key] for r in page+old}),60)
            tail=store.history(ident,self.project,'c',before=old[-1][key])
            self.assertGreater(len(tail),0)
            self.assertEqual(store.history(ident,self.project,'other',before=cursor),[])
            with self.assertRaises(ValueError):store.history(ident,self.project,'c',before=-1)
            if store is self.web:
                self.web_check(100+66*900,'b')
                self.assertEqual(store.history(ident,self.project,'c',before=cursor),old)
