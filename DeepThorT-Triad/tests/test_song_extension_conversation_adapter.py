"""Local host integration: actual conversation DB, real product score/PCM tools.
Native model responses in the small fixture are mocked; no Windows claim.
"""
import ast,importlib.util,json,sys,unittest
from pathlib import Path
import test_song_extension_native_source_fixture as fixture_module
from deepthort_local.verified_music.conversation_adapter import (extension_command,register_completed_original,resolve_completed_original,produce_extension)
from deepthort_local.verified_music.source_binding import hash_file
HOST=Path(__file__).resolve().parent.parent
from deepthort_local.conversation_workflow import ConversationStore

class AdapterTests(unittest.TestCase):
    def setUp(self):
        # Build the existing tiny, explicitly synthetic exercise in disposable state.
        self.fixture=fixture_module.NativeSourceFixture('test_actual_product_verifier')
        self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)
        f=self.fixture
        self.db=ConversationStore(f.state/'conversations.sqlite3')
        ident=self.db.submit('fixture','synthetic','chat',f.request['prompt'])
        self.assertEqual(ident,1);self.db.change(ident,'running','Original running',allowed=('pending',))
        self.request=self.db.get(ident)
        self.source=register_completed_original(f.state,self.db,self.request,stage=lambda _:None,cancelled=lambda:False)
        self.assertEqual(self.source,f.source)
    def completed(self):
        self.db.change(1,'responded','Verified original',response='Original created',allowed=('running',))
    def new(self,prompt='Extend my original song to 3 seconds. Export WAV and MIDI.',chat='fixture',project='synthetic',attachments=(),mobile=False):
        kwargs={'mobile_key':'a'*64+':'+'b'*32} if mobile else {}
        ident=self.db.submit(chat,project,'chat',prompt,attachments=attachments,**kwargs)
        self.db.change(ident,'running','Extension processing',allowed=('pending',))
        return self.db.get(ident)
    def test_source_unavailable_before_response(self):
        with self.assertRaisesRegex(ValueError,'No verified completed'):resolve_completed_original(self.db,self.new())
    def test_actual_db_and_relative_duration(self):
        self.completed();s,p,e,seconds=resolve_completed_original(self.db,self.new('Extend my original song by 4 seconds.'))
        self.assertEqual(s,self.source);self.assertEqual(p['id'],1);self.assertEqual(seconds,6);self.assertTrue(e['semantic_musical_audit_verified'])
    def test_cross_chat_never_resolves(self):
        self.completed()
        with self.assertRaisesRegex(ValueError,'No verified completed'):resolve_completed_original(self.db,self.new(chat='another'))
    def test_uploaded_audio_never_silently_ignored(self):
        self.completed()
        with self.assertRaisesRegex(ValueError,'Uploaded audio'):resolve_completed_original(self.db,self.new(attachments=('test.wav',)))
    def test_native_adapter_and_mobile_record(self):
        from deepthort_local.long_music import RATE,inspect_wave
        self.completed();new=self.new(mobile=True);calls=[];reviewed=[]
        class Council:
            def _run(_self,client,**kw):
                calls.append(kw)
                if kw['prompt'].startswith('COBBLE_LONG_MUSIC_SECTION_WEIGHTS'):
                    return json.dumps({'sections':[{'name':'Answer','development':'contrasting descending intervals','weight':1}]})
                return json.dumps({'parts':[{'name':'Test tone','A':['G4','E4','D4','C4'],'B':['D4','G4','E4','C4'],'C':['E4','G4','C4','D4'],'velocity':72,'rhythm':'eighths'}],'progression':'A'})
        def review(p,n):reviewed.append((p,n));return {'accepted':True,'fixture':True}
        f=self.fixture;before={p:hash_file(p) for p in f.root.rglob('*') if p.is_file()}
        answer=produce_extension(f.state,self.db,new,object(),Council(),review=review,cancelled=lambda:False,stage=lambda _:None)
        self.assertIn('from 2 to 3 seconds',answer);self.assertEqual(len(calls),2);self.assertEqual(len(reviewed),2)
        self.assertTrue(all(x['role'].startswith('JANUS_LONG_MUSIC_') for x in calls))
        self.assertEqual(inspect_wave(next((f.state/'long-music-extensions').glob('*/complete/mix.wav')),3*RATE)['frames'],3*RATE)
        self.assertEqual(before,{p:hash_file(p) for p in before})
    def test_source_request_exact_id(self):
        self.completed()
        with self.assertRaisesRegex(ValueError,'Identify exactly'):resolve_completed_original(self.db,self.new('Extend original song request #909 to 3 seconds.'))
    def test_wrong_title_never_substituted(self):
        self.completed()
        with self.assertRaisesRegex(ValueError,'Identify exactly'):
            resolve_completed_original(self.db,self.new('Extend the song "Different title" to 3 seconds.'))
    def test_right_title_resolves(self):
        self.completed()
        s,_,_,target=resolve_completed_original(self.db,self.new('Extend the song "Exercise fixture" to 3 seconds.'))
        self.assertEqual((s,target),(self.source,3))
    def test_external_source_never_substituted(self):
        self.completed()
        with self.assertRaisesRegex(ValueError,'external audio source'):
            resolve_completed_original(self.db,self.new('Extend the song from file sample.wav to 3 seconds.'))
    def test_cancelled_source_not_eligible(self):
        self.db.change(1,'cancelled','Stopped',allowed=('running',))
        with self.assertRaisesRegex(ValueError,'No verified completed'):resolve_completed_original(self.db,self.new())

class MobileRouteTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        from types import SimpleNamespace
        from deepthort_local import mobile_controller as module
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.db=ConversationStore(Path(self.tmp.name)/'conversation.sqlite3')
        self.controller=object.__new__(module.MobileController)
        self.controller.app=SimpleNamespace(conversations=self.db,chats=SimpleNamespace(
            mobile_thread=lambda project,chat:project=='p' and chat=='c'))
    def submit(self,prompt,*,device='a'*64,key='b'*32,project='p',chat='c'):
        return self.controller.submit(device,key,prompt,'chat',project=project,chat=chat)
    def test_mobile_extension_uses_real_pending_chat_not_advisory(self):
        ident=self.submit('Extend my original song to 17 seconds.')
        row=self.db.get(ident);self.assertEqual(row['mode'],'chat');self.assertEqual(row['state'],'pending')
        self.assertFalse(self.db.discussion_chat(ident))
        with self.db._db() as db:self.assertIsNone(db.execute('SELECT request_id FROM semantic_owner_requests WHERE request_id=?',(ident,)).fetchone())
        self.assertEqual(self.submit('Extend my original song to 17 seconds.'),ident)
    def test_mobile_original_uses_same_production_chat(self):
        ident=self.submit('Compose a 17 second original instrumental song.')
        row=self.db.get(ident);self.assertEqual(row['state'],'pending')
        self.assertFalse(self.db.discussion_chat(ident))
        with self.db._db() as db:self.assertIsNone(db.execute('SELECT request_id FROM semantic_owner_requests WHERE request_id=?',(ident,)).fetchone())
    def test_mobile_unknown_scope_still_denied(self):
        with self.assertRaisesRegex(ValueError,'Unknown shared chat'):
            self.submit('Extend the song to 17 seconds.',chat='foreign')

class RouteTests(unittest.TestCase):
    def test_clarification_not_new_creation(self):
        self.assertTrue(extension_command('Make my previous song 3 minutes longer.'))
        self.assertTrue(extension_command('Extend the song.'))
        self.assertFalse(extension_command('Compose a 3 minute instrumental.'))
        self.assertFalse(extension_command('How do I extend a song?'))
    def test_staged_host_ast(self):
        for name in ('desktop_app.py','deepthort_local/chat_action_router.py','deepthort_local/mobile_controller.py','deepthort_local/specification_guard.py'):
            ast.parse((HOST/name).read_text(encoding='utf8'))
        desktop=(HOST/'desktop_app.py').read_text(encoding='utf8')
        self.assertLess(desktop.index('if mode==\'chat\' and extension_command(prompt)'),desktop.index("discussion=mode=='chat' and not self.imported_spec_source"))
        self.assertLess(desktop.index("if request['mode']=='chat' and extension_command(original)"),desktop.index("if request['mode']=='chat' and requested_song_seconds(original)"))
        self.assertIn('register_completed_original(STATE,self.conversations,request',desktop)

if __name__=='__main__':unittest.main()
