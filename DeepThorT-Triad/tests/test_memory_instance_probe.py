import unittest
from unittest.mock import patch
from deepthort_local import memory_instance_probe as probe

class MemoryInstanceProbeTests(unittest.TestCase):
    def test_serial_admission_and_distinct_fixed_cases(self):
        workers=[{'pid':1},{'pid':2}]
        def sample(ws):
            return {'workers':{str(w['pid']):{'peak_commit_bytes':10} for w in ws},
                    'sum_private_commit_bytes':20,'sum_working_set_bytes':30,'cpu_rate':5000,'slots':1}
        with patch.object(probe,'sample',side_effect=sample),patch.object(probe,'ask',side_effect=lambda w,c:{'pid':w['pid'],'correct':True,'case':c[1]}):
            result=probe.trial(workers,probe.PROMPTS)
        self.assertFalse(result['concurrent_dispatch'])
        self.assertEqual([r['case'] for r in result['requests']],['A','B'])
        self.assertEqual(result['peak_sampled_sum_private_commit_bytes'],20)
    def test_missing_root_never_launches(self):
        with patch.object(probe,'verify_root_cap',side_effect=RuntimeError('missing cap')),patch.object(probe,'model_group') as launch:
            result=probe.exercise(None)
        self.assertEqual(result['status'],'blocked')
        launch.assert_not_called()

    def test_team_requires_five_live_distinct_workers(self):
        rows=[{'pid':i,'alive':lambda:True} for i in range(1,6)]
        self.assertEqual(probe.team_identity(rows),list(range(1,6)))
        with self.assertRaises(RuntimeError):
            probe.team_identity(rows[:-1]+[rows[0]])
        rows[-1]['alive']=lambda:False
        with self.assertRaises(RuntimeError):probe.team_identity(rows)

    def test_scaling_uses_identical_workload_at_each_count(self):
        for n in (2,3,4):
            workers=[{'pid':i,'alive':lambda:True} for i in range(1,n+1)]
            seen=[]
            def trial(ws,cases):
                self.assertEqual(len(ws),n)
                seen.extend(cases)
                return {'requests':[{'correct':True,'pid':w['pid']} for w,c in zip(ws,cases)]}
            with patch.object(probe,'trial',side_effect=trial):
                result=probe.scaling_recall(workers)
            self.assertEqual(tuple(seen),probe.SCALING_CASES)
            self.assertEqual(len(result['requests']),4)
            residents=[{'pid':i,'alive':lambda:True} for i in range(1,n+4)]
            self.assertEqual(len(probe.team_identity(residents,n)),n+3)
            with self.assertRaisesRegex(RuntimeError,'Distinct protected'):
                probe.team_identity(residents[:-1]+[residents[0]],n)
            with self.assertRaisesRegex(RuntimeError,'Distinct protected'):
                probe.team_identity(residents[:-1],n)
            residents[-1]['alive']=lambda:False
            with self.assertRaisesRegex(RuntimeError,'resident worker exited'):
                probe.team_identity(residents,n)

if __name__=='__main__':unittest.main()
