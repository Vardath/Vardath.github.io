"""Production role attention no longer creates recursive synthetic core rounds."""
import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from deepthort_local.janus_engine import JanusStore
from deepthort_local.job_queue import JobStore
from deepthort_local.watchdog import SentinelStore
from deepthort_local.janus_counsel import LocalCounsel
from janus_worker import JanusWorker

class DirectRoleTests(unittest.TestCase):
    def test_observation_and_outbox_do_not_enter_retired_recursive_functions(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);jobs=JobStore(root/'jobs.sqlite3');j=JanusStore(root/'janus.sqlite3')
            s=SentinelStore(root/'sentinel.sqlite3')
            job=jobs.submit('workspace','owned','build','Build synthetic asset')
            j.recommend(evidence_key='real-advice',problem='Observed verification gap',proposal='Check exact source',origin='local_model')
            s.recommend('independent','Observed verification gap','Check independent evidence','local_model')
            with patch('deepthort_local.janus_cognition.process_society',side_effect=AssertionError('Retired recursive readout used')),patch('deepthort_local.core_deliberation.step',side_effect=AssertionError('Retired core model invoked')):
                a=j.tick(jobs.path);b=s.reflect(observation={'worker_state':'running','counts':{},'warning':'gap'},focus='verify',decision='review',goal='Existing',alternatives=['Inspect'])
            for row in (a,b):
                self.assertEqual(row['schema'],'cobble-direct-role-observation-v1')
                self.assertFalse(row['recursive_deliberation'])
                self.assertFalse(row['execution_authority'])
                self.assertEqual(row['model_calls'],0)
                self.assertNotIn('cores',row)
            self.assertEqual(j.interface_unread(),1)
            self.assertEqual(s.interface_unread(),1)
            self.assertIn('advisory',j.interface_messages()[0]['body'])
            self.assertEqual(jobs.get(job)['state'],'queued')
            self.assertEqual(j.actions(),[])
            reopen=JanusStore(j.path);reopen.tick(jobs.path)
            self.assertEqual(reopen.interface_unread(),1)
    def test_worker_uses_only_direct_attention_and_legacy_core_request_is_blocked(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);jobs=JobStore(root/'jobs.sqlite3');j=JanusStore(root/'janus.sqlite3')
            worker=JanusWorker(j.path,jobs.path,root/'games.txt',game_probe=lambda:False)
            job=jobs.submit('workspace','test','build','Synthetic approved scope')
            row={'key':'owned','identity':{'scope':{'job_id':job}},
                 'result':{'kind':'advice','finding':'Observed next step','guidance':'Check source'}}
            with patch('deepthort_local.workflow_attention.choose',return_value={'job':job}),patch('deepthort_local.workflow_attention.run_once',return_value=row) as direct,patch('deepthort_local.core_deliberation.choose',side_effect=AssertionError('Retired core scheduling')),patch('deepthort_local.core_deliberation.step',side_effect=AssertionError('Retired core call')):
                self.assertTrue(worker._consider_live_work())
                worker._counsel_thread.join(timeout=3)
                self.assertFalse(worker._counsel_thread.is_alive())
                direct.assert_called_once()
            self.assertEqual(j.recommendations()[0]['proposal'],'Check source')
            self.assertEqual(j.actions(),[])
            counsel=LocalCounsel(root/'counsel.sqlite3')
            with self.assertRaisesRegex(ValueError,'retired'):
                counsel.request(society='janus',goal='goal',problem='problem',evidence='evidence',core_phase='initial',core_name='Evidence')

    def test_direct_attention_is_typed_and_has_no_recursive_fields(self):
        from deepthort_local.workflow_attention import ATTENTION_PREFIX,parse
        from deepthort_local.chat_action_router import typed_generation_schema
        schema=json.loads(typed_generation_schema([{'role':'user','content':ATTENTION_PREFIX+'ROLE: Planner\nOBSERVED PROBLEM: missing test'}]))
        self.assertEqual(schema['required'],['kind','finding','guidance'])
        self.assertFalse(schema['additionalProperties'])
        self.assertEqual(parse('{"kind":"none","finding":"","guidance":""}')['kind'],'none')
        with self.assertRaises(ValueError):parse('{"kind":"advice","finding":"generic","guidance":""}')
