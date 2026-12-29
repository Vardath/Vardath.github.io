import io
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

import intelligence_resident_worker as worker
from deepthort_local.intelligence_resident import (
    LIVE_MODES, MAX_FRAME, WARM_MODES, Resident, decode, encode)
from deepthort_local import intelligence_runtime

ROOT=Path(__file__).resolve().parents[1]


class ResidentIntelligenceTests(unittest.TestCase):
    def test_worker_scope_and_startup_warmth(self):
        incoming=b''.join(encode(x) for x in (
            {'mode':WARM_MODES[0],'kind':'warm','data':None},
            {'mode':'--mathematical','kind':'invoke','data':{'a':2}},
            {'mode':'--evaluate','kind':'invoke','data':{}},
            {'mode':'--mathematical','kind':'invoke','data':{'a':4}},
        ))
        sink=io.BytesIO()
        operation=Mock(return_value={'verified':True})
        worker.serve(io.BytesIO(incoming),sink,operate=operation)
        self.assertEqual(operation.call_args_list[0].args,(WARM_MODES[0],None,True))
        self.assertEqual(operation.call_args_list[1].args,('--mathematical',{'a':2},False))
        self.assertEqual(operation.call_count,2)
        self.assertEqual([decode(line+b'\n')['mode'] for line in sink.getvalue().splitlines()],
                         [WARM_MODES[0],'--mathematical'])
        self.assertLessEqual(LIVE_MODES,intelligence_runtime.MODES)
        for forbidden in ('--evaluate','--smoke','--browser-form-replay','--google-drive-list-plan'):
            self.assertNotIn(forbidden,LIVE_MODES)

    def test_protocol_rejects_oversize_and_ambiguous_data(self):
        for raw in (b'{}',b'{"mode":1,"mode":2}\n',b'x'*(MAX_FRAME+1)+b'\n'):
            with self.subTest(length=len(raw)):
                with self.assertRaises(ValueError):decode(raw)
        with self.assertRaises(ValueError):encode({'text':'x'*(MAX_FRAME+1)})

    def fixture_child(self,root,program):
        return subprocess.Popen([sys.executable,'-u','-c',program],cwd=root,
                                stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL)

    def test_real_stdio_reuses_one_process_and_evicts_under_pressure(self):
        program = """
import sys
import intelligence_resident_worker as child
state=[]
def operate(mode,data,warm):
    state.append(mode)
    return {'requests':len(state)}
child.serve(sys.stdin.buffer,sys.stdout.buffer,operate=operate)
"""
        launch=Mock(side_effect=lambda root:self.fixture_child(root,program))
        headroom=Mock()
        report=Mock()
        resident=Resident(ROOT,launch=launch,headroom=headroom,report=report)
        self.addCleanup(resident.close)
        self.assertEqual(resident.exchange('--rank-recall',None,timeout=10,warm=True),{'requests':1})
        process=resident.process
        self.assertEqual(resident.exchange('--mathematical',{},timeout=10),{'requests':2})
        self.assertIs(resident.process,process)
        launch.assert_called_once()
        self.assertTrue(report.call_args.kwargs['reused'])
        headroom.side_effect=RuntimeError('memory pressure')
        self.assertIsNone(resident.exchange('--rank-recall',{},timeout=1))
        self.assertIsNone(resident.process)
        self.assertIsNotNone(process.poll())
        self.assertEqual(report.call_args.kwargs['outcome'],'memory_headroom_deferred')

    def test_retains_result_but_evicts_worker_over_idle_commit_budget(self):
        program = """
import sys
import intelligence_resident_worker as child
child.serve(sys.stdin.buffer,sys.stdout.buffer,operate=lambda *args: {'exact':True})
"""
        resident=Resident(ROOT,launch=lambda root:self.fixture_child(root,program),
                          headroom=lambda:None,observe=lambda pid:2*1024**3)
        self.addCleanup(resident.close)
        self.assertEqual(resident.exchange('--rank-recall',{},timeout=10),{'exact':True})
        self.assertIsNone(resident.process)

    def test_resident_timeout_releases_process_for_fallback(self):
        launch=Mock(side_effect=lambda root:self.fixture_child(root,'import time; time.sleep(30)'))
        resident=Resident(ROOT,launch=launch,headroom=lambda:None)
        self.addCleanup(resident.close)
        self.assertIsNone(resident.exchange('--mathematical',{},timeout=.1))
        self.assertIsNone(resident.process)
        self.assertIsNone(resident.exchange('--evaluate',{},timeout=.1))
        launch.assert_called_once()

    def test_installed_consumer_retains_existing_one_shot_fallback(self):
        with patch('deepthort_local.triad_job.verify_root_cap'), \
             patch('deepthort_local.intelligence_resident.invoke',return_value={'value':3}) as resident, \
             patch('deepthort_local.intelligence_runtime.subprocess.run') as one_shot:
            self.assertEqual(intelligence_runtime.invoke('--mathematical',{'work':'fixture'},root=ROOT),{'value':3})
            resident.assert_called_once_with('--mathematical',{'work':'fixture'},ROOT,21.0)
            one_shot.assert_not_called()

        from contextlib import nullcontext
        result=Mock(stdout='{"value":4}')
        with patch('deepthort_local.triad_job.verify_root_cap'), \
             patch('deepthort_local.intelligence_resident.invoke',return_value=None), \
             patch('deepthort_local.intelligence_plugins.installed',return_value=True), \
             patch('deepthort_local.intelligence_mode_readiness.runtime_read_guard',return_value=nullcontext()), \
             patch('deepthort_local.intelligence_runtime.subprocess.run',return_value=result) as one_shot:
            self.assertEqual(intelligence_runtime.invoke('--mathematical',{},root=ROOT),{'value':4})
            self.assertIn('--aggregate-mode',one_shot.call_args.args[0])
            self.assertLessEqual(one_shot.call_args.kwargs['timeout'],30)


if __name__=='__main__':
    unittest.main()
