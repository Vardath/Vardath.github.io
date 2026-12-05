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
