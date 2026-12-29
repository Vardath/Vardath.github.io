"""Installed Windows UI and authenticated loopback transport test.
Only the resident model inference boundary is a fixture; do not certify native AI or Android hardware.
"""
import json, os, ssl, sys, tempfile, time, secrets, sqlite3, unittest, urllib.request, urllib.error, struct, zlib, hashlib
from contextlib import ExitStack,closing
from pathlib import Path
from unittest.mock import Mock, patch
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from deepthort_local.mobile_transport import b64,sha
from deepthort_local.project_queue import View

def assert_owned_attachment_paths(test, private_root, device, originals):
    # Windows tempfile/LOCALAPPDATA can preserve an 8.3 alias while
    # validate_attachment() stores Path.resolve(strict=True). Compare real
    # canonical paths, not lexical spellings, and require the EXACT device,
    # upload ID and filename. No reparse point or hardlink is accepted.
    private_root=Path(private_root)
    root_info=private_root.lstat()
    test.assertFalse(private_root.is_symlink() or bool(getattr(root_info,'st_file_attributes',0)&0x400),'Private attachment root is a reparse point')
    root=private_root.resolve(strict=True)
    for file_id,name,actual in originals:
        expected=root/'attachments'/device/file_id/name
        actual=Path(actual)
        test.assertTrue(actual.is_absolute(),'Stored attachment is not absolute')
        resolved=actual.resolve(strict=True)
        test.assertTrue(resolved.is_relative_to(root),'Stored attachment escaped canonical private root')
        test.assertEqual(resolved,expected,'Stored attachment differs from its exact paired device/upload slot')
        test.assertEqual(actual,resolved,'Stored attachment must retain its canonical absolute path')
        for part in (root,root/'attachments',root/'attachments'/device,expected.parent,expected):
            info=part.lstat()
            test.assertFalse(part.is_symlink() or bool(getattr(info,'st_file_attributes',0)&0x400),
                             'Private attachment path contains a reparse point')
        test.assertTrue(resolved.is_file() and resolved.stat().st_nlink==1,'Attachment is not a private regular file')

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
            # Register a named synthetic PC workspace before local pairing;
            # the existing General chat remains selected on the desktop.
            owned_project=root/'Museum archive workspace'
            owned_project.mkdir()
            work_project=str(owned_project.resolve())
            work_chat=app.chats.create(work_project,'Museum exhibit work')
            work_token=sha(work_project.encode('utf-8'))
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
                raw=data if isinstance(data,bytes) else json.dumps(data,separators=(',',':')).encode()
                headers={'Content-Type':'application/octet-stream' if isinstance(data,bytes) else 'application/json'}
                if device:
                    t=str(int(time.time()));n=b64(secrets.token_bytes(32))
                    packet=('POST\n'+path+'\n'+device+'\n'+t+'\n'+n+'\n'+sha(raw)).encode('ascii')
                    headers.update({'X-Cobble-Device':device,'X-Cobble-Time':t,'X-Cobble-Nonce':n,
                        'X-Cobble-Signature':b64(key.sign(packet,ec.ECDSA(hashes.SHA256())))})
                request=urllib.request.Request(url+path,data=raw,headers=headers,method='POST')
                with urllib.request.urlopen(request,context=ctx,timeout=10) as response:return json.load(response)
            device=post('/pair',{'code':code,'public_key':b64(pub)})['device']
            with self.assertRaises(urllib.error.HTTPError):post('/pair',{'code':code,'public_key':b64(pub)})
            # An authentic packet can be used only once, even within the freshness window.
            raw=b'{}';stamp=str(int(time.time()));nonce=b64(secrets.token_bytes(32))
            packet=('POST\n/history\n'+device+'\n'+stamp+'\n'+nonce+'\n'+sha(raw)).encode('ascii')
            signed={'Content-Type':'application/json','X-Cobble-Device':device,'X-Cobble-Time':stamp,
                    'X-Cobble-Nonce':nonce,'X-Cobble-Signature':b64(key.sign(packet,ec.ECDSA(hashes.SHA256())))}
            def replay_history(body=raw):
                req=urllib.request.Request(url+'/history',data=body,headers=signed,method='POST')
                with urllib.request.urlopen(req,context=ctx,timeout=10) as response:return json.load(response)
            self.assertEqual(replay_history()['messages'],[])
            with self.assertRaises(urllib.error.HTTPError):replay_history()
            nonce=b64(secrets.token_bytes(32))
            packet=('POST\n/history\n'+device+'\n'+stamp+'\n'+nonce+'\n'+sha(raw)).encode('ascii')
            signed.update({'X-Cobble-Nonce':nonce,'X-Cobble-Signature':b64(key.sign(packet,ec.ECDSA(hashes.SHA256())))})
            with self.assertRaises(urllib.error.HTTPError):replay_history(b'{"changed":true}')
            self.assertEqual(replay_history()['messages'],[])
            chat=app._mobile_controller.chat_id(device)
            def send(ident,prompt):return post('/chat',{'prompt':prompt,'request_id':ident,'kind':'chat'},device)
            def messages():return post('/history',{},device)['messages']
            send('a'*32,'Status')
            pump(lambda:len(messages())==2)
            self.assertTrue(messages()[-1]['content'].startswith('Receptionist: '))
            self.assertEqual(messages()[-1]['state'],'responded')
            prompt='What if we write a tale about a glass library?'
            send('b'*32,prompt)
            pump(lambda:len(app.conversations.thread(chat))==2)
            row=app.conversations.thread(chat)[-1]
            self.assertTrue(app.conversations.discussion_chat(row['id']))
            self.assertFalse(app.conversations.semantic_owner(row))
            # Only neural response is substituted: original dispatcher and event handler remain live.
            app.node=Mock(pid=12345);app.node.poll.return_value=None
            app._explicit_model_stop=False
            app.last_server_health={'pid':12345,'receptionist_model':{'installed':True,'resident':True}}
            answer='A glass library could record each visitor in its walls.'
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
            app.input.insert('1.0','Unsent desktop exhibit budget')
            def shared_send(key,prompt,kind='chat',thread=shared):
                return post('/shared-submit',{'project':token,'thread':thread,'request_id':key,'prompt':prompt,'kind':kind},device)
            shared_send('c'*32,'Status')
            pump(lambda:len(shared_history())==2 and shared_history()[-1]['state']=='responded')
            self.assertEqual(app.current_chat,shared)
            self.assertEqual(app.input.get('1.0','end-1c'),'Unsent desktop exhibit budget')
            self.assertEqual(app.conversations.thread(shared)[-1]['response'],shared_history()[-1]['response'])
            shared_send('d'*32,'What if the glass library was underwater?')
            pump(lambda:len(shared_history())==3)
            with patch.object(app.planner_client,'chat_as',return_value='A submerged glass library could preserve sound.') as model:
                self.assertTrue(app._interactive_chat_tick(View({}, {},paused=True)))
                pump(lambda:shared_history()[-1]['state']=='responded')
                model.assert_called_once()
                self.assertEqual(model.call_args.args[0],'receptionist')
            self.assertEqual(shared_history()[-1]['response'],'Receptionist AI: A submerged glass library could preserve sound.')
            self.assertEqual(app.input.get('1.0','end-1c'),'Unsent desktop exhibit budget')
            shared_send('e'*32,'Phone exhibit ideas','create',thread='')
            def created_receipt():return post('/shared-result',{'project':token,'request_id':'e'*32},device)
            pump(lambda:created_receipt()['state']=='accepted')
            created=created_receipt()['conversation']
            self.assertIn((created,'Phone exhibit ideas'),app.chats.list(project))
            shared_send('e'*32,'Phone exhibit ideas','create',thread='')
            self.assertEqual(sum(t[0]==created for t in app.chats.list(project)),1)
            self.assertEqual(app.current_chat,shared)
            self.assertEqual(app.input.get('1.0','end-1c'),'Unsent desktop exhibit budget')
            # Actual installed original PC receipt stores and QueuePolicy,
            # isolated synthetic job records only. No worker is permitted to run.
            fixture_job=app.jobs.submit(work_project,work_chat,'vision','Owned synthetic rendering')
            app.jobs.change(fixture_job,'running','Synthetic rendering already in progress')
            approval_job=app.jobs.submit(work_project,work_chat,'build','Owned synthetic review')
            app.jobs.change(approval_job,'waiting_approval','Original approval remains required')
            plan_request=app.conversations.submit(work_chat,work_project,'draft_plan','Owned synthetic plan')
            approval_draft=app.conversations.save_draft(plan_request,[{'path':'test.txt','description':'Do not execute this synthetic plan'}])
            app.project_queue.sync([(work_project,work_chat)])
            self.assertIn(work_token,[p['id'] for p in post('/projects',{},device)['projects']])
            self.assertIn(work_chat,[t['id'] for t in post('/threads',{'project':work_token},device)['threads']])
            def work_progress():return post('/shared-work',{'project':work_token,'thread':work_chat},device)
            with self.assertRaises(urllib.error.HTTPError):post('/shared-work',{'project':token,'thread':work_chat},device)
            observed=work_progress()
            self.assertEqual(observed['work']['counts'],{'running':1,'waiting_approval':1})
            self.assertEqual({j['id'] for j in observed['work']['jobs']},{fixture_job,approval_job})
            self.assertEqual(observed['planning']['requests'][0]['draft_id'],approval_draft)
            self.assertEqual(observed['planning']['requests'][0]['draft_state'],'draft')
            self.assertIn('original desktop review',observed['planning']['requests'][0]['next_action'])
            actual_jobs=[app.jobs.get(fixture_job),app.jobs.get(approval_job)]
            actual_approval=app.conversations.draft(approval_draft)
            def work_control(key,kind):
                return post('/shared-submit',{'project':work_token,'thread':work_chat,'request_id':key,'prompt':'','kind':kind},device)
            def work_receipt(key):return post('/shared-result',{'project':work_token,'request_id':key},device)
            work_control('f'*32,'hold')
            pump(lambda:work_receipt('f'*32)['state']=='accepted')
            hold_receipt=work_receipt('f'*32)
            self.assertTrue(work_progress()['policy']['task_held'])
            self.assertIn('Already running work continues',hold_receipt['detail'])
            self.assertEqual(app.current_chat,shared)
            self.assertEqual(app.input.get('1.0','end-1c'),'Unsent desktop exhibit budget')
            self.assertEqual([app.jobs.get(fixture_job),app.jobs.get(approval_job)],actual_jobs)
            self.assertEqual(app.conversations.draft(approval_draft),actual_approval)
            work_control('1'*32,'resume')
            pump(lambda:work_receipt('1'*32)['state']=='accepted')
            self.assertFalse(work_progress()['policy']['task_held'])
            self.assertEqual([app.jobs.get(fixture_job),app.jobs.get(approval_job)],actual_jobs)
            self.assertEqual(app.conversations.draft(approval_draft),actual_approval)
            self.assertEqual(app.current_chat,shared)
            self.assertEqual(app.input.get('1.0','end-1c'),'Unsent desktop exhibit budget')
            self.assertIn('Already running work continues',app.conversations.get(hold_receipt['request'])['response'])
            original_work_count=len(app.conversations.thread(work_chat))
            # Upload real synthetic image and text into an existing authorised
            # named-project conversation while the unrelated PC draft stays.
            attachment_chat=app.chats.create(work_project,'Owned mobile attachments')
            private_project=root/'Unshared fixture project';private_project.mkdir()
            other_project=str(private_project.resolve())
            other_chat=app.chats.create(other_project,'Unshared original chat')
            other_id=app.conversations.submit(other_chat,other_project,'chat','Unshared marker',discussion=True)
            untouched_other=app.conversations.get(other_id)
            untouched_draft=app.input.get('1.0','end-1c')
            # Real signed subject-review route in an unselected authorized
            # conversation while the original work records stay active.
            # Only the native model response boundary is substituted here.
            subject_chat=app.chats.create(work_project,'Owned subject review')
            source_id=app.conversations.submit(subject_chat,work_project,'chat','My amber clock theory: AMBER-OWNED-417.')
            app.conversations.change(source_id,'responded','Owned synthetic primary fact',response='Recorded original statement.')
            secondary_chat=app.chats.create(project,'Owned cross-project subject history')
            secondary_id=app.conversations.submit(secondary_chat,project,'chat','My amber map theory: AMBER-GENERAL-286.')
            app.conversations.change(secondary_id,'responded','Owned synthetic second granted project',response='Recorded original second statement.')
            foreign=app.conversations.submit(other_chat,other_project,'chat','Amber PRIVATE-OTHER-913.')
            app.conversations.change(foreign,'responded','Owned synthetic private fact',response='Not shared.')
            subject_key='a1'*16
            subject_prompt='Review what we discussed about amber'
            post('/shared-submit',{'project':work_token,'thread':subject_chat,'request_id':subject_key,
                'prompt':subject_prompt,'kind':'chat'},device)
            def subject_history():return post('/shared-history',{'project':work_token,'thread':subject_chat},device)['exchanges']
            def subject_receipt():return post('/shared-result',{'project':work_token,'request_id':subject_key},device)
            pump(lambda:subject_receipt()['state']=='accepted')
            subject_id=subject_receipt()['request']
            def subject_boundary(role,session,packet,**options):
                self.assertEqual(role,'receptionist')
                self.assertTrue(session.startswith('subject-recall-'))
                self.assertEqual(options.get('library_request'),subject_prompt)
                self.assertNotIn('PRIVATE-OTHER-913',packet)
                refs=[]
                if 'AMBER-OWNED-417' in packet:refs.append(f'C{source_id}: AMBER-OWNED-417')
                if 'AMBER-GENERAL-286' in packet:refs.append(f'C{secondary_id}: AMBER-GENERAL-286')
                return '; '.join(refs) or 'No further primary statement.'
            with patch.object(app.planner_client,'chat_as',side_effect=subject_boundary) as model:
                self.assertTrue(app._interactive_chat_tick(View({}, {},paused=True)))
                pump(lambda:subject_history()[-1]['state']=='responded')
                self.assertGreaterEqual(model.call_count,1)
            subject_answer=subject_history()[-1]['response']
            self.assertIn('AMBER-OWNED-417',subject_answer)
            self.assertIn('AMBER-GENERAL-286',subject_answer)
            self.assertIn('2 new exact source records retained',subject_answer)
            self.assertNotIn('PRIVATE-OTHER-913',subject_answer)
            from deepthort_local.permanent_memory import preferred_conversation_refs
            self.assertEqual(set(preferred_conversation_refs(app.jobs.path,work_project,subject_chat,subject_id+1,{'amber'})),{source_id})
            self.assertEqual(set(preferred_conversation_refs(app.jobs.path,project,secondary_chat,subject_id+1,{'amber'})),{secondary_id})
            self.assertEqual(app.current_chat,shared)
            self.assertEqual(app.input.get('1.0','end-1c'),untouched_draft)
            self.assertEqual([app.jobs.get(fixture_job),app.jobs.get(approval_job)],actual_jobs)
            self.assertEqual(app.conversations.get(other_id),untouched_other)
            # Valid 3x2 and 1x3 RGB PNGs made with stdlib; pixels are synthetic only.
            def png_chunk(kind,data):
                return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data)&0xffffffff)
            png=b'\x89PNG\r\n\x1a\n'+png_chunk(b'IHDR',struct.pack('>IIBBBBB',3,2,8,2,0,0,0))+png_chunk(b'IDAT',zlib.compress((b'\0'+b'\0\0\xff'+b'\xff\xff\xff'+b'\0\0\xff')*2))+png_chunk(b'IEND',b'')
            png2=b'\x89PNG\r\n\x1a\n'+png_chunk(b'IHDR',struct.pack('>IIBBBBB',1,3,8,2,0,0,0))+png_chunk(b'IDAT',zlib.compress(b'\0\xff\0\0'+b'\0\0\xff\xff'+b'\0\xff\0\0'))+png_chunk(b'IEND',b'')
            text_source='Synthetic source marker: MUSEUM-NOTE-624.'.encode('utf-8')
            import io,zipfile
            epub_marker='MUSEUM-EPUB-162'
            ebook=io.BytesIO()
            with zipfile.ZipFile(ebook,'w') as z:
                z.writestr('mimetype','application/epub+zip')
                z.writestr('META-INF/container.xml','<container><rootfiles><rootfile full-path="OPS/book.opf"/></rootfiles></container>')
                z.writestr('OPS/book.opf','<package><manifest><item id="ch" href="chapter.xhtml" media-type="application/xhtml+xml"/></manifest><spine><itemref idref="ch"/></spine></package>')
                z.writestr('OPS/chapter.xhtml','<html><body><p>'+epub_marker+'</p></body></html>')
            epub=ebook.getvalue()
            # Real, minimal one-page PDF with Helvetica text and valid xref.
            pdf_marker='MUSEUM-PDF-853'
            content=('BT /F1 12 Tf 10 20 Td ('+pdf_marker+') Tj ET').encode('ascii')
            objects=[b'<< /Type /Catalog /Pages 2 0 R >>', b'<< /Type /Pages /Count 1 /Kids [3 0 R] >>',
                b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 100] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',
                b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',b'<< /Length '+str(len(content)).encode()+b' >>\nstream\n'+content+b'\nendstream']
            pdf=bytearray(b'%PDF-1.4\n');offsets=[0]
            for index,obj in enumerate(objects,1):
                offsets.append(len(pdf));pdf.extend(f'{index} 0 obj\n'.encode()+obj+b'\nendobj\n')
            xref=len(pdf);pdf.extend(b'xref\n0 6\n0000000000 65535 f \n')
            for offset in offsets[1:]:pdf.extend(f'{offset:010d} 00000 n \n'.encode())
            pdf.extend(f'trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode());pdf=bytes(pdf)
            image_id='3'*32;text_id='4'*32;pdf_id='6'*32;attachment_key='5'*32;image2_id='7'*32;epub_id='8'*32
            def upload(file_id,name,mime,body,*,scope=work_token,thread=attachment_chat):
                meta=json.dumps({'project':scope,'thread':thread,'file_id':file_id,'name':name,'mime':mime,
                     'size':len(body),'digest':sha(body)},separators=(',',':')).encode()
                return post('/shared-upload',struct.pack('>I',len(meta))+meta+body,device)
            with self.assertRaises(urllib.error.HTTPError):upload(image_id,'Tile.png','image/png',png,scope=token)
            with self.assertRaises(urllib.error.HTTPError):upload(image_id,'Tile.png','image/png',png,scope=sha(other_project.encode()),thread=other_chat)
            self.assertEqual(upload(image_id,'Tile.png','image/png',png),{'file_id':image_id,'digest':sha(png),'size':len(png)})
            self.assertEqual(upload(text_id,'Exhibit.txt','text/plain',text_source),{'file_id':text_id,'digest':sha(text_source),'size':len(text_source)})
            self.assertEqual(upload(pdf_id,'Catalogue.pdf','application/pdf',pdf),{'file_id':pdf_id,'digest':sha(pdf),'size':len(pdf)})
            self.assertEqual(upload(image2_id,'Stripe.png','image/png',png2)['digest'],sha(png2))
            self.assertEqual(upload(epub_id,'Archive.epub','application/epub+zip',epub)['digest'],sha(epub))
            self.assertEqual(upload(image_id,'Tile.png','image/png',png)['digest'],sha(png))
            with self.assertRaises(urllib.error.HTTPError):upload(image_id,'Tile.png','image/png',png2)
            with self.assertRaises(urllib.error.HTTPError):upload('9'*32,'../escape.txt','text/plain',b'escape')
            with self.assertRaises(urllib.error.HTTPError):upload('9'*32,'Wrong.png','image/png',b'not a PNG')
            self.assertEqual(app.conversations.thread(attachment_chat),[])
            attachment_prompt='What is the identifying phrase in the supplied note and what do the two pictures depict? Include the identifying PDF and EPUB phrases.'
            attachment_payload={'project':work_token,'thread':attachment_chat,'request_id':attachment_key,
                'prompt':attachment_prompt,'kind':'chat','files':[image_id,text_id,pdf_id,image2_id,epub_id]}
            post('/shared-submit',attachment_payload,device)
            def attachment_receipt():return post('/shared-result',{'project':work_token,'request_id':attachment_key},device)
            def attachment_history():return post('/shared-history',{'project':work_token,'thread':attachment_chat},device)['exchanges']
            pump(lambda:attachment_receipt()['state']=='accepted')
            attachment_row=app.conversations.thread(attachment_chat)[0]
            self.assertEqual(attachment_row['id'],attachment_receipt()['request'])
            self.assertEqual((attachment_row['project'],attachment_row['chat_id']),(work_project,attachment_chat))
            self.assertFalse(app.conversations.discussion_chat(attachment_row['id']))
            original_paths=[Path(p) for p in json.loads(attachment_row['attachments'])]
            self.assertEqual([p.name for p in original_paths],['Tile.png','Exhibit.txt','Catalogue.pdf','Stripe.png','Archive.epub'])
            self.assertEqual([p.read_bytes() for p in original_paths],[png,text_source,pdf,png2,epub])
            source_slots=[(image_id,'Tile.png',original_paths[0]),(text_id,'Exhibit.txt',original_paths[1]),(pdf_id,'Catalogue.pdf',original_paths[2]),(image2_id,'Stripe.png',original_paths[3]),(epub_id,'Archive.epub',original_paths[4])]
            assert_owned_attachment_paths(self,mobile_folder(),device,source_slots)
            # Exact path guard must not accept even a different existing
            # slot inside the private root, or an actual outside file.
            with self.assertRaisesRegex(AssertionError,'exact paired'):
                assert_owned_attachment_paths(self,mobile_folder(),device,[(image_id,'Tile.png',original_paths[1])])
            outside=root/'outside-mobile-fixture.txt';outside.write_bytes(b'Owned synthetic outside path')
            with self.assertRaisesRegex(AssertionError,'escaped canonical'):
                assert_owned_attachment_paths(self,mobile_folder(),device,[(image_id,'Tile.png',outside)])
            self.assertEqual(attachment_history()[0]['attachments'],['Tile.png','Exhibit.txt','Catalogue.pdf','Stripe.png','Archive.epub'])
            # Real original extraction and dispatcher. Only the two inference
            # exits are substituted; the attachment paths, model packet, native
            # Tk event loop and durable response are exercised.
            from deepthort_local.media_tools import extract_attachment
            import pypdf
            self.assertEqual(pypdf.__version__,'7.1.1')
            self.assertEqual(extract_attachment(original_paths[1]),text_source.decode())
            self.assertIn(pdf_marker,extract_attachment(original_paths[2]))
            self.assertIn(epub_marker,extract_attachment(original_paths[4]))
            caption='synthetic blue and white tile pixels'
            caption2='synthetic red and cyan stripe pixels'
            answer_with_files='The supplied marker is MUSEUM-NOTE-624; the pictures differ; PDF marker MUSEUM-PDF-853; EPUB marker MUSEUM-EPUB-162.'
            from deepthort_local.chat_capabilities import attachment_reply_with_provenance
            displayed_answer=attachment_reply_with_provenance(answer_with_files)
            def vision_boundary(argv,label):
                self.assertEqual(Path(argv[1]).name,'vision_caption.mjs')
                paths=[Path(path) for path in argv[2:]]
                self.assertEqual(paths,[original_paths[0],original_paths[3]])
                self.assertIn(label,('Read chat picture','Read attached image'))
                results=[]
                for path in paths:
                    expected,observation=(png,caption) if path==original_paths[0] else (png2,caption2)
                    self.assertEqual(path.read_bytes(),expected)
                    results.append('IMAGE_CAPTION_JSON: '+json.dumps({'caption':observation,'image':str(path)}))
                return '\n'.join(results)
            with patch.object(app,'_capture_media_process',side_effect=vision_boundary) as vision,patch.object(app.planner_client,'chat',return_value=answer_with_files) as model:
                app._execute_conversation(attachment_row)
                pump(lambda:attachment_history()[0]['state'] not in ('pending','running','waiting_sources'))
                actual_attachment=app.conversations.get(attachment_row['id'])
                self.assertEqual(actual_attachment['state'],'responded',
                    f"Original attachment route ended in {actual_attachment['state']}: {actual_attachment['detail']}")
                vision.assert_called_once();self.assertEqual(vision.call_args.args[1],'Read chat picture');model.assert_called_once()
                packet=model.call_args.args[1]
                self.assertIn(text_source.decode(),packet)
                self.assertIn(caption,packet)
                self.assertIn(caption2,packet)
                self.assertIn('Tile.png (SHA-256 '+sha(png),packet)
                self.assertIn('Stripe.png (SHA-256 '+sha(png2),packet)
                self.assertIn(epub_marker,packet)
                self.assertIn('EPUB section 1 (chapter.xhtml)',packet)
                self.assertIn(pdf_marker,packet)
                self.assertIn('Catalogue.pdf',packet)
                self.assertIn('Exhibit.txt',packet)
            self.assertEqual(attachment_history()[0]['response'],displayed_answer)
            # Also exercise the original queued-job entry point. This local
            # synthetic job is a read-only legacy chat job, not team execution
            # or an approval. Neither the phone nor this fixture may write files.
            queue_chat=app.chats.create(work_project,'Owned queued attachment analysis')
            queued_id=app.jobs.submit(work_project,queue_chat,'chat','Compare the two pictures and identify the text files',attachments=[str(p) for p in original_paths])
            app.project_queue.sync([(work_project,queue_chat)])
            with patch.object(app,'_capture_media_process',side_effect=vision_boundary) as vision,patch.object(app.client,'chat',return_value=answer_with_files) as model:
                app._execute_job(app.jobs.get(queued_id))
                pump(lambda:app.jobs.get(queued_id)['state'] not in ('queued','running','waiting_sources'))
                actual_queue=app.jobs.get(queued_id)
                self.assertEqual(actual_queue['state'],'responded',
                    f"Original queued attachment route ended in {actual_queue['state']}: {actual_queue['detail']}")
                vision.assert_called_once();self.assertEqual(vision.call_args.args[1],'Read attached image');model.assert_called_once()
                queue_packet=model.call_args.args[1]
                for marker in (caption,caption2,sha(png),sha(png2),pdf_marker,epub_marker,text_source.decode()):
                    self.assertIn(marker,queue_packet)
            self.assertEqual(app.jobs.get(queued_id)['result'],displayed_answer)
            # Actual signed foreground attachment request in another
            # authorized chat, without routing to the team or changing the PC.
            text_chat=app.chats.create(work_project,'Owned foreground text attachment')
            text_file='a2'*16;text_request='a3'*16
            text_bytes=b'Original foreground note: EXHIBIT-FOREGROUND-781.'
            upload(text_file,'Label.txt','text/plain',text_bytes,thread=text_chat)
            text_prompt='What does the attached note say?'
            post('/shared-submit',{'project':work_token,'thread':text_chat,'request_id':text_request,
                'prompt':text_prompt,'kind':'chat','files':[text_file]},device)
            def text_receipt():return post('/shared-result',{'project':work_token,'request_id':text_request},device)
            def text_history():return post('/shared-history',{'project':work_token,'thread':text_chat},device)['exchanges']
            pump(lambda:text_receipt()['state']=='accepted')
            text_row=app.conversations.get(text_receipt()['request'])
            self.assertTrue(host.attachment_reply_scope(text_row))
            with patch.object(app.planner_client,'chat_as',return_value='Label.txt says EXHIBIT-FOREGROUND-781.') as model:
                self.assertTrue(app._interactive_chat_tick(View({}, {},paused=True)))
                pump(lambda:text_history()[-1]['state']=='responded')
                model.assert_called_once()
                self.assertEqual(model.call_args.args[0],'receptionist')
                self.assertIn(text_bytes.decode(),model.call_args.args[2])
            text_answer=text_history()[-1]['response']
            self.assertIn('EXHIBIT-FOREGROUND-781',text_answer)
            self.assertEqual(app.input.get('1.0','end-1c'),untouched_draft)
            self.assertEqual(app.current_chat,shared)
            self.assertEqual(app.conversations.get(other_id),untouched_other)
            self.assertEqual(app.conversations.draft(approval_draft),actual_approval)
            self.assertEqual([app.jobs.get(fixture_job),app.jobs.get(approval_job)],actual_jobs)
            post('/shared-submit',attachment_payload,device);app.update()
            self.assertEqual(len(app.conversations.thread(attachment_chat)),1)
            # Test the exact crash window after original commit and body
            # release but before transport-side durable linkage. Replaying
            # must validate original bytes and find the same original row.
            with closing(sqlite3.connect(host.db)) as db,db:
                db.execute('UPDATE shared_requests SET original_id=NULL WHERE device=? AND request_key=?',(device,attachment_key))
            with self.assertRaisesRegex(sqlite3.ProgrammingError,'closed'):db.execute('SELECT 1')
            # Simulate lost transport linkage after the original hold transaction
            # committed, followed by an intentionally released hold. On restart
            # the same request must only recover its receipt, never reapply it.
            with closing(sqlite3.connect(host.db)) as db,db:
                db.execute('UPDATE shared_requests SET original_id=NULL,result_chat=NULL,result_detail=NULL WHERE device=? AND request_key=?',(device,'f'*32))
            with self.assertRaisesRegex(sqlite3.ProgrammingError,'closed'):db.execute('SELECT 1')
            app.input.delete('1.0','end')
            pin=host.pin
            close()
            app=cls()
            pump(lambda:getattr(app,'_mobile_controller',None) is not None)
            self.assertEqual(app._mobile_controller.bridge.pin,pin)
            self.assertEqual(messages()[-1]['content'],'Receptionist AI: '+answer)
            self.assertEqual(len(app.conversations.thread(chat)),2)
            self.assertEqual(shared_history()[-1]['response'],'Receptionist AI: A submerged glass library could preserve sound.')
            self.assertIn((created,'Phone exhibit ideas'),app.chats.list(project))
            pump(lambda:work_receipt('f'*32)['state']=='accepted')
            self.assertEqual(work_receipt('f'*32),hold_receipt)
            pump(lambda:attachment_receipt()['state']=='accepted')
            self.assertEqual(attachment_receipt()['request'],attachment_row['id'])
            self.assertEqual(attachment_history()[0]['response'],displayed_answer)
            self.assertEqual(subject_history()[-1]['response'],subject_answer)
            self.assertEqual(text_history()[-1]['response'],text_answer)
            self.assertEqual(set(preferred_conversation_refs(app.jobs.path,work_project,subject_chat,subject_id+1,{'amber'})),{source_id})
            self.assertEqual(set(preferred_conversation_refs(app.jobs.path,project,secondary_chat,subject_id+1,{'amber'})),{secondary_id})
            self.assertEqual(len(app.conversations.thread(attachment_chat)),1)
            self.assertEqual([p.read_bytes() for p in original_paths],[png,text_source,pdf,png2,epub])
            self.assertEqual(app.conversations.get(other_id),untouched_other)
            self.assertEqual(upload(image_id,'Tile.png','image/png',png)['digest'],sha(png))
            post('/shared-submit',attachment_payload,device);app.update()
            self.assertEqual(len(app.conversations.thread(attachment_chat)),1)
            self.assertFalse(work_progress()['policy']['task_held'])
            self.assertEqual(len(app.conversations.thread(work_chat)),original_work_count)
            # The desktop's normal restart recovery may update a synthetic
            # running record. A duplicate mobile operation does not alter it.
            restarted_jobs=[app.jobs.get(fixture_job),app.jobs.get(approval_job)]
            restarted_approval=app.conversations.draft(approval_draft)
            work_control('f'*32,'hold');app.update()
            self.assertFalse(work_progress()['policy']['task_held'])
            self.assertEqual([app.jobs.get(fixture_job),app.jobs.get(approval_job)],restarted_jobs)
            self.assertEqual(app.conversations.draft(approval_draft),restarted_approval)
            self.assertEqual(len(app.conversations.thread(work_chat)),original_work_count)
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
            with self.assertRaises(urllib.error.HTTPError):work_progress()
            with self.assertRaises(urllib.error.HTTPError):work_control('2'*32,'hold')
            with self.assertRaises(urllib.error.HTTPError):attachment_history()
            with self.assertRaises(urllib.error.HTTPError):subject_history()
            with self.assertRaises(urllib.error.HTTPError):text_history()
            with self.assertRaises(urllib.error.HTTPError):upload(image_id,'Tile.png','image/png',png)
            with self.assertRaises(urllib.error.HTTPError):post('/shared-submit',attachment_payload,device)
            self.assertEqual([p.read_bytes() for p in original_paths],[png,text_source,pdf,png2,epub])
if __name__=='__main__':unittest.main(verbosity=2)
