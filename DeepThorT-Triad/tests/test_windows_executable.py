import os
from pathlib import Path
import queue
import struct
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from deepthort_local import windows_executable as exe
from deepthort_local import github_self_workspace as checkout

PROGRAM=b'using System; static class Program { static void Main() { Console.WriteLine("cobble-exe-smoke"); } }'


class WindowsBuildTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(prefix='cobble build fixture ')
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name).resolve()
        self.live=self.base/'Cobble';self.live.mkdir()
        self.state=self.live/'state';self.state.mkdir()
        self.project=self.base/'CobbleUpgraded';self.project.mkdir()
        self.src=self.project/'main.cs';self.src.write_bytes(PROGRAM)

    def build(self,source='main.cs',output='main.exe',**options):
        return exe.build(self.project,source,output,live=self.live,state=self.state,**options)

    def checkout(self):
        rows={n:b'fixture\n' for n in exe.STARTUP}
        rows['desktop_app.py']=b'# fixture\n'
        for name,blob in rows.items():(self.live/name).write_bytes(blob)
        pins={n:{'size':len(raw),'git_sha':checkout.git_blob(raw)} for n,raw in rows.items()}
        with patch.object(checkout,'source_tree',return_value=('a'*40,'b'*40,pins)):
            return Path(checkout.prepare_direct(self.live,self.state,self.live,self.project,replace_existing=True)['workspace'])

    def test_natural_commands_use_only_local_exact_named_files(self):
        self.assertEqual(exe.request('Please compile src/main.cs into a Windows executable bin/my-app.exe.'),
                         ('src/main.cs','bin/my-app.exe'))
        self.assertEqual(exe.request('Build a Windows executable launcher for this Cobble'),(None,'Cobble.exe'))
        self.assertEqual(exe.request('compile main.cs'),('main.cs','main.exe'))
        for text in ('Do not compile main.cs','Explain how to compile main.cs','Compile main.cs and then launch it',
                     'Compile D:/here/main.cs','Build a launcher for something','Compile main.cs as x.exe & cmd.exe'):
            self.assertIsNone(exe.request(text),text)

    def test_refuses_occupied_protected_and_changed_sources(self):
        with patch.object(exe,'_compile',return_value=b'fixture binary') as compile:
            result=self.build()
            self.assertEqual((self.project/'main.exe').read_bytes(),b'fixture binary')
            self.assertFalse(result['executed'])
            compile.assert_called_once()
            with self.assertRaisesRegex(ValueError,'already exists'):self.build()
            with self.assertRaises(ValueError):self.build(output='../escape.exe')
            with self.assertRaises(ValueError):self.build(exclude={'main.cs'})
            with self.assertRaises(ValueError):
                exe.build(self.live,'main.cs','out.exe',live=self.live,state=self.state)
            compile.assert_called_once()
        def changed(raw,check):
            self.src.write_bytes(PROGRAM+b' ')
            return b'must not publish'
        with patch.object(exe,'_compile',side_effect=changed):
            with self.assertRaisesRegex(ValueError,'Source changed'):self.build(output='other.exe')
        self.assertFalse((self.project/'other.exe').exists())

    def test_pe_validation_rejects_text_dll_and_wrong_architecture(self):
        raw=bytearray(512)
        raw[:2]=b'MZ'
        struct.pack_into('<I',raw,60,64)
        raw[64:68]=b'PE\0\0'
        struct.pack_into('<HHIIIHH',raw,68,0x8664,1,0,0,0,240,2)
        struct.pack_into('<H',raw,88,0x20b)
        struct.pack_into('<II',raw,88+112+14*8,4096,72)
        self.assertTrue(exe._pe_x64(raw))
        struct.pack_into('<H',raw,86,0x2002)
        self.assertFalse(exe._pe_x64(raw))
        self.assertFalse(exe._pe_x64(PROGRAM))

    def test_launcher_uses_verified_exact_destination_and_preserves_live_install(self):
        target=self.checkout()
        self.assertEqual(exe.rebuild_project(self.live,self.state,self.project),target)
        with patch.object(exe,'_compile',return_value=b'compiled fixture') as compiler:
            result=exe.build(target,None,'Cobble.exe',live=self.live,state=self.state)
        self.assertEqual(compiler.call_args.args[0],exe.LAUNCHER_SOURCE)
        self.assertTrue(result['launcher'])
        self.assertEqual(target,self.project)
        self.assertEqual((self.project/'Cobble.exe').read_bytes(),b'compiled fixture')
        self.assertFalse(self.src.exists())
        self.assertFalse((self.live/'Cobble.exe').exists())
        self.assertEqual((self.live/'desktop_app.py').read_bytes(),b'# fixture\n')
        self.assertEqual(list(self.base.glob('.cobble-replace-*')),[])

    def test_composer_dispatches_compiler_without_asking_for_a_draft(self):
        from desktop_app import DeepThorTDesktop
        ui=SimpleNamespace(conversations=SimpleNamespace(semantic_owner=Mock(return_value=True)),
                           _project_work_is_enabled=Mock(return_value=True),_quitting=False,
                           inspection_exclusions=SimpleNamespace(paths=Mock(return_value=set())),
                           events=queue.Queue())
        req={'id':10,'mode':'chat','prompt':'Compile main.cs to my-app.exe','project':str(self.project)}
        with (patch('desktop_app.ROOT',self.live),patch('desktop_app.STATE',self.state),
              patch.object(exe,'_compile',return_value=b'fixture binary')):
            self.assertTrue(DeepThorTDesktop._route_windows_binary(ui,req,lambda:False))
        self.assertEqual(ui.events.get_nowait()[0],'conversation_stage')
        event=ui.events.get_nowait()
        self.assertEqual(event[:2],('conversation_reply',10))
        self.assertIn('my-app.exe',event[2])
        self.assertIn('It was not run.',event[2])

    @unittest.skipUnless(os.name=='nt','requires actual Windows compiler')
    def test_real_csharp_exe_compiles_and_runs_a_known_test_fixture(self):
        result=self.build()
        binary=Path(result['output'])
        self.assertTrue(exe._pe_x64(binary.read_bytes()))
        self.assertFalse(result['executed'])
        run=subprocess.run([str(binary)],check=True,capture_output=True,text=True,timeout=20)
        self.assertEqual(run.stdout.strip(),'cobble-exe-smoke')

    @unittest.skipUnless(os.name=='nt','requires actual Windows compiler')
    def test_real_cobble_launcher_invokes_only_the_adjacent_start_script(self):
        project=self.checkout()
        (project/'START COBBLE.cmd').write_bytes(b'@echo off\r\necho cobble-launch-fixture\r\nexit /b 7\r\n')
        result=exe.build(project,None,'Cobble.exe',live=self.live,state=self.state)
        run=subprocess.run([result['output']],capture_output=True,text=True,timeout=20,cwd=self.base)
        self.assertEqual(run.returncode,7,run.stderr)
        self.assertEqual(run.stdout.strip(),'cobble-launch-fixture')

    def test_installer_builds_only_registered_files_and_a_fresh_launcher(self):
        from deepthort_local import windows_installer as setup
        target=self.checkout()
        (target/'loose-secret.txt').write_text('must not package','utf-8')
        (target/'desktop_app.py').write_text('# modified workspace code','utf-8')
        self.assertTrue(setup.request('Build the Cobble installer'))
        self.assertFalse(setup.request('Explain how to build the Cobble installer'))
        def inspect(stage,cancelled):
            script=(stage/'setup.iss').read_text('utf-8-sig')
            self.assertNotIn('loose-secret',script)
            self.assertNotIn('[Run]',script)
            self.assertIn('PrivilegesRequired=lowest',script)
            self.assertIn('DestName: "Cobble.exe"',script)
            blobs=[f.read_bytes() for f in (stage/'payload').iterdir()]
            self.assertIn(b'# modified workspace code',blobs)
            self.assertIn(b'fresh exe fixture',blobs)
            return b'installer fixture'
        with (patch.object(exe,'_compile',return_value=b'fresh exe fixture'),
              patch.object(setup,'_iscc',return_value=Path('fake')),
              patch.object(setup,'_compile',side_effect=inspect)):
            out=setup.build(self.live,self.state,self.project)
        self.assertEqual((target/setup.OUTPUT).read_bytes(),b'installer fixture')
        self.assertFalse(out['installed'])
        self.assertFalse((self.live/setup.OUTPUT).exists())
        self.assertEqual(target,self.project)

    def test_fresh_portable_setup_embeds_exact_pinned_source_origin(self):
        import json,hashlib
        from deepthort_local import windows_installer as setup,desktop_runtime_payload
        target=self.checkout();meta=checkout.lookup(self.live,self.state,target)
        def runtime(archive,out):
            out.mkdir();(out/'python.exe').write_bytes(b'owned portable runtime fixture')
            return {'fixture':True}
        def inspect(stage,cancelled,**kw):
            script=(stage/'setup.iss').read_text('utf-8-sig')
            self.assertIn('DestName: "'+checkout.SOURCE_ORIGIN+'"',script)
            blobs=[f.read_bytes() for f in sorted((stage/'payload').iterdir())]
            raw=blobs[-1]
            body=json.loads(raw)
            self.assertEqual(body['source_commit'],meta['commit'])
            self.assertEqual(body['source_tree'],meta['tree'])
            self.assertEqual(body['files'],meta['files'])
            self.assertTrue(body['exact_public_source'])
            self.marker_sha=hashlib.sha256(raw).hexdigest()
            return b'installer fixture'
        with (patch.object(exe,'_compile',return_value=b'fresh exe fixture'),
              patch.object(setup,'_iscc',return_value=Path('fake')),
              patch.object(setup,'_compile',side_effect=inspect),
              patch.object(desktop_runtime_payload,'stage_desktop_runtime',side_effect=runtime)):
            out=setup.build(self.live,self.state,self.project,desktop_runtime='owned runtime fixture')
        self.assertEqual(out['source_origin_sha256'],self.marker_sha)
        self.assertFalse((target/checkout.SOURCE_ORIGIN).exists())

    def test_untrusted_setup_directives_cannot_come_from_payload_paths(self):
        from deepthort_local import windows_installer as setup
        for path in ('x/{app}/y.py','../outside.py','x/a; setup.py','x/ab%cd.txt'):
            with self.assertRaises(ValueError):setup._script([path])

    @unittest.skipUnless(os.name=='nt' and os.getenv('COBBLE_TEST_INSTALLER')=='1',
                         'requires provisioned Inno Setup in an isolated Windows test runner')
    def test_real_setup_executable_installs_and_uninstalls_fixture(self):
        from deepthort_local import windows_installer as setup
        target=self.checkout()
        (target/'START COBBLE.cmd').write_bytes(b'@echo off\r\necho cobble-package-fixture\r\n')
        result=setup.build(self.live,self.state,self.project)
        self.assertFalse(result['installed'])
        installed=self.base/'install fixture'
        subprocess.run([result['output'],'/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART',
                        '/NOICONS','/DIR='+str(installed)],check=True,timeout=60)
        try:
            self.assertEqual((installed/'START COBBLE.cmd').read_bytes(),(target/'START COBBLE.cmd').read_bytes())
            self.assertTrue(exe._pe_x64((installed/'Cobble.exe').read_bytes()))
            run=subprocess.run([str(installed/'Cobble.exe')],check=True,capture_output=True,text=True,timeout=20)
            self.assertEqual(run.stdout.strip(),'cobble-package-fixture')
        finally:
            subprocess.run([str(installed/'unins000.exe'),'/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART'],
                           check=True,timeout=40)
        self.assertFalse((installed/'Cobble.exe').exists())
