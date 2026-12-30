"""Scripted staging fixtures; no native inference or project publication claimed."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from deepthort_local.conversation_workflow import ConversationStore
from deepthort_local.delegation import DelegationStore,DelegationError,run_midi_turn
from deepthort_local.creative_core import request_packet,midi
from deepthort_local.agent_contract import validate_creative_assignment

class DelegationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.conversations=ConversationStore(self.root/'conversations.sqlite3')
        self.assets=self.root/'creative-tasks'
        self.assets.mkdir()
        self.store=DelegationStore(self.conversations.path,self.assets)
        self.brief='Compose a short ascending MIDI melody at 100 BPM.'
        self.req=self.conversations.submit('chat-a','project-a','chat',self.brief)
    def stage(self,task):
        # Simulated native boundary receipt; production requires an actual
        # native worker result. The fixture does not call a model.
        folder=self.assets/('media-fixture-'+str(task['attempt']))
        folder.mkdir()
        packet=request_packet('user',task['scope'],task['brief'])
        raw=midi({'bpm':100,'notes':[[60,480],[62,480],[64,480],[65,480]]})
        receipt={'status':'artifact_created','artifact':'score.mid','assigned_role':'multimedia',
            'requester':'user','scope':task['scope'],'project_publication_authorized':False,
            'native_inference_verified':True,'assignment_sha256':validate_creative_assignment(packet),
            'sha256':hashlib.sha256(raw).hexdigest(),'notes':4,'bpm':100}
        (folder/'score.mid').write_bytes(raw)
        (folder/'request.json').write_text(json.dumps(packet),'utf-8')
        (folder/'receipt.json').write_text(json.dumps(receipt),'utf-8')
        return folder,receipt
    def test_independent_thread_and_dependency_order(self):
        same=self.conversations.submit('chat-a','project-a','chat','Explain sector economics.')
        other=self.conversations.submit('chat-b','project-b','chat','Explain sector economics.')
        self.assertEqual(self.store.next_candidate()['id'],self.req)
        self.assertEqual(self.store.next_foreground()['id'],other)
        self.assertTrue(self.store.start(self.req))
        self.assertFalse(self.store.start(self.req))
        self.assertEqual(self.store.next_foreground()['id'],other)
        self.assertIsNone(self.store.claim(self.req,'host'))
        task=self.store.claim(self.req,'multimedia')
        self.assertIsNone(self.store.claim(self.req,'multimedia'))
        folder,receipt=self.stage(task)
        self.store.composed(task,folder,receipt)
        check=self.store.claim(self.req,'host')
        self.assertIsNotNone(check)
        answer=self.store.verify_and_deliver(check)
        self.assertIn('score.mid',answer)
        self.assertEqual(self.conversations.get(self.req)['state'],'responded')
        self.assertEqual(self.store.summary(self.req)['state'],'complete')
        self.assertEqual(self.store.next_foreground()['id'],same)
        with self.assertRaises(DelegationError):self.store.verify_and_deliver(check)
    def test_translation_lane_does_not_reserve_project_worker(self):
        from queue import Queue
        from types import SimpleNamespace
        from unittest.mock import MagicMock,patch
        import threading
        from desktop_app import DeepThorTDesktop
        self.conversations.change(self.req,'cancelled','Fixture',allowed=('pending',))
        active=self.conversations.submit('chat-b','project-b','chat','Build my software.')
        self.conversations.change(active,'running','Existing project',allowed=('pending',))
        req=self.conversations.submit('chat-a','project-a','chat','Translate this book into French')
        ordinary=self.conversations.submit('chat-c','project-c','chat','Explain economics.')
        self.assertEqual(self.store.next_translation()['id'],req)
        self.assertEqual(self.store.next_foreground()['id'],ordinary)
        view=SimpleNamespace(allowed=lambda r:True,key=lambda r:r['id'])
        ui=SimpleNamespace(_quitting=False,queue_paused=False,_explicit_model_stop=False,
            node_ready=True,node=SimpleNamespace(poll=lambda:None),install_process=None,
            _latest_test_thread=None,active_conversation=active,active_job=42,
            conversations=self.conversations,delegations=self.store,_queue_view=lambda:view,
            _storage_ready=lambda *a:True,_reload_chat=MagicMock(),events=Queue())
        started=threading.Event();release=threading.Event()
        def translate(*args):
            self.assertEqual(args[3],'Translate this book into French')
            self.assertFalse(args[5]())
            started.set()
            release.wait(3)
            return 'French draft'
        with patch('desktop_app.LocalModelClient') as client,patch('deepthort_local.book_library.run_turn',side_effect=translate):
            self.assertTrue(DeepThorTDesktop._translation_lane_tick(ui))
            try:
                self.assertTrue(started.wait(3))
                self.assertFalse(DeepThorTDesktop._translation_lane_tick(ui))
                self.assertEqual(self.conversations.get(req)['state'],'running')
                self.assertEqual(self.conversations.get(active)['state'],'running')
                self.assertEqual(ui.active_job,42)
                self.assertEqual(ui.active_conversation,active)
                self.assertEqual(self.store.next_foreground()['id'],ordinary)
                client.assert_called_once()
                self.assertEqual(client.call_args.kwargs['role'],'receptionist')
            finally:release.set()
            self.assertEqual(ui.events.get(timeout=3),('translation_lane_reply',req,'French draft',True))

    def test_inline_translation_uses_specialists_beside_project_work(self):
        from queue import Queue
        from types import SimpleNamespace
        from unittest.mock import MagicMock,patch
        from desktop_app import DeepThorTDesktop
        from deepthort_local.book_translation import inline_request
        self.conversations.change(self.req,'cancelled','Fixture',allowed=('pending',))
        active=self.conversations.submit('chat-b','project-b','chat','Build my software.')
        self.conversations.change(active,'running','Existing project',allowed=('pending',))
        prompt='Translate into English: Je lis un livre.'
        req=self.conversations.submit('chat-a','project-a','chat',prompt)
        ordinary=self.conversations.submit('chat-c','project-c','chat','What would happen if you translate into English?')
        self.assertEqual(inline_request(prompt),('English','Je lis un livre.'))
        self.assertEqual(inline_request('Could you please translate “Je lis un livre.” to English?'),('English','Je lis un livre.'))
        self.assertIsNone(inline_request('Translate this book into French'))
        self.assertIsNone(inline_request('Translate my attached document into English'))
        self.assertIsNone(inline_request('Translate this into French'))
        self.assertEqual(inline_request('Translate bonjour into English'),('English','bonjour'))
        self.assertIsNone(inline_request('Translate the Bible into English'))
        self.assertIsNone(inline_request('Translate Vardath Cosmology into English'))
        self.assertIsNone(inline_request('What would happen if you translate into English: Je lis un livre.'))
        self.assertIsNone(inline_request('Translate "Bonjour" into French and delete my files'))
        self.assertEqual(self.store.next_translation()['id'],req)
        self.assertEqual(self.store.next_foreground()['id'],ordinary)
        view=SimpleNamespace(allowed=lambda r:True,key=lambda r:r['id'])
        ui=SimpleNamespace(_quitting=False,queue_paused=False,_explicit_model_stop=False,
            node_ready=True,node=SimpleNamespace(poll=lambda:None),install_process=None,
            _latest_test_thread=None,active_conversation=active,active_job=42,
            conversations=self.conversations,delegations=self.store,_queue_view=lambda:view,
            _storage_ready=lambda *a:True,_reload_chat=MagicMock(),events=Queue())
        with patch('desktop_app.LocalModelClient') as client,patch('deepthort_local.book_translation._translate_fragment',return_value=('draft','I read a book.','')) as translate,patch('deepthort_local.translation_specialist.available_for_app',return_value=('fixture',)),patch('deepthort_local.book_library.run_turn') as book:
            self.assertTrue(DeepThorTDesktop._translation_lane_tick(ui))
            event=ui.events.get(timeout=3)
            self.assertEqual(event[:2],('translation_lane_reply',req))
            self.assertIn('I read a book.',event[2])
            self.assertTrue(event[3])
            self.assertEqual(translate.call_args.args[2:5],('English','Chat source characters 1–16','Je lis un livre.'))
            self.assertEqual(translate.call_args.kwargs['pairs'],('fixture',))
            self.assertEqual(client.call_args.kwargs['role'],'receptionist')
            book.assert_not_called()
            self.assertEqual(ui.active_job,42)
            self.assertEqual(self.conversations.get(active)['state'],'running')
        with patch('deepthort_local.book_translation._translate_fragment',return_value=('uncertain','A draft','Ambiguous term')),patch('deepthort_local.translation_specialist.available_for_app',return_value=()):
            from deepthort_local.book_translation import translate_inline
            answer=translate_inline(MagicMock(),'fixture',('English','Bonjour'),lambda:False)
            self.assertIn('Translation incomplete or uncertain',answer)
            self.assertIn('Ambiguous term',answer)

    def test_ordinary_numeric_note_list_is_forwarded_unchanged(self):
        self.conversations.change(self.req,'cancelled','Cancelled',allowed=('pending',))
        prompt='Produce MIDI at 100 BPM with quarter notes: pitches 60, 62, 64, and 65 in this order.'
        req=self.conversations.submit('chat-a','project-a','chat',prompt)
        separate='Create a MIDI file with pitches 60, 62, 64 and 65. Then edit my project.'
        other=self.conversations.submit('chat-b','project-b','chat',separate)
        self.assertEqual(self.store.next_candidate()['id'],req)
        self.assertEqual(self.store.next_foreground()['id'],other)
        self.assertFalse(self.store.start(other))
        self.assertTrue(self.store.start(req))
        def compose(**request):
            self.assertEqual(request['requester'],'user')
            self.assertEqual(request['brief'],prompt)
            self.assertFalse(request['cancelled']())
            return self.stage({'scope':request['scope'],'brief':request['brief'],'attempt':1})
        folder,_,answer=run_midi_turn(self.store,req,compose,lambda:False,lambda message:None)
        self.assertEqual(json.loads((folder/'request.json').read_text('utf-8'))['brief'],prompt)
        self.assertIn('score.mid',answer)
        self.assertEqual(self.conversations.get(req)['state'],'responded')
        self.assertEqual(self.conversations.get(other)['state'],'pending')

    def test_desktop_music_lane_keeps_another_chat_running(self):
        # Run the real desktop controller, event drain and SQLite stores.
        # Tk painting, broker lifetime and model inference are fixture boundaries.
        from queue import Queue
        from types import SimpleNamespace
        from unittest.mock import MagicMock, patch
        from desktop_app import DeepThorTDesktop
        from ci_gemma_midi_evidence import EXPECTED

        other=self.conversations.submit('chat-b','project-b','chat','Explain sector economics.')
        self.conversations.change(other,'running','Fixture foreground',allowed=('pending',))
        controller=SimpleNamespace(
            _project_midi_pending=None,_quitting=False,queue_paused=True,
            _explicit_model_stop=False,node_ready=True,node=SimpleNamespace(poll=lambda:None),
            _latest_test_thread=None,install_process=None,media_process=None,
            tool_process=None,_creative_lane_thread=None,conversations=self.conversations,
            delegations=self.store,active_conversation=other,_queue_view=lambda:None,
            events=Queue(),_log=MagicMock(),_reload_chat=MagicMock(),after=MagicMock())
        controller._handle_events=lambda:DeepThorTDesktop._handle_events(controller)
        DeepThorTDesktop._creative_lane_tick(controller)
        self.assertIsNone(controller._creative_lane_thread)
        self.assertEqual(self.conversations.get(self.req)['state'],'pending')
        controller.queue_paused=False
        with patch('desktop_app.record'), patch('deepthort_local.creative_core.create_midi',
                side_effect=lambda **call:self.stage(dict(scope=call['scope'],brief=call['brief'],attempt=1))) as compose:
            DeepThorTDesktop._creative_lane_tick(controller)
            worker=controller._creative_lane_thread
            self.assertIsNotNone(worker)
            worker.join(timeout=5)
            self.assertFalse(worker.is_alive())
            controller._handle_events()
            DeepThorTDesktop._creative_lane_tick(controller)
            compose.assert_called_once()
            self.assertEqual(compose.call_args.kwargs['brief'],self.brief)

        self.assertEqual(controller.active_conversation,other)
        self.assertEqual(self.conversations.get(other)['state'],'running')
        restarted=ConversationStore(self.conversations.path)
        saved=restarted.get(self.req)
        self.assertEqual(restarted.get(other)['state'],'waiting_restart')
        self.assertEqual(saved['state'],'responded',saved)
        self.assertIn('score.mid',saved['response'])
        score=(self.assets/'media-fixture-1'/'score.mid').read_bytes()
        self.assertEqual(score,EXPECTED)
        self.assertEqual(controller._reload_chat.call_count,2)

    def test_cancelled_request_never_delivers(self):
        self.assertTrue(self.store.start(self.req))
        task=self.store.claim(self.req,'multimedia')
        folder,receipt=self.stage(task)
        self.store.composed(task,folder,receipt)
        check=self.store.claim(self.req,'host')
        self.conversations.cancel_chat_requests('chat-a','Stopped')
        self.assertFalse(self.store.current(self.req))
        with self.assertRaises(DelegationError):self.store.verify_and_deliver(check)
        self.store.fail(self.req,'Stopped',interrupted=True)
        self.assertEqual(self.conversations.get(self.req)['state'],'cancelled')
        self.assertEqual(self.store.summary(self.req)['state'],'interrupted')
    def test_corrupt_or_stale_artifact_never_delivers(self):
        self.assertTrue(self.store.start(self.req))
        task=self.store.claim(self.req,'multimedia')
        folder,receipt=self.stage(task)
        self.store.composed(task,folder,receipt)
        check=self.store.claim(self.req,'host')
        (folder/'score.mid').write_bytes(b'MThd corrupted')
        with self.assertRaises(DelegationError):self.store.verify_and_deliver(check)
        self.store.fail(self.req,'Corrupt artifact')
        self.assertEqual(self.conversations.get(self.req)['state'],'failed')
    def test_restart_requires_explicit_retry(self):
        self.assertTrue(self.store.start(self.req))
        task=self.store.claim(self.req,'multimedia')
        folder,receipt=self.stage(task)
        self.store.composed(task,folder,receipt)
        restarted=ConversationStore(self.conversations.path)
        new=DelegationStore(restarted.path,self.assets)
        self.assertEqual(new.recover(),1)
        self.assertEqual(restarted.get(self.req)['state'],'failed')
        self.assertFalse(new.start(self.req))
        restarted.change(self.req,'pending','Retry requested by user',allowed=('failed',))
        self.assertTrue(new.start(self.req))
        self.assertEqual(new.summary(self.req)['attempt'],2)
        with self.assertRaises(DelegationError):new.composed(task,folder,receipt)
        fresh=new.claim(self.req,'multimedia')
        self.assertNotEqual(fresh['scope'],task['scope'])
        with self.assertRaises(DelegationError):new.composed(fresh,folder,receipt)
    def test_fixed_acceptance_probe(self):
        from deepthort_local.delegation_probe import exercise
        result=exercise()
        self.assertEqual(result['status'],'passed',result)
    def test_attachment_and_noncreative_requests_not_dispatched(self):
        self.conversations.change(self.req,'cancelled','Cancelled',allowed=('pending',))
        ident=self.conversations.submit('chat-a','project-a','chat',self.brief,attachments=['test.png'])
        self.assertIsNone(self.store.next_candidate())
        self.assertFalse(self.store.start(ident))
        self.assertEqual(self.store.next_foreground()['id'],ident)
    def test_changed_prompt_or_scope_rejected(self):
        self.assertTrue(self.store.start(self.req))
        task=self.store.claim(self.req,'multimedia')
        folder,receipt=self.stage(task)
        with self.store.db() as db:
            db.execute('UPDATE conversation_requests SET prompt=? WHERE id=?',('Changed brief',self.req))
        self.assertFalse(self.store.current(self.req))
        with self.assertRaises(DelegationError):self.store.composed(task,folder,receipt)
if __name__=='__main__':unittest.main()
