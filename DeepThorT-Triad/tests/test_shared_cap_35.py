"""Medium/High hard cap, conservative admission and automatic transitions."""
import unittest
from deepthort_local.win_cpu_cap import calculate_ram_limit

class SharedCap50Tests(unittest.TestCase):
    def test_default_65_percent(self):
        total=40*1024**3
        self.assertEqual(calculate_ram_limit(total,total),total*65//100)
    def test_reserve_under_pressure(self):
        total=40*1024**3
        self.assertEqual(calculate_ram_limit(total,12*1024**3),8*1024**3)
    def test_fixed_desktop_ceiling_does_not_freeze_startup_headroom(self):
        total=40*1024**3
        self.assertEqual(calculate_ram_limit(total,25*1024**3,90,fixed_ceiling=True),36*1024**3)
        self.assertEqual(calculate_ram_limit(total,25*1024**3,90),21*1024**3)
        self.assertEqual(calculate_ram_limit(total,25*1024**3,30,fixed_ceiling=True),12*1024**3)
        with self.assertRaises(RuntimeError):
            calculate_ram_limit(total,5*1024**3,90,fixed_ceiling=True)
        with self.assertRaises(ValueError):
            calculate_ram_limit(total,total,91,fixed_ceiling=True)
    def test_no_raise_above_ceiling(self):
        with self.assertRaises(ValueError):
            calculate_ram_limit(40*1024**3,40*1024**3,91)
    def test_lower_explicit_limit_still_allowed(self):
        total=40*1024**3
        self.assertEqual(calculate_ram_limit(total,total,30),total*30//100)

    def test_previous_explicit_cap_and_cpu_ceiling(self):
        from deepthort_local.win_cpu_cap import MAX_CPU_PERCENT,MAX_RAM_PERCENT
        total=40*1024**3
        self.assertEqual(MAX_CPU_PERCENT,85)
        self.assertEqual(MAX_RAM_PERCENT,90)
        self.assertEqual(calculate_ram_limit(total,total,90),total*90//100)
        self.assertEqual(calculate_ram_limit(total,total,40),total*40//100)
        self.assertEqual(calculate_ram_limit(total,25*1024**3),21*1024**3)
        self.assertEqual(calculate_ram_limit(total,18*1024**3),14*1024**3)

class AutomaticResourceTests(unittest.TestCase):
    def test_protection_immediate_and_recovery_hysteresis(self):
        from deepthort_local.resource_policy import AutomaticResources,GIB
        p=AutomaticResources();total=40*GIB
        self.assertEqual(p.choose(False,20*GIB,total),85)
        self.assertEqual(p.choose(True,20*GIB,total),50)
        self.assertEqual(p.choose(False,20*GIB,total),50)
        self.assertEqual(p.choose(False,20*GIB,total),85)
        self.assertEqual(p.choose(False,5*GIB,total),50)
        self.assertEqual(p.choose(False,7*GIB,total),50)
        self.assertEqual(p.choose(False,9*GIB,total),50)
        self.assertEqual(p.choose(False,9*GIB,total),85)
        self.assertEqual(p.choose(None,9*GIB,total),50)

    def test_medium_budget_is_cooperative_and_slots_are_bounded(self):
        from deepthort_local.resource_policy import admission_budget,managed_slots,GIB
        total=40*GIB;cap=32*GIB
        self.assertEqual(admission_budget(cap,20*GIB,total,5000),(32*GIB,18*GIB,total))
        self.assertEqual(admission_budget(16*GIB,20*GIB,total,8500),(16*GIB,20*GIB,total))
        self.assertEqual(managed_slots((cap,20*GIB,total,5000)),1)
        self.assertEqual(managed_slots((cap,5*GIB,total,5000)),1)
        self.assertEqual(managed_slots((cap,0,total,5000)),0)
        self.assertEqual(managed_slots((cap,20*GIB,total,8500)),4)

    def test_desktop_launcher_stays_high_without_cpu_policy(self):
        import ast
        from pathlib import Path
        source=ast.parse((Path(__file__).resolve().parents[1]/'desktop_launcher.py').read_text(encoding='utf-8'))
        launch=[node for node in ast.walk(source) if isinstance(node,ast.Call)
            and isinstance(node.func,ast.Name) and node.func.id=='run_capped']
        self.assertEqual(len(launch),1)
        args={item.arg:ast.unparse(item.value) for item in launch[0].keywords}
        self.assertEqual(args['percent'],'DESKTOP_CPU_PERCENT')
        from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,admission_budget,managed_slots,GIB
        self.assertEqual(DESKTOP_CPU_PERCENT,40)
        self.assertEqual(admission_budget(32*GIB,20*GIB,40*GIB,4000),(32*GIB,20*GIB,40*GIB))
        self.assertEqual(managed_slots((32*GIB,20*GIB,40*GIB,4000)),4)
        self.assertEqual(args['ram_percent'],'MAX_RAM_PERCENT')
        self.assertEqual(args['fixed_ram_ceiling'],'True')
        self.assertNotIn('cpu_policy',args)
    def test_game_library_hints(self):
        from deepthort_local.resource_policy import game_library_path
        self.assertTrue(game_library_path(r'D:\SteamLibrary\steamapps\common\X4 Foundations\X4.exe'))
        self.assertTrue(game_library_path(r'C:\Epic Games\Game\Game.exe'))
        self.assertFalse(game_library_path(r'C:\Epic Games\EpicGamesLauncher.exe'))
        self.assertFalse(game_library_path(r'C:\Windows\notepad.exe'))

    def test_receptionist_passes_only_the_fixed_specialist_launch_contract(self):
        import sys
        from types import ModuleType
        from unittest.mock import patch
        from deepthort_local.triad_job import child_server
        from triad_server import command
        valid=command('receptionist',12345,'a'*64,4096)
        class ReachedWindows(Exception):pass
        with patch('deepthort_local.triad_job.verify_root_cap'), \
             patch.dict(sys.modules,{'msvcrt':ModuleType('msvcrt')}), \
             patch('pathlib.Path.mkdir'), \
             patch('pathlib.Path.is_file',return_value=False), \
             patch('deepthort_local.triad_job.kernel',side_effect=ReachedWindows):
            for permitted in (valid,command('memory',12345,'a'*64,4096)):
                with self.assertRaises(ReachedWindows),child_server(
                        permitted,'.','worker-fixture.log',group=object(),memory_specialist=True):
                    self.fail('Expected the real Windows API boundary')
            invalid=[valid[:3]+['implementation']+valid[4:],
                     valid[:2]+['unrelated_worker.py']+valid[3:],
                     ['unrelated-python']+valid[1:],
                     valid[:6]+['8192']]
            for denied in invalid:
                with self.assertRaises(ValueError),child_server(
                        denied,'.','worker-fixture.log',group=object(),memory_specialist=True):
                    self.fail('Unexpected launch authority')
            for overrides in ({'group':None},{'group':object(),'memory_limit':4096}):
                with self.assertRaises(ValueError),child_server(
                        valid,'.','worker-fixture.log',memory_specialist=True,**overrides):
                    self.fail('Unexpected launch authority')

    @unittest.skipUnless(__import__('os').name=='nt','Native Windows Job Object')
    def test_receptionist_command_launches_inside_real_protected_jobs(self):
        import sys,tempfile
        from pathlib import Path
        from deepthort_local.win_cpu_cap import run_capped
        root=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            stage=Path(tmp)
            worker=stage/'triad_openvino_worker.py'
            worker.write_text(
                "import sys,time\n"
                "assert sys.argv[1]=='receptionist' and sys.argv[4]=='4096'\n"
                "print('receptionist-worker-started',flush=True)\n"
                "time.sleep(30)\n",encoding='utf-8')
            fixture=stage/'verify_launch.py'
            fixture.write_text(
                "import sys,time\n"
                "from pathlib import Path\n"
                "from unittest.mock import patch\n"
                "sys.path.insert(0,"+repr(str(root))+")\n"
                "from deepthort_local.triad_job import child_server,model_group\n"
                "stage=Path(__file__).resolve().parent\n"
                "log=stage/'worker.log'\n"
                "argv=[sys.executable,'-I',str(stage/'triad_openvino_worker.py'),'receptionist','12345','a'*64,'4096']\n"
                "with patch('deepthort_local.triad_profiles.ROOT',stage), patch('deepthort_local.triad_profiles.runtime_path',return_value=Path(sys.executable)):\n"
                "    with model_group() as (group,limit):\n"
                "        with child_server(argv,stage,log,group=group,memory_specialist=True) as (pid,alive):\n"
                "            assert alive.member(pid)\n"
                "            end=time.monotonic()+15\n"
                "            while time.monotonic()<end and alive():\n"
                "                if 'receptionist-worker-started' in log.read_text(encoding='utf-8',errors='replace'):break\n"
                "                time.sleep(0.05)\n"
                "            else:raise RuntimeError('Receptionist launch fixture did not start')\n"
                "(stage/'verified').write_text('passed')\n",encoding='utf-8')
            self.assertEqual(run_capped([sys.executable,str(fixture)],cwd=str(root)),0)
            self.assertEqual((stage/'verified').read_text(),'passed')

    @unittest.skipUnless(__import__('os').name=='nt','Native Windows Job Object')
    def test_desktop_root_memory_cap_read_back_at_90_percent(self):
        import ctypes,sys
        from ctypes import wintypes
        from deepthort_local.win_cpu_cap import (run_capped,CpuRate,ExtendedLimitInfo,MemoryStatus,
            JobObjectCpuRateControlInformation,JobObjectExtendedLimitInformation,JOB_OBJECT_LIMIT_JOB_MEMORY)
        kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        sample=MemoryStatus();sample.dwLength=ctypes.sizeof(sample)
        memory=kernel.GlobalMemoryStatusEx
        memory.argtypes=(ctypes.POINTER(MemoryStatus),);memory.restype=wintypes.BOOL
        self.assertTrue(memory(ctypes.byref(sample)))
        query=kernel.QueryInformationJobObject
        query.argtypes=(wintypes.HANDLE,ctypes.c_int,ctypes.c_void_p,wintypes.DWORD,ctypes.c_void_p)
        query.restype=wintypes.BOOL
        expected=sample.ullTotalPhys*90//100
        seen=[]
        def observe(job,cap,finished):
            limits=ExtendedLimitInfo();rate=CpuRate()
            self.assertTrue(query(job,JobObjectExtendedLimitInformation,ctypes.byref(limits),ctypes.sizeof(limits),None))
            self.assertTrue(query(job,JobObjectCpuRateControlInformation,ctypes.byref(rate),ctypes.sizeof(rate),None))
            seen.append((cap,limits.JobMemoryLimit,rate.CpuRate,bool(limits.BasicLimitInformation.LimitFlags&JOB_OBJECT_LIMIT_JOB_MEMORY)))
        self.assertEqual(run_capped([sys.executable,'-c','import time;time.sleep(0.5)'],
            percent=40,ram_percent=90,fixed_ram_ceiling=True,observe=observe),0)
        self.assertTrue(seen)
        for item in seen:
            # Windows may round the JobMemoryLimit up to the nearest page.
            cap,readback,cpu,hard_cap=item
            self.assertEqual(cap,expected)
            self.assertLess(abs(readback-expected),1<<16)
            self.assertEqual(cpu,4000)
            self.assertTrue(hard_cap)

    @unittest.skipUnless(__import__('os').name=='nt','Native Windows Job Object')
    def test_live_cpu_transition_readback(self):
        import ctypes,sys
        from ctypes import wintypes
        from deepthort_local.win_cpu_cap import run_capped,CpuRate,JobObjectCpuRateControlInformation
        seen=[];calls=[]
        query=ctypes.WinDLL('kernel32',use_last_error=True).QueryInformationJobObject
        query.argtypes=(wintypes.HANDLE,ctypes.c_int,ctypes.c_void_p,wintypes.DWORD,ctypes.c_void_p)
        query.restype=wintypes.BOOL
        def policy(available,total):
            calls.append(1)
            return 85 if len(calls)==1 else 50
        def observe(job,cap,finished):
            value=CpuRate()
            self.assertTrue(query(job,JobObjectCpuRateControlInformation,ctypes.byref(value),ctypes.sizeof(value),None))
            seen.append(value.CpuRate)
        self.assertEqual(run_capped([sys.executable,'-c','import time;time.sleep(6)'],
            percent=85,ram_percent=65,observe=observe,cpu_policy=policy),0)
        self.assertEqual(seen[0],8500)
        self.assertIn(5000,seen)


    @unittest.skipUnless(__import__('os').name=='nt','Native Windows Job Object')
    def test_nested_cleanup_terminates_grandchild_before_return(self):
        import tempfile,sys
        from pathlib import Path
        from deepthort_local.win_cpu_cap import run_capped
        root=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            stage=Path(tmp)
            # Real child and descendant; no model weights or remote access.
            script=stage/'verify_cleanup.py'
            script.write_text(
                "import sys, time, ctypes, subprocess\n"
                "from pathlib import Path\n"
                "from ctypes import wintypes\n"
                "sys.path.insert(0,"+repr(str(root))+")\n"
                "from deepthort_local.triad_job import child_server, kernel, fn\n"
                "stage=Path(__file__).parent\n"
                "launch='import subprocess,sys,time; p=subprocess.Popen([sys.executable,\\\"-c\\\",\\\"import time;time.sleep(120)\\\"]); print(p.pid,flush=True); time.sleep(120)'\n"
                "log=stage/'nested.log'\n"
                "k=kernel(); H=wintypes.HANDLE; D=wintypes.DWORD\n"
                "op=fn(k,'OpenProcess',[D,wintypes.BOOL,D],H)\n"
                "wait=fn(k,'WaitForSingleObject',[H,D],D)\n"
                "close=fn(k,'CloseHandle',[H],wintypes.BOOL)\n"
                "handle=None\n"
                "try:\n"
                "    with child_server([sys.executable,'-c',launch],stage,log) as (pid,alive):\n"
                "        deadline=time.monotonic()+20\n"
                "        while time.monotonic()<deadline:\n"
                "            content=log.read_text('utf-8',errors='replace')\n"
                "            rows=content.splitlines()\n"
                "            if '\\n' in content and rows and rows[0].isdigit():break\n"
                "            if not alive():raise RuntimeError('Child exited before descendant launch')\n"
                "            time.sleep(.05)\n"
                "        else:raise RuntimeError('Missing descendant PID')\n"
                "        grandchild=int(rows[0])\n"
                "        assert alive.member(grandchild)\n"
                "        handle=op(0x00100000,False,grandchild)\n"
                "        assert handle and wait(handle,0)==258\n"
                "        alive.abort()\n"
                "        assert wait(handle,0)==0, 'Descendant remained active after supervised abort'\n"
                "        assert not alive()\n"
                "        alive.abort()\n"
                "    assert wait(handle,0)==0, 'Descendant remained active after context exit'\n"
                "finally:\n"
                "    if handle:close(handle)\n"
                "(stage/'verified').write_text('passed')\n",encoding='utf-8')
            self.assertEqual(run_capped([sys.executable,str(script)],cwd=str(root)),0)
            self.assertEqual((stage/'verified').read_text(),'passed')


    @unittest.skipUnless(__import__('os').name=='nt','Native Windows Job Object')
    def test_creation_time_job_membership_survives_launcher_death(self):
        import tempfile,sys
        from pathlib import Path
        from deepthort_local.win_cpu_cap import run_capped
        root=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            stage=Path(tmp)
            script=stage/'verify_creation.py'
            script.write_text(
                "import sys, time, os, ctypes, subprocess\n"
                "from pathlib import Path\n"
                "from ctypes import wintypes\n"
                "sys.path.insert(0,"+repr(str(root))+")\n"
                "from deepthort_local import triad_job as tj\n"
                "stage=Path(__file__).parent\n"
                "if sys.argv[1:]==['launcher']:\n"
                "    original=tj.fn\n"
                "    def hooked(k,name,args,result):\n"
                "        native=original(k,name,args,result)\n"
                "        if name!='CreateProcessW':return native\n"
                "        def create(*a):\n"
                "            ok=native(*a)\n"
                "            if ok:\n"
                "                proc=ctypes.cast(a[-1],ctypes.POINTER(tj.ProcessInfo)).contents\n"
                "                (stage/'child-pid').write_text(str(proc.dwProcessId))\n"
                "                deadline=time.monotonic()+15\n"
                "                while not (stage/'ack').exists():\n"
                "                    if time.monotonic()>=deadline:os._exit(74)\n"
                "                    time.sleep(.05)\n"
                "                os._exit(73)\n"
                "            return ok\n"
                "        return create\n"
                "    tj.fn=hooked\n"
                "    with tj.child_server([sys.executable,'-c','import time;time.sleep(120)'],stage,stage/'child.log'):\n"
                "        raise RuntimeError('Unexpected resume')\n"
                "    raise RuntimeError('Unexpected return')\n"
                "k=tj.kernel(); H=wintypes.HANDLE; D=wintypes.DWORD\n"
                "op=tj.fn(k,'OpenProcess',[D,wintypes.BOOL,D],H)\n"
                "wait=tj.fn(k,'WaitForSingleObject',[H,D],D)\n"
                "close=tj.fn(k,'CloseHandle',[H],wintypes.BOOL)\n"
                "p=subprocess.Popen([sys.executable,__file__,'launcher'])\n"
                "handle=None\n"
                "try:\n"
                "    deadline=time.monotonic()+15\n"
                "    while time.monotonic()<deadline:\n"
                "        if (stage/'child-pid').is_file():\n"
                "            value=(stage/'child-pid').read_text()\n"
                "            if value.isdigit():\n"
                "                handle=op(0x00100000,False,int(value))\n"
                "                if handle:break\n"
                "        if p.poll() is not None:raise RuntimeError('Launcher exited before handshake')\n"
                "        time.sleep(.05)\n"
                "    else:raise RuntimeError('No suspended child handle')\n"
                "    assert wait(handle,0)==258\n"
                "    (stage/'ack').touch()\n"
                "    assert p.wait(timeout=15)==73\n"
                "    assert wait(handle,15000)==0, 'Suspended child survived abrupt launcher death'\n"
                "finally:\n"
                "    if p.poll() is None:p.kill();p.wait(timeout=15)\n"
                "    if handle:close(handle)\n"
                "(stage/'verified-creation').write_text('passed')\n",encoding='utf-8')
            self.assertEqual(run_capped([sys.executable,str(script)],cwd=str(root)),0)
            self.assertEqual((stage/'verified-creation').read_text(),'passed')
