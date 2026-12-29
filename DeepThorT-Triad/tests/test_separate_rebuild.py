import tempfile
import unittest
from pathlib import Path
from deepthort_local.separate_rebuild import request,destination
from deepthort_local.github_self_workspace import linked

EXACT=r'examine the app code in d:\Cobble, identify areas for improvement and follow all potential workflows to see if you can improve them, make a new folder called d:\CobbleUpgraded and rebuild the app there with the upgrades and improvements and fixes'

class SeparateRebuildTests(unittest.TestCase):
    def test_explicit_request_preserves_both_paths(self):
        self.assertEqual(request(EXACT),(r'd:\Cobble',r'd:\CobbleUpgraded'))
        self.assertIsNone(request('Tell me how to '+EXACT))
        self.assertIsNone(request(EXACT.replace('CobbleUpgraded','Cobble')))
        self.assertIsNone(request(EXACT.replace('CobbleUpgraded',r'Elsewhere\Cobble')))
        self.assertIsNone(request(EXACT.replace('CobbleUpgraded','AUX')))

    def test_installed_trace_audit_next_use_and_remake_wording(self):
        brief=(r'examine d:\Cobble and the app it contains including all documentation. '
               'next identify any problems in the app, follow all workflows and find any errors, '
               r'next use d:\CobbleUpgraded and remake the app but better, it is an autonomous '
               'development app, it should be capable of making entire games and programs from a prompt '
               'input, upgrade the interface, I want a sleek modern look and a real dragon lattice border with colour change options')
        self.assertEqual(request(brief),(r'd:\Cobble',r'd:\CobbleUpgraded'))
        self.assertIsNone(request(brief.replace(r'd:\CobbleUpgraded',r'e:\CobbleUpgraded')))
        self.assertIsNone(request(brief.replace('and remake','and do not remake')))
        self.assertIsNone(request('Explain how to '+brief))

    def test_trace_accepts_existing_named_checkout_phrasing(self):
        brief=(r'examine d:\Cobble, read its documentation, learn its code and workflows, identify problems and blocks to work, '
               r'create a new folder called d:\CobbleUpgraded or use that one if it exists, rebuild the app from scratch in that folder but upgraded and working')
        self.assertEqual(request(brief),(r'd:\Cobble',r'd:\CobbleUpgraded'))

    def test_validated_sibling_is_unmodified_until_worker_creates_it(self):
        with tempfile.TemporaryDirectory() as folder:
            base=Path(folder)
            root=base/'Cobble'
            root.mkdir();(root/'protected.txt').write_text('do not modify')
            target=base/'CobbleUpgraded'
            self.assertEqual(destination(root,root,target,linked=linked),target)
            self.assertFalse(target.exists())
            target.mkdir()
            (target/'existing.txt').write_text('keep me')
            with self.assertRaisesRegex(ValueError,'new or empty'):
                destination(root,root,target,linked=linked)
            self.assertEqual((target/'existing.txt').read_text(),'keep me')
            with self.assertRaises(ValueError):destination(root,root,root/'nested',linked=linked)


