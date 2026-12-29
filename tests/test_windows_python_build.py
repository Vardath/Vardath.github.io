import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from deepthort_local import windows_build_router as router
from deepthort_local import windows_python_build as pybuild


class PythonBuildTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(prefix='cobble generic exe ')
        self.addCleanup(tmp.cleanup)
        base=Path(tmp.name).resolve()
        self.live=base/'Cobble';self.live.mkdir()
        self.state=self.live/'state';self.state.mkdir()
        self.project=base/'Project';self.project.mkdir()
        self.entry=self.project/'app.py'
        self.entry.write_text('from helpers import message\nprint(message())\n',encoding='utf-8')
        (self.project/'helpers.py').write_text('def message(): return "cobble-python-smoke"\n',encoding='utf-8')

    def build(self,**options):
        return pybuild.build(self.project,'app.py','project.exe',live=self.live,state=self.state,**options)

    def test_normal_language_routes_to_entry_without_converting_language(self):
        self.assertEqual(router.request('Build an executable from app.py'),('entry','app.py','app.exe'))
        self.assertEqual(router.request('Turn this app into a Windows executable'),('auto',None,None))
        self.assertEqual(router.request(r'Package src\main.py into standalone.exe'),
                         ('entry','src/main.py','standalone.exe'))
        self.assertEqual(router.request('Compile main.rs into game.exe'),('entry','main.rs','game.exe'))
        self.assertIsNone(router.request('Do not compile app.py into app.exe'))
        self.assertEqual(router.detect(self.project),'app.py')
        (self.project/'Cargo.toml').touch()
        with self.assertRaisesRegex(ValueError,'Cargo.toml'):
            router.detect(self.project)
        with self.assertRaisesRegex(ValueError,'Rust/Cargo'):
            router.build('entry',self.project,'main.rs','game.exe',live=self.live,state=self.state,
                         exclude=(),cancelled=lambda:False)

    def test_snapshot_preserves_app_modules_but_not_hooks_or_private_files(self):
        (self.project/'hook-demo.py').write_text('raise Exception("never used")',encoding='utf-8')
        (self.project/'secrets.py').write_text('private_key="not to be packaged"',encoding='utf-8')
        (self.project/'setup.spec').write_text('raise Exception("never used")',encoding='utf-8')
        cache=self.project/'runtime';cache.mkdir();(cache/'ignored.py').touch()
        def fake(files,entry,**kwargs):
            self.assertEqual(entry,'app.py')
            self.assertEqual(set(files),{'app.py','helpers.py'})
            return b'test fixture exe'
        with patch.object(pybuild,'compile_snapshot',side_effect=fake):
            result=self.build()
        self.assertFalse(result['executed'])
        self.assertEqual(Path(result['output']).read_bytes(),b'test fixture exe')

    def test_changed_app_source_does_not_publish_executable(self):
        def changed(*args,**kwargs):
            self.entry.write_text('print("changed")',encoding='utf-8')
            return b'test fixture exe'
        with patch.object(pybuild,'compile_snapshot',side_effect=changed):
            with self.assertRaisesRegex(ValueError,'changed during'):
                self.build()
        self.assertFalse((self.project/'project.exe').exists())

    @unittest.skipUnless(os.name=='nt' and os.environ.get('COBBLE_TEST_PYTHON_EXE')=='1',
                         'requires Windows wheel provisioning in CI')
    def test_actual_python_exe_embeds_runtime_and_local_modules(self):
        import shutil
        shutil.copyfile(Path(pybuild.__file__).resolve().parents[1]/pybuild.LOCK,self.live/pybuild.LOCK)
        from desktop_app import DeepThorTDesktop
        from deepthort_local.conversation_workflow import ConversationStore
        from types import SimpleNamespace
        from queue import Queue
        con=ConversationStore(self.state/'conversation.sqlite3')
        brief='Turn this app into a Windows executable'
        ident=con.submit('owner-chat',str(self.project),'chat',brief,semantic_owner=True)
        request=con.get(ident)
        ui=SimpleNamespace(conversations=con,events=Queue(),_quitting=False,
                           _project_work_is_enabled=lambda:True,
                           inspection_exclusions=SimpleNamespace(paths=lambda _:set()))
        with patch('desktop_app.ROOT',self.live),patch('desktop_app.STATE',self.state):
            self.assertTrue(DeepThorTDesktop._route_windows_binary(ui,request,lambda:False))
        stage=ui.events.get_nowait()
        receipt=ui.events.get_nowait()
        self.assertEqual(stage[0],'conversation_stage')
        self.assertEqual(receipt[0],'conversation_reply')
        self.assertIn('It was not run.',receipt[2])
        launcher=self.project/'app.exe'
        self.assertTrue(launcher.is_file())
        self.entry.unlink()
        (self.project/'helpers.py').unlink()
        outside=self.project.parent
        executable=outside/launcher.name
        launcher.rename(executable)
        proc=subprocess.run([str(executable)],cwd=outside,check=True,capture_output=True,
                            text=True,timeout=35,env=dict(os.environ,PATH=os.environ['SystemRoot']+'\\System32'))
        self.assertEqual(proc.stdout.strip(),'cobble-python-smoke')
