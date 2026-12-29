"""Broker candidate routing contract; mocked children are not native proof."""
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock,patch
from triad_server import Pool,hosted_distinct_memory_mode
from deepthort_local.triad_errors import WorkerFailure
from deepthort_local.triad_profiles import MEMORY_PROFILE
from ci_native_distinct_memory import CANDIDATE_REVISION


def child(pid):return (8000+pid,'fixture-key',pid,Mock(return_value=True))

class DistinctMemoryBrokerRouting(unittest.TestCase):
    def test_default_unchanged_and_test_mode_is_hosted_only(self):
        self.assertFalse(hosted_distinct_memory_mode(env={},platform='linux'))
        with self.assertRaises(ValueError):hosted_distinct_memory_mode(env={'COBBLE_CI_DISTINCT_MEMORY_BROKER':'1'},platform='linux')
        with self.assertRaises(ValueError):hosted_distinct_memory_mode(env={'COBBLE_CI_DISTINCT_MEMORY_BROKER':'yes'},platform='win32')
        with patch('ci_native_distinct_memory.diagnostic_profile',return_value=('fixture',CANDIDATE_REVISION)) as verified:
            self.assertTrue(hosted_distinct_memory_mode(env={'COBBLE_CI_DISTINCT_MEMORY_BROKER':'1'},platform='win32'))
            self.assertEqual(verified.call_args.args[2],'long_term')
        pool=Pool();self.assertEqual(pool.memory_instance_count,1)
        self.assertEqual(pool.memory_slot('active'),0);self.assertEqual(pool.memory_slot('long_term'),0)
        self.assertEqual(set(pool.memory_inboxes),{0})

    def test_two_duties_use_distinct_inboxes_and_workers_without_cross_fallback(self):
        pool=Pool(distinct_memory=True);pool.serving=lambda:True
        a,b=child(11),child(22);pool.memory_children={0:a,1:b};pool.memory_child=a
        self.assertEqual(pool.memory_slot(None),0);self.assertEqual(pool.memory_slot('long_term'),1)
        self.assertIsNot(pool.memory_inboxes[0],pool.memory_inboxes[1])
        entered=threading.Barrier(2,timeout=3);observed=[];lock=threading.Lock()
        def generate(role,messages,tokens,index,selected,**kwargs):
            with lock:observed.append((index,selected[2]))
            entered.wait();return str(selected[2])
        with patch.object(pool,'_generate',side_effect=generate):
            with ThreadPoolExecutor(max_workers=2) as team:
                f=team.submit(pool.infer,'memory',[],96,memory_lane='active')
                g=team.submit(pool.infer,'memory',[],96,memory_lane='long_term')
                self.assertEqual((f.result(timeout=5),g.result(timeout=5)),('11','22'))
        self.assertEqual(set(observed),{(0,11),(1,22)});self.assertEqual(pool.memory_busy,set())
        # Current active model remains available, but an unavailable designated
        # long-term model is not impersonated by a different checkpoint.
        b[3].return_value=False
        with self.assertRaises(WorkerFailure) as error:pool.claim_memory('long_term')
        self.assertEqual(error.exception.code,'worker_exit')
        self.assertEqual(pool.claim_memory('active')[1][2],11)
        pool.memory_busy.clear()

    def test_only_failed_long_term_slot_is_restarted_after_confirmed_cleanup(self):
        from contextlib import ExitStack
        pool=Pool(distinct_memory=True);pool.ready=True;pool.memory_restart_enabled=True
        pool.memory_group=None;pool.memory_logs=None
        a,b=child(51),child(52);pool.memory_children={0:a,1:b};pool.memory_child=a
        stack=ExitStack();closed=[];stack.callback(lambda:closed.append(1));pool.memory_stacks[1]=stack
        b[3].return_value=False
        with patch('deepthort_local.triad_job.memory_specialist_admission') as admit,              patch.object(pool,'start_cached_worker',return_value=child(53)) as launch:
            pool.memory_busy.add(1);pool.supervise_memory(now=1);admit.assert_not_called()
            pool.memory_busy.clear();pool.supervise_memory(now=2)
            self.assertEqual(launch.call_args.kwargs['instance'],1)
            self.assertEqual(closed,[1]);self.assertIs(pool.memory_children[0],a)
            self.assertEqual(pool.memory_children[1][2],53);self.assertEqual(pool.memory_restart_count,{1:1})
            pool.supervise_memory(now=3);self.assertEqual(admit.call_count,1)
        pool.close_memory_workers()

    def test_status_exposes_distinct_revisions_without_changing_logical_scopes(self):
        pool=Pool(distinct_memory=True);pool.memory_restart_enabled=True
        a,b=child(31),child(32);pool.memory_children={0:a,1:b};pool.memory_child=a
        record=pool.status(False)['memory_model']
        self.assertEqual((record['configured_instances'],record['resident_instances']),(2,2))
        self.assertEqual([(r['duty'],r['pid'],r['revision']) for r in record['instances']],
                         [('active',31,MEMORY_PROFILE[2]),('long_term',32,CANDIDATE_REVISION)])
        self.assertEqual(record['recall_scopes'],['active','long_term','useful'])
        b[3].return_value=False
        record=pool.status(False)['memory_model']
        self.assertEqual(record['resident_instances'],1)
        self.assertIsNone(record['instances'][1]['pid'])
        self.assertEqual(record['instances'][1]['revision'],CANDIDATE_REVISION)

if __name__=='__main__':unittest.main()
