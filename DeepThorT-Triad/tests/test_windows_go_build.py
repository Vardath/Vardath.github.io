import os
from pathlib import Path
from queue import Queue
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from deepthort_local import windows_build_router as router
from deepthort_local import windows_go_build as gobuild


class ExistingApplicationBuildTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base=Path(temp.name).resolve()
        self.live=self.base/'Cobble';self.live.mkdir()
        self.state=self.live/'state';self.state.mkdir()
        self.project=self.base/'my application';self.project.mkdir()
        (self.project/'go.mod').write_bytes(b'module example.invalid/cobblefixture\n\ngo 1.24.0\n')
        (self.project/'main.go').write_bytes(b'package main\nimport "fmt"\nfunc main() { fmt.Println(message()) }\n')
        (self.project/'message.go').write_bytes(b'package main\nfunc message() string { return "cobble-go-smoke" }\n')

    def test_semantic_compilation_selects_only_user_filenames(self):
        prompt='I need a file our tester can double-click, so please use main.go to produce my-tool.exe.'
        self.assertEqual(router.semantic_request(lambda _: '{"kind":"build","source":0,"output":0}',prompt,str(self.project)),
                         ('entry','main.go','my-tool.exe'))
        with self.assertRaises(ValueError):
            router.semantic_request(lambda _: '{"kind":"build","source":"other.go","output":0}',prompt,str(self.project))
        self.assertIsNone(router.semantic_request(lambda _: '{"kind":"chat","source":null,"output":null}',
                                                  'Can Go apps become an EXE?',str(self.project)))

    def test_local_go_files_are_packaged_without_switching_language(self):
        self.assertEqual(router.detect(str(self.project)),'main.go')
        dependencies=self.project/'vendor';dependencies.mkdir()
        (dependencies/'modules.txt').write_text('test',encoding='utf-8')
        (dependencies/'dep.go').write_text('package dep',encoding='utf-8')
        (self.project/'notes.txt').write_text('not a source file',encoding='utf-8')
        files=gobuild._snapshot(self.project,'main.go',(),lambda:False)
        self.assertEqual(set(files),{'go.mod','main.go','message.go','vendor/modules.txt','vendor/dep.go'})
        with patch.object(gobuild,'_compile',return_value=b'fixture EXE') as compile:
            out=router.build('auto',str(self.project),None,'new-name.exe',live=self.live,state=self.state,
                             exclude=(),cancelled=lambda:False)
        compile.assert_called_once()
        self.assertFalse(out['executed'])
        self.assertEqual(Path(out['output']).name,'new-name.exe')

    @unittest.skipIf(os.name=='nt','directory symlinks may need privileges; native checkout covers junctions')
    def test_resolves_directory_alias_but_never_project_compiler(self):
        fake=self.base/'go';(fake/'bin').mkdir(parents=True);(fake/'pkg'/'tool').mkdir(parents=True)
        real=fake/'bin'/'go.exe';real.touch()
        alias=self.base/'go-alias';alias.symlink_to(fake,target_is_directory=True)
        with patch.dict(os.environ,{'GOROOT':str(alias)}),patch.object(gobuild.shutil,'which',return_value=None):
            self.assertEqual(gobuild._go(self.project),real)
        local=self.project/'go';fake.rename(local)
        with patch.dict(os.environ,{'GOROOT':str(local)}),patch.object(gobuild.shutil,'which',return_value=None):
            with self.assertRaisesRegex(ValueError,'not found outside'):gobuild._go(self.project)

    @unittest.skipUnless(os.name=='nt' and os.environ.get('COBBLE_TEST_GO_EXE')=='1','requires Windows Go toolchain in CI')
    def test_actual_cobble_chat_builds_go_application_unchanged(self):
        from desktop_app import DeepThorTDesktop
        from deepthort_local.conversation_workflow import ConversationStore
        conversations=ConversationStore(self.state/'chat.sqlite3')
        brief='Our tester needs a file they can double-click; could you turn the current Go app into an executable?'
        ident=conversations.submit('owner-chat',str(self.project),'chat',brief,semantic_owner=True)
        ask=Mock(return_value='{"kind":"build","source":null,"output":null}')
        ui=SimpleNamespace(conversations=conversations,events=Queue(),_quitting=False,
                           planner_client=SimpleNamespace(chat_as=ask),
                           _project_work_is_enabled=lambda:True,inspection_exclusions=SimpleNamespace(paths=lambda _:set()))
        with patch('desktop_app.ROOT',self.live),patch('desktop_app.STATE',self.state):
            self.assertTrue(DeepThorTDesktop._route_windows_binary(ui,conversations.get(ident),lambda:False))
        ask.assert_called_once()
        self.assertEqual(ui.events.get_nowait()[0],'conversation_stage')
        self.assertIn('PE32+ x64 Go',ui.events.get_nowait()[2])
        result=self.project/'main.exe'
        moved=self.base/'external.exe';result.replace(moved)
        native=subprocess.run([str(moved)],check=True,capture_output=True,text=True,timeout=25)
        self.assertEqual(native.stdout.strip(),'cobble-go-smoke')
        self.assertIn('func main()', (self.project/'main.go').read_text('utf-8'))
