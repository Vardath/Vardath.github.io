"""Observe actual native-broker admission and worker request timing via HTTP."""
import json
import threading
import time
import unittest
from urllib.error import HTTPError
from unittest.mock import patch
from tests.test_loader_status import owned_server,call,body,children
import triad_server as broker
from deepthort_local.role_observation import inference_activity_text

class InferenceHealthTests(unittest.TestCase):
    def test_busy_and_elapsed_time_are_real_request_metadata(self):
        pool=broker.Pool();pool.children=children();pool.ready=True
        entered=threading.Event();release=threading.Event();result=[]
        def local_worker(port,path,key,packet,timeout):
            self.assertEqual(packet['model'],'implementation')
            self.assertEqual(packet['max_tokens'],32)
            entered.set()
            if not release.wait(6):raise TimeoutError('Owned test fixture')
            return {'model':'implementation','choices':[{'message':{'content':'Local fixture reply'}}]}
        with owned_server(pool) as server,patch.object(broker,'request',side_effect=local_worker):
            before=call(server,'/health')
            self.assertFalse(before['inference_busy'])
            self.assertEqual(before['inference_elapsed_seconds'],0)
            self.assertEqual(before['active_generations'],[])
            def send():
                try:result.append(call(server,'/v1/chat/completions',body(tokens=32)))
                except Exception as e:result.append(e)
            thread=threading.Thread(target=send);thread.start()
            try:
                self.assertTrue(entered.wait(3))
                health=call(server,'/health')
                self.assertTrue(health['inference_busy'])
                self.assertEqual(health['inference_max_tokens'],32)
                ident=health['inference_request_id']
                self.assertIsInstance(ident,int);self.assertGreater(ident,0)
                time.sleep(1.05)
                later=call(server,'/health')
                self.assertEqual(later['inference_request_id'],ident)
                self.assertGreaterEqual(later['inference_elapsed_seconds'],1)
                self.assertEqual(later['active_generations'][0]['role'],'implementation')
                self.assertEqual(later['active_generations'][0]['max_tokens'],32)
                self.assertIn('Coding: admitted inference',inference_activity_text(later))
                self.assertNotIn('Owned fixture',json.dumps(later['active_generations']))
            finally:
                release.set();thread.join(4)
            self.assertFalse(thread.is_alive())
            self.assertEqual(result[0]['choices'][0]['message']['content'],'Local fixture reply')
            after=call(server,'/health')
            self.assertFalse(after['inference_busy'])
            self.assertEqual(after['active_generations'],[])
            self.assertIsNone(after['inference_request_id'])

    def test_queued_request_does_not_invent_generation_time_or_budget(self):
        pool=broker.Pool();pool.children=children();pool.ready=True
        with owned_server(pool) as server, pool.locks['implementation']:
            health=call(server,'/health')
            self.assertTrue(health['inference_busy'])
            self.assertIsNone(health['inference_elapsed_seconds'])
            self.assertIsNone(health['inference_max_tokens'])
            self.assertEqual(health['active_generations'],[])
            self.assertIn('no generation timing observed',inference_activity_text(health))

    def test_failed_native_attempt_releases_the_observed_generation(self):
        pool=broker.Pool();pool.children=children();pool.ready=True
        with owned_server(pool) as server,patch.object(broker,'request',side_effect=RuntimeError('Owned failure')):
            with self.assertRaises(HTTPError):call(server,'/v1/chat/completions',body())
            status=call(server,'/health')
            self.assertFalse(status['inference_busy'])
            self.assertEqual(status['active_generations'],[])
            self.assertFalse(pool.generation_receipts)

    def test_installed_probe_requires_exact_role_and_monotonic_metadata(self):
        from ci_live_broker_memory import observe_generation_metadata
        seen={}
        row={'request_id':10,'role':'implementation','slot':'implementation','elapsed_seconds':2,'max_tokens':32}
        health={'models':{'implementation':{'generating':True}},'active_generations':[row]}
        self.assertEqual(observe_generation_metadata(health,seen),{'implementation'})
        self.assertEqual(observe_generation_metadata(health,seen),{'implementation'})
        for changed in ([],[dict(row,role='janus')],[dict(row,elapsed_seconds=1)],[dict(row,max_tokens=31)]):
            with self.subTest(changed=changed),self.assertRaises(ValueError):
                observe_generation_metadata(dict(health,active_generations=changed),seen)

if __name__=='__main__':unittest.main()
