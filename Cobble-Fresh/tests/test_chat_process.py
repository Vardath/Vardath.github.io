from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest

from cobble.chat_process import ChatProcess
from cobble.reception import Reception
from cobble.state import State


class IsolatedChat(unittest.TestCase):
    def test_actual_process_death_does_not_close_chat_or_fake_an_answer(self):
        child = """
import json, os, sys
for line in sys.stdin:
    q=json.loads(line)
    if q['question']=='Trigger the fixture exit':
        os._exit(57)
    print(json.dumps({'answer':str(os.getpid())+': '+q['question']}),flush=True)
"""
        with TemporaryDirectory() as raw:
            state=State(Path(raw)/'state.sqlite')
            process=ChatProcess(None,command=[sys.executable,'-I','-c',child])
            chat=Reception(state,'project','chat',process)
            try:
                first=chat.submit('Hello one').result(10)
                second=chat.submit('Hello two').result(10)
                self.assertTrue(first.endswith(': Hello one') and second.endswith(': Hello two'))
                self.assertEqual(first.split(':')[0],second.split(':')[0])
                error=chat.submit('Trigger the fixture exit').result(10)
                self.assertIn('stopped before answering',error)
                self.assertIn('No work was queued',error)
                self.assertEqual(state.history('project','chat')[-1]['state'],'model_error')
                self.assertIsNone(process._child)
                recovered=chat.submit('Hello again').result(10)
                self.assertTrue(recovered.endswith(': Hello again'))
                self.assertNotEqual(recovered.split(':')[0],first.split(':')[0])
                self.assertFalse(state.list_work('project','chat'))
            finally:
                chat.close()
                process.close()

    @unittest.skipUnless(sys.platform=='win32','requires real Windows process job objects')
    def test_child_inherits_the_same_aggregate_cpu_and_memory_job(self):
        import ctypes
        from cobble.windows_resources import BOOL, DWORD, HANDLE, bind, cap_current_windows_process

        job=cap_current_windows_process()
        process=ChatProcess(None,command=[sys.executable,'-I','-c','import sys; sys.stdin.read()'])
        try:
            child=process._start()
            kernel=job._kernel
            open_process=bind(kernel,'OpenProcess',[DWORD,BOOL,DWORD],HANDLE)
            check=bind(kernel,'IsProcessInJob',[HANDLE,HANDLE,ctypes.POINTER(BOOL)],BOOL)
            close=bind(kernel,'CloseHandle',[HANDLE],BOOL)
            handle=open_process(0x1000,False,child.pid)
            self.assertTrue(handle)
            try:
                member=BOOL()
                self.assertTrue(check(handle,job._handle,ctypes.byref(member)))
                self.assertTrue(member.value)
                caps=job.snapshot()
                self.assertEqual(caps['cpu_percent'],40)
                self.assertTrue(caps['job_commit_cap'])
            finally:
                close(handle)
        finally:
            process.close()
            job.close()