class CompleteCheckoutTests(unittest.TestCase):
    def setUp(self):
        from deepthort_local import github_self_workspace as workspace
        from unittest.mock import patch
        from urllib.parse import unquote
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base=Path(temp.name).resolve()
        self.live=self.base/'Cobble'
        self.live.mkdir()
        self.state=self.live/'state'
        self.state.mkdir()
        self.target=self.base/'CobbleUpgraded'
        self.target.mkdir()
        self.work=workspace
        self.files={'desktop_app.py':b'# pinned source\n'}
        self.files.update({f'deepthort_local/asset_probes/step_{i}.py':b'# pinned source\n' for i in range(32)})
        self.pin={p:{'size':len(raw),'git_sha':workspace.git_blob(raw)} for p,raw in self.files.items()}
        for name,raw in self.files.items():
            path=self.live/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
        self.downloads=[]
        def fetch(url):
            file=unquote(url.split('/DeepThorT-Triad/',1)[1])
            self.downloads.append(file)
            return self.files[file]
        self.patch=patch
        for p in (patch.object(workspace,'source_tree',return_value=('a'*40,'b'*40,self.pin)),
                  patch.object(workspace,'_fetch',side_effect=fetch)):
            p.start()
            self.addCleanup(p.stop)

    def packaged_origin(self):
        files={name:self.work.sha(raw) for name,raw in self.files.items()}
        raw=self.work.source_origin_bytes({'commit':'a'*40,'tree':'b'*40,'files':files},files)
        (self.live/self.work.SOURCE_ORIGIN).write_bytes(raw)
        return files
    def test_rebuild_pins_exact_installed_source_not_moving_main(self):
        files=self.packaged_origin()
        with self.patch.object(self.work,'source_tree',return_value=('a'*40,'b'*40,self.pin)) as select:
            result=self.work.prepare(self.live,self.state,self.target)
        select.assert_called_once_with('a'*40)
        self.assertEqual(result['files'],files)
        self.assertEqual(self.downloads,[])
        self.assertEqual(self.work.verify_installed_source_origin(self.live,
            expected_commit='a'*40,expected_tree='b'*40)['files'],files)
    def test_owned_installed_source_rebuild_receipt_preserves_exact_bytes(self):
        from ci_installed_source_rebuild import verify
        self.packaged_origin()
        receipt={'source_commit':'a'*40,'source_tree':'b'*40,
            'source_origin_sha256':self.work.sha((self.live/self.work.SOURCE_ORIGIN).read_bytes())}
        proof=verify(self.live,receipt)
        self.assertEqual(proof['source_files'],len(self.files))
        self.assertTrue(proof['exact_source_bytes'] and proof['original_unchanged'] and proof['source_only_workspace'])
        self.assertFalse(proof['whole_app_self_upgrade_verified'])
        self.assertEqual(self.downloads,[])
    def test_changed_installed_origin_source_and_wrong_public_tree_fail_closed(self):
        self.packaged_origin()
        (self.live/'desktop_app.py').write_text('Changed live source.')
        with self.patch.object(self.work,'source_tree') as select:
            with self.assertRaisesRegex(ValueError,'Installed source changed since packaging'):
                self.work.prepare(self.live,self.state,self.target)
        select.assert_not_called()
        self.assertEqual(list(self.target.iterdir()),[])
        (self.live/'desktop_app.py').write_bytes(self.files['desktop_app.py'])
        with self.patch.object(self.work,'source_tree',return_value=('a'*40,'c'*40,self.pin)):
            with self.assertRaisesRegex(ValueError,'differs from its public GitHub revision'):
                self.work.prepare(self.live,self.state,self.target)
        self.assertEqual(list(self.target.iterdir()),[])
    def test_modified_package_is_not_misrepresented_as_an_exact_public_checkout(self):
        files=self.packaged_origin()
        changed=dict(files,**{'desktop_app.py':self.work.sha(b'local change')})
        raw=self.work.source_origin_bytes({'commit':'a'*40,'tree':'b'*40,'files':files},changed)
        (self.live/self.work.SOURCE_ORIGIN).write_bytes(raw)
        with self.assertRaisesRegex(ValueError,'not an exact public checkout'):
            self.work.prepare(self.live,self.state,self.target)
        self.assertEqual(list(self.target.iterdir()),[])

    def test_complete_checkout_recovers_from_unsafe_installed_cache_path(self):
        from threading import current_thread
        from deepthort_local.workspace import WorkspaceError
        stage=[]
        target=self.work._target
        invalid='deepthort_local/asset_probes/step_9.py'
        (self.live/invalid).write_text('local bytes must not be used or overwritten')
        def inspect(root,name):
            if root==self.live and name==invalid:raise WorkspaceError('File escapes the selected project')
            if root.name=='source':self.assertIs(current_thread(),owner)
            return target(root,name)
        owner=current_thread()
        with self.patch.object(self.work,'_target',side_effect=inspect):
            meta=self.work.prepare(self.live,self.state,self.target,stage=stage.append)
        self.assertEqual(self.downloads,[invalid])
        self.assertEqual(meta,self.work.lookup(self.live,self.state,self.target))
        self.assertEqual(meta['files'],{name:self.work.sha(raw) for name,raw in self.files.items()})
        self.assertTrue(all((self.target/name).read_bytes()==raw for name,raw in self.files.items()))
        self.assertIn('local bytes must not', (self.live/invalid).read_text())
        self.assertIn('GitHub source verified: 33/33 files',stage)

    def test_staging_escape_stays_blocked_and_names_file(self):
        from deepthort_local.workspace import WorkspaceError
        original=self.work._target
        def inspect(root,name):
            if root.name=='source' and name=='desktop_app.py':
                raise WorkspaceError('File escapes the selected project')
            return original(root,name)
        with self.patch.object(self.work,'_target',side_effect=inspect), \
             self.assertRaisesRegex(ValueError,'Cannot stage verified source desktop_app.py: File escapes'):
            self.work.prepare(self.live,self.state,self.target)
        self.assertEqual(list(self.target.iterdir()),[])
        self.assertEqual(list((self.state/'github-self-workspaces').iterdir()),[])

    def test_rename_failure_does_not_make_partial_checkout_reusable(self):
        with self.patch.object(self.work.os,'replace',side_effect=PermissionError('fixture denied rename')), \
             self.assertRaisesRegex(PermissionError,'fixture denied rename'):
            self.work.prepare(self.live,self.state,self.target)
        self.assertEqual(list(self.target.iterdir()),[])
        with self.assertRaisesRegex(ValueError,'Select a source workspace'):
            self.work.lookup(self.live,self.state,self.target)

    def test_bad_download_is_rejected_without_publication(self):
        self.pin['desktop_app.py']['git_sha']='0'*40
        with self.assertRaisesRegex(ValueError,'Source blob verification failed: desktop_app.py'):
            self.work.prepare(self.live,self.state,self.target)
        self.assertEqual(list(self.target.iterdir()),[])

    def test_occupied_copy_requires_permission_and_never_uses_child(self):
        (self.target/'desktop_app.py').write_bytes(b'older copy')
        keep=self.target/'Cobble-Source'
        keep.mkdir()
        (keep/'keep.txt').write_bytes(b'keep')
        with self.assertRaisesRegex(ValueError,'No subfolder was created'):
            self.work.prepare_direct(self.live,self.state,self.live,self.target)
        self.assertEqual((self.target/'desktop_app.py').read_bytes(),b'older copy')
        self.assertEqual((keep/'keep.txt').read_bytes(),b'keep')
        self.assertEqual(set(self.target.iterdir()),{self.target/'desktop_app.py',keep})

    def test_authorized_replacement_uses_exact_destination(self):
        (self.target/'desktop_app.py').write_bytes(b'older copy')
        (self.target/'state').mkdir()
        (self.target/'state'/'local.db').write_bytes(b'private state')
        meta=self.work.prepare_direct(self.live,self.state,self.live,self.target,replace_existing=True)
        self.assertEqual(meta['workspace'],str(self.target))
        self.assertEqual(meta,self.work.lookup(self.live,self.state,self.target))
        self.assertEqual((self.target/'desktop_app.py').read_bytes(),self.files['desktop_app.py'])
        self.assertFalse((self.target/'Cobble-Source').exists())
        self.assertFalse((self.target/'state').exists())
        self.assertNotIn('replacement_cleanup_pending',meta)
        self.assertEqual(list(self.base.glob('.cobble-replace-*')),[])
        self.assertEqual(self.work.prepare_direct(self.live,self.state,self.live,self.target),meta)

    def test_failed_direct_checkout_leaves_the_existing_copy_intact(self):
        (self.target/'keep.txt').write_bytes(b'keep')
        with self.patch.object(self.work,'source_tree',side_effect=OSError('offline')):
            with self.assertRaisesRegex(OSError,'offline'):
                self.work.prepare_direct(self.live,self.state,self.live,self.target,replace_existing=True)
        self.assertEqual(list(self.target.iterdir()),[self.target/'keep.txt'])
        self.assertEqual((self.target/'keep.txt').read_bytes(),b'keep')

    def test_failed_promotion_restores_authorized_old_copy(self):
        (self.target/'keep.txt').write_bytes(b'keep')
        with self.patch.object(self.work.os,'replace',side_effect=PermissionError('fixture denied rename')):
            with self.assertRaisesRegex(PermissionError,'fixture denied rename'):
                self.work.prepare_direct(self.live,self.state,self.live,self.target,replace_existing=True)
        self.assertEqual((self.target/'keep.txt').read_bytes(),b'keep')
        self.assertEqual(list(self.base.glob('.cobble-replace-*')),[])
        self.assertIsNone(self.work.lookup(self.live,self.state,self.target,optional=True))

    def test_cleanup_failure_is_recorded_and_no_extra_copy_on_repeat(self):
        (self.target/'keep.txt').write_bytes(b'locked')
        original=self.work.shutil.rmtree
        def fixture(path,*args,**kwargs):
            if Path(path).name=='previous':raise PermissionError('fixture locked file')
            return original(path,*args,**kwargs)
        notes=[]
        with self.patch.object(self.work.shutil,'rmtree',side_effect=fixture):
            meta=self.work.prepare_direct(self.live,self.state,self.live,self.target,replace_existing=True,stage=notes.append)
            self.assertEqual(self.work.prepare_direct(self.live,self.state,self.live,self.target,replace_existing=True),meta)
        remaining=Path(meta['replacement_cleanup_pending'])
        self.assertEqual((remaining/'keep.txt').read_bytes(),b'locked')
        self.assertEqual((self.target/'desktop_app.py').read_bytes(),self.files['desktop_app.py'])
        self.assertEqual(list(self.base.glob('.cobble-replace-*')),[remaining.parent])
        self.assertTrue(any('Could not finish deleting' in note and str(remaining.parent) in note for note in notes))

    def test_authorized_cleanup_does_not_follow_old_directory_links(self):
        link=self.target/'linked-live'
        import os
        if os.name=='nt':
            import subprocess
            subprocess.run(['cmd.exe','/d','/c','mklink','/j',str(link),str(self.live)],
                           check=True,capture_output=True)
        else:
            try:link.symlink_to(self.live,target_is_directory=True)
            except (NotImplementedError,OSError):self.skipTest('Directory symlinks unavailable on this machine')
        self.work.prepare_direct(self.live,self.state,self.live,self.target,replace_existing=True)
        self.assertTrue((self.live/'state').is_dir())
        self.assertEqual((self.live/'desktop_app.py').read_bytes(),self.files['desktop_app.py'])
        self.assertEqual(list(self.base.glob('.cobble-replace-*')),[])

    def test_interrupted_swap_exposes_existing_copy_and_does_not_create_another(self):
        from deepthort_local.separate_rebuild import replacement_staging_path
        (self.target/'keep.txt').write_text('recover me')
        holding=replacement_staging_path(self.target)
        holding.mkdir()
        self.target.rename(holding/'previous')
        with self.assertRaisesRegex(ValueError,'prior replacement did not finish'):
            self.work.prepare_direct(self.live,self.state,self.live,self.target,replace_existing=True)
        self.assertFalse(self.target.exists())
        self.assertEqual((holding/'previous'/'keep.txt').read_text(),'recover me')
        self.assertEqual(list(self.base.glob('.cobble-replace-*')),[holding])

    def test_replacement_cannot_target_live_install(self):
        with self.assertRaisesRegex(ValueError,'outside the live installation'):
            self.work.prepare_direct(self.live,self.state,self.live,self.live,replace_existing=True)
        self.assertEqual((self.live/'desktop_app.py').read_bytes(),self.files['desktop_app.py'])

    def test_verified_top_level_workspace_is_reused(self):
        meta=self.work.prepare_direct(self.live,self.state,self.live,self.target)
        self.assertEqual(meta['workspace'],str(self.target))
        with self.patch.object(self.work,'prepare',side_effect=AssertionError('must reuse verified root')):
            self.assertEqual(meta,self.work.prepare_direct(self.live,self.state,self.live,self.target))

    def test_chat_uses_existing_named_copy_and_queues_original_brief_no_dialogs(self):
        import queue
        from threading import Thread
        from types import SimpleNamespace
        from unittest.mock import Mock
        from desktop_app import DeepThorTDesktop
        from deepthort_local.conversation_workflow import ConversationStore
        (self.target/'desktop_app.py').write_bytes(b'older copy')
        conv=ConversationStore(self.state/'conversations.sqlite3')
        brief=EXACT+'; add a proper Windows installer. I have copied an older version into the destination but feel free to delete it and start fresh.'
        ident=conv.submit('owner-chat',str(self.target),'chat',brief)
        conv.change(ident,'running','fixture',allowed=('pending',))
        ui=SimpleNamespace(conversations=conv,events=queue.Queue(),_quitting=False,
                           _project_work_is_enabled=lambda:True,_project_key=lambda:str(self.target),
                           _reload_chat=Mock(),_log=Mock(),after=Mock(),node_ready=True,
                           chats=SimpleNamespace(create=Mock(return_value='source-chat')),
                           project_queue=SimpleNamespace(sync=Mock()),_refresh_jobs=Mock())
        for method in ('_run_github_self_update','_handle_events','_queue_direct_source'):
            setattr(ui,method,getattr(DeepThorTDesktop,method).__get__(ui))
        with (self.patch('desktop_app.ROOT',self.live),self.patch('desktop_app.STATE',self.state),
              self.patch('desktop_app.threading.Thread',side_effect=lambda **kw:SimpleNamespace(start=kw['target'])
                  if kw.get('name')=='GitHub-self-development-source' else Thread(**kw)),
              self.patch('desktop_app.filedialog.askdirectory',side_effect=AssertionError('no picker')),
              self.patch('desktop_app.messagebox.askyesno',side_effect=AssertionError('no draft approval'))):
            DeepThorTDesktop._offer_separate_rebuild(ui,brief,str(self.live),str(self.target),request_id=ident,replace_existing=True)
            ui._handle_events()
        expected=str(self.target)
        self.assertIn('Planning request',conv.get(ident)['response'])
        self.assertIn(expected,conv.get(ident)['response'])
        plan=conv.get(ident+1)
        self.assertTrue(conv.direct_source(plan))
        self.assertEqual(plan['project'],expected)
        self.assertEqual(plan['state'],'pending')
        self.assertTrue(plan['prompt'].startswith(brief+'\n'))
        ui.project_queue.sync.assert_called_once_with([(expected,'source-chat')])
        self.assertNotIn('Cleanup could not finish',conv.get(ident)['response'])
        self.assertEqual(list(self.base.glob('.cobble-replace-*')),[])
        self.assertEqual((self.target/'desktop_app.py').read_bytes(),self.files['desktop_app.py'])
        self.assertEqual((self.live/'desktop_app.py').read_bytes(),self.files['desktop_app.py'])
