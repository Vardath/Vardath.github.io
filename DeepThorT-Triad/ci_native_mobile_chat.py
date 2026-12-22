"""Installed Windows UI and authenticated loopback transport test.
Only the resident model inference boundary is a fixture; do not certify native AI or Android hardware.
"""
import json, os, ssl, sys, tempfile, time, secrets, unittest, urllib.request, urllib.error
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import Mock, patch
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from deepthort_local.mobile_transport import b64,sha
from deepthort_local.project_queue import View

class InstalledMobile(unittest.TestCase):
    def test_original_ui_pair_chat_resume_revoke(self):
        self.assertEqual(os.name,'nt','An actual Windows GUI is required')
        import desktop_app
        from deepthort_local.memory_observer import MemoryObserver
        from tkinter import messagebox,simpledialog
        from deepthort_local import mobile_controller
        from deepthort_local.mobile_controller import mobile_folder
        from functools import partial
        with tempfile.TemporaryDirectory() as folder, ExitStack() as stack:
            root=Path(folder)
            stack.enter_context(patch.object(mobile_controller,'protect',partial(mobile_controller.protect,diagnostic=True)))
            stack.enter_context(patch.dict(os.environ,{'LOCALAPPDATA':str(root/'profile'),'DEEPTHORT_UNCAPPED_TEST':'1'}))
            stack.enter_context(patch.object(desktop_app,'STATE',root/'state'))
            stack.enter_context(patch.object(MemoryObserver,'start_duty',lambda *a,**kw:None))
            cls=desktop_app.DeepThorTDesktop
            for name in ('_refresh_inventory','_auto_start_if_installed','_start_sentinel','_start_approved_process_host',
                         '_scheduler_once','_automatic_tool_tick','_tool_probe_tick','_project_work_tick',
                         '_poll_server','_council_tick','_plain_model_status_tick','_process_snapshot','_refresh_janus_view'):
                stack.enter_context(patch.object(cls,name,lambda *a,**kw:None))
            app=cls()
            def close():
                nonlocal app
                if app is not None:
                    app.node=None
                    app._quit()
                    app=None
            stack.callback(close)
            def pump(predicate):
                end=time.monotonic()+15
                while time.monotonic()<end:
                    app.update()
                    if predicate():return
                    time.sleep(.03)
                self.fail('Timed out waiting for actual Tk scheduler')
            def button(widget):
                for child in widget.winfo_children():
                    try:
                        if child.cget('text')=='Cobble Mobile':return child
                    except Exception:pass
                    found=button(child)
                    if found is not None:return found
            app.update()
            with patch.object(simpledialog,'askstring',return_value='127.0.0.1'),patch.object(messagebox,'askyesno',return_value=True),patch.object(messagebox,'showinfo') as info,patch.object(messagebox,'showerror') as error:
                control=button(app);self.assertIsNotNone(control)
                control.invoke()
                error.assert_not_called()
                info.assert_called_once()
                pairing_text=info.call_args.args[1]
            host=app._mobile_controller.bridge
            self.assertIn(host.pin,pairing_text)
            code=pairing_text.rsplit('One-time code: ',1)[1].strip()
            key=ec.generate_private_key(ec.SECP256R1())
            pub=key.public_key().public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)
            ctx=ssl.create_default_context(cafile=str(host.cert))
            url='https://127.0.0.1:8768'
            def post(path,data,device=None):
                raw=json.dumps(data,separators=(',',':')).encode()
                headers={'Content-Type':'application/json'}
                if device:
                    t=str(int(time.time()));n=b64(secrets.token_bytes(32))
                    packet=('POST\n'+path+'\n'+device+'\n'+t+'\n'+n+'\n'+sha(raw)).encode('ascii')
                    headers.update({'X-Cobble-Device':device,'X-Cobble-Time':t,'X-Cobble-Nonce':n,
                        'X-Cobble-Signature':b64(key.sign(packet,ec.ECDSA(hashes.SHA256())))})
                request=urllib.request.Request(url+path,data=raw,headers=headers,method='POST')
                with urllib.request.urlopen(request,context=ctx,timeout=10) as response:return json.load(response)
            device=post('/pair',{'code':code,'public_key':b64(pub)})['device']
            with self.assertRaises(urllib.error.HTTPError):post('/pair',{'code':code,'public_key':b64(pub)})
            chat=app._mobile_controller.chat_id(device)
            def send(ident,prompt):return post('/chat',{'prompt':prompt,'request_id':ident,'kind':'chat'},device)
            def messages():return post('/history',{},device)['messages']
            send('a'*32,'Status')
            pump(lambda:len(messages())==2)
            self.assertTrue(messages()[-1]['content'].startswith('Receptionist: '))
            self.assertEqual(messages()[-1]['state'],'responded')
            prompt='What if we write a tale about a silver forest?'
            send('b'*32,prompt)
            pump(lambda:len(app.conversations.thread(chat))==2)
            row=app.conversations.thread(chat)[-1]
            self.assertTrue(app.conversations.discussion_chat(row['id']))
            self.assertFalse(app.conversations.semantic_owner(row))
            # Only neural response is substituted: original dispatcher and event handler remain live.
            app.node=Mock(pid=12345);app.node.poll.return_value=None
            app._explicit_model_stop=False
            app.last_server_health={'pid':12345,'receptionist_model':{'installed':True,'resident':True}}
            answer='A silver forest could remember every traveller in its leaves.'
            with patch.object(app.planner_client,'chat_as',return_value=answer) as model:
                self.assertTrue(app._interactive_chat_tick(View({}, {},paused=True)))
                pump(lambda:len(messages())==4)
                model.assert_called_once()
                self.assertEqual(model.call_args.args[0],'receptionist')
                self.assertIn(prompt,model.call_args.args[2])
            self.assertEqual(messages()[-1]['content'],'Receptionist AI: '+answer)
            send('b'*32,prompt)
            app.update()
            self.assertEqual(len(app.conversations.thread(chat)),2)
            # Both surfaces use the same original desktop conversation. The
            # explicitly approved general project was selected in the local pairing dialog.
            app._new_chat()
            shared=app.current_chat
            project=app._project_key();token=sha(project.encode('utf-8'))
            self.assertIn(token,[p['id'] for p in post('/projects',{},device)['projects']])
            self.assertIn(shared,[t['id'] for t in post('/threads',{'project':token},device)['threads']])
            app.input.insert('1.0','Status')
            app._send()
            def shared_history():return post('/shared-history',{'project':token,'thread':shared},device)['exchanges']
            self.assertEqual(shared_history()[-1]['prompt'],'Status')
            self.assertTrue(shared_history()[-1]['response'].startswith('Receptionist: '))
            app.input.insert('1.0','This is my unsent desktop draft')
            def shared_send(key,prompt,kind='chat',thread=shared):
                return post('/shared-submit',{'project':token,'thread':thread,'request_id':key,'prompt':prompt,'kind':kind},device)
            shared_send('c'*32,'Status')
            pump(lambda:len(shared_history())==2 and shared_history()[-1]['state']=='responded')
            self.assertEqual(app.current_chat,shared)
            self.assertEqual(app.input.get('1.0','end-1c'),'This is my unsent desktop draft')
            self.assertEqual(app.conversations.thread(shared)[-1]['response'],shared_history()[-1]['response'])
            shared_send('d'*32,'What if the silver forest was underwater?')
            pump(lambda:len(shared_history())==3)
            with patch.object(app.planner_client,'chat_as',return_value='An underwater forest could sing.') as model:
                self.assertTrue(app._interactive_chat_tick(View({}, {},paused=True)))
                pump(lambda:shared_history()[-1]['state']=='responded')
                model.assert_called_once()
                self.assertEqual(model.call_args.args[0],'receptionist')
            self.assertEqual(shared_history()[-1]['response'],'Receptionist AI: An underwater forest could sing.')
            self.assertEqual(app.input.get('1.0','end-1c'),'This is my unsent desktop draft')
            shared_send('e'*32,'Phone created chat','create',thread='')
            def created_receipt():return post('/shared-result',{'project':token,'request_id':'e'*32},device)
            pump(lambda:created_receipt()['state']=='accepted')
            created=created_receipt()['conversation']
            self.assertIn((created,'Phone created chat'),app.chats.list(project))
            shared_send('e'*32,'Phone created chat','create',thread='')
            self.assertEqual(sum(t[0]==created for t in app.chats.list(project)),1)
            self.assertEqual(app.current_chat,shared)
            self.assertEqual(app.input.get('1.0','end-1c'),'This is my unsent desktop draft')
            app.input.delete('1.0','end')
            pin=host.pin
            close()
            app=cls()
            pump(lambda:getattr(app,'_mobile_controller',None) is not None)
            self.assertEqual(app._mobile_controller.bridge.pin,pin)
            self.assertEqual(messages()[-1]['content'],'Receptionist AI: '+answer)
            self.assertEqual(len(app.conversations.thread(chat)),2)
            self.assertEqual(shared_history()[-1]['response'],'Receptionist AI: An underwater forest could sing.')
            self.assertIn((created,'Phone created chat'),app.chats.list(project))
            # Local UI revocation is visible and persists over restart.
            with patch.object(messagebox,'askyesnocancel',return_value=False):
                app.update();button(app).invoke()
            self.assertIsNone(app._mobile_controller)
            self.assertFalse(json.loads((mobile_folder()/'config.json').read_text())['enabled'])
            close()
            app=cls()
            end=time.monotonic()+1
            while time.monotonic()<end:app.update();time.sleep(.03)
            self.assertIsNone(getattr(app,'_mobile_controller',None))
            # Re-enable in the same scope, previously paired key must fail.
            with patch.object(simpledialog,'askstring',return_value='127.0.0.1'),patch.object(messagebox,'askyesno',return_value=True),patch.object(messagebox,'showinfo'),patch.object(messagebox,'showerror') as error:
                button(app).invoke()
                error.assert_not_called()
            with self.assertRaises(urllib.error.HTTPError):messages()
            with self.assertRaises(urllib.error.HTTPError):shared_history()
if __name__=='__main__':unittest.main(verbosity=2)
