import json
import sqlite3
import tempfile
import unittest
import zipfile
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from deepthort_local import private_trace as trace
from deepthort_local.conversation_workflow import ConversationStore
from deepthort_local.flight_recorder import export_diagnostics


class PrivateTraceTests(unittest.TestCase):
    def test_opt_in_scope_secret_mask_and_standard_zip_separation(self):
        with tempfile.TemporaryDirectory() as folder:
            base=Path(folder)
            state=base/'state';state.mkdir()
            store=ConversationStore(state/'conversations.sqlite3')
            ident=store.submit('test','project','chat','Repair my sample workspace')
            store.change(ident,'responded','done',response='Confirmed sample',allowed=('pending',))
            trace.record(state,'before',answer='DO-NOT-SAVE')
            self.assertFalse((state/'private-session.sqlite3').exists())
            capture=trace.begin(state)
            self.assertEqual(trace.active(state),capture)
            link='a'*32
            trace.record(state,'client_dispatch',trace_id=link,sender='UI',recipient='memory',
                         messages=[{'role':'user','content':'Review this sample ghp_12345678901234567890'}])
            trace.record(state,'worker_to_broker',trace_id=link,sender='memory',worker_pid=15,
                         memory_instance=2,answer='Keep: N2\npassword=example-password')
            with trace.linked_request(link):self.assertEqual(trace.context.get(),link)
            self.assertIsNone(trace.context.get())
            export_diagnostics(state,base/'standard.zip')
            export_diagnostics(state,base/'private.zip',private_capture=capture)
            trace.stop(state,capture)
            self.assertIsNone(trace.active(state))
            trace.record(state,'after',answer='DO-NOT-SAVE')
            with zipfile.ZipFile(base/'standard.zip') as z:
                self.assertFalse(any('private-trace' in p for p in z.namelist()))
                self.assertFalse(any(b'Repair my sample workspace' in z.read(p) for p in z.namelist()))
            with zipfile.ZipFile(base/'private.zip') as z:
                rows=[json.loads(x) for x in z.read('private-trace/model-routing.jsonl').splitlines()]
                self.assertEqual([r['trace_id'] for r in rows if r['event']!='session_started'],[link,link])
                self.assertEqual(rows[-1]['routing']['memory_instance'],2)
                self.assertIn('Keep: N2',rows[-1]['answer'])
                self.assertNotIn('example-password',str(rows))
                self.assertNotIn('12345678901234567890',str(rows))
                self.assertEqual(json.loads(z.read('private-trace/conversations.jsonl'))['prompt'],'Repair my sample workspace')
                self.assertFalse(any(p.endswith('.sqlite3') for p in z.namelist()))

    def test_long_session_and_second_export_retain_startup(self):
        from deepthort_local.flight_recorder import record
        with tempfile.TemporaryDirectory() as folder:
            base=Path(folder);state=base/'state';state.mkdir()
            ConversationStore(state/'conversations.sqlite3')
            capture=trace.begin(state)
            record(state,'launcher','first_event_before_any_export')
            export_diagnostics(state,base/'one.zip',private_capture=capture)
            # Old code expired 30 minutes after activation; a real timestamp
            # far in the past must not affect an active installation owner.
            path=state/'private-trace-active.json'
            marker=json.loads(path.read_text('utf-8'));marker['started_utc']='2001-01-01T00:00:00Z'
            path.write_text(json.dumps(marker),'utf-8')
            trace.record(state,'much_later_model_result',answer='OK')
            export_diagnostics(state,base/'second.zip',private_capture=capture)
            with zipfile.ZipFile(base/'second.zip') as z:
                rows=[json.loads(x) for x in z.read('private-trace/timeline.jsonl').splitlines()]
                self.assertEqual([x['event'] for x in rows],
                                 ['session_started','first_event_before_any_export','much_later_model_result'])
            with patch.object(trace,'MIN_FREE_BYTES',1<<100):
                trace.record(state,'low_space_gap',answer='not saved')
            with closing(sqlite3.connect(state/'private-session.sqlite3')) as db:
                self.assertEqual(db.execute('SELECT omitted FROM capture WHERE id=?',(capture,)).fetchone(),(1,))
            trace.stop(state,capture)
            self.assertNotEqual(trace.begin(state),capture)

    def test_abrupt_exit_keeps_previous_timeline_separate(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);state=root/'state';state.mkdir()
            ConversationStore(state/'conversations.sqlite3')
            prior=trace.begin(state)
            trace.record(state,'last_event_before_crash')
            new=trace.begin(state)
            archive=root/'private.zip'
            export_diagnostics(state,archive,private_capture=new)
            with zipfile.ZipFile(archive) as z:
                info=json.loads(z.read('private-trace/manifest.json'))
                self.assertEqual(info['previous_unclean_session']['capture'],prior)
                self.assertIn(b'last_event_before_crash',z.read('private-trace/previous-unclean-timeline.jsonl'))
                self.assertNotIn(b'last_event_before_crash',z.read('private-trace/timeline.jsonl'))

    def test_loopback_preserves_client_broker_and_worker_message_chain(self):
        import threading
        from http.server import ThreadingHTTPServer
        from deepthort_local.client import LocalModelClient
        import triad_server as broker
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);state=root/'state';state.mkdir()
            capture=trace.begin(state)
            pool=broker.Pool()
            pool.ready=True
            pool.serial_memory_mode=False
            pool.resource_slots=2
            pool.children={role:(10,'sample-worker-key',100+i,lambda:True)
                           for i,role in enumerate(broker.PROFILES)}
            def answer(port,path,key,body,timeout):
                self.assertEqual(body['messages'][-1]['content'],'What arrived at the worker?')
                return {'model':'janus','choices':[{'message':{'content':'Sample reply'}}]}
            token='a'*32  # Synthetic fixture, never a real installation credential.
            with (patch.object(broker,'ROOT',root),patch.object(broker,'request',side_effect=answer),
                  patch.dict('os.environ',{'DEEPTHORT_TRIAD_TOKEN':token}),
                  ThreadingHTTPServer(('127.0.0.1',0),broker.handler(pool,token,False)) as server):
                t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
                try:
                    client=LocalModelClient(state/'client.sqlite3',f'http://127.0.0.1:{server.server_port}',timeout=5)
                    reply=client.chat_as('janus','request-fixture','What arrived at the worker?')
                    self.assertEqual(reply,'Sample reply')
                finally:server.shutdown();t.join()
            with closing(sqlite3.connect(state/'private-session.sqlite3')) as db:
                rows=[json.loads(x[0]) for x in db.execute(
                    "SELECT data FROM events WHERE capture=? AND channel='model' ORDER BY seq",(capture,))]
                rows=[r for r in rows if r['event']!='session_started']
            self.assertEqual([x['event'] for x in rows],
                ['client_dispatch','broker_received','broker_to_worker','worker_to_broker','client_received'])
            self.assertEqual(len({r['trace_id'] for r in rows}),1)
            self.assertEqual(rows[0]['routing']['session'],'request-fixture')
            self.assertIsInstance(rows[2]['routing']['worker_pid'],int)
            self.assertEqual(rows[3]['answer'],'Sample reply')
            self.assertNotIn('sample-worker-key',str(rows))
