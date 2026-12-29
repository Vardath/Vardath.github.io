"""Metrics must remain text-free and resilient to partial log writes."""
import json
import tempfile
import unittest
from pathlib import Path
from deepthort_local.planning_metrics import report


class MetricsV26(unittest.TestCase):
    def test_empty_log_is_explicit(self):
        with tempfile.TemporaryDirectory() as root:
            result=report(root)
            self.assertEqual(result['completed_model_requests'],0)
            self.assertIsNone(result['median_seconds'])

    def test_measures_repeated_inference_and_planning_stalls(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)
            rows=[{'event':'request_completed','data':{'seconds':v}} for v in (10,20,30)]
            (p/'model_client.jsonl').write_text('\n'.join(map(json.dumps,rows)),encoding='utf-8')
            passes=[{'event':'model_plan_pass','data':{'net_new_files':0,'remaining_gap_count':9,'invalid_json':True,'output_token_budget':640}},
                    {'event':'model_plan_pass','data':{'net_new_files':1,'remaining_gap_count':8,'invalid_json':False,'output_token_budget':384}},
                    {'event':'model_plan_pass','data':{'net_new_files':0,'remaining_gap_count':8,'invalid_json':False,'output_token_budget':0}}]
            (p/'planner.jsonl').write_text('\n'.join(map(json.dumps,passes))+'\nINVALID JSON\n',encoding='utf-8')
            r=report(p)
            self.assertEqual((r['mean_seconds'],r['median_seconds'],r['maximum_seconds']),(20,20,30))
            self.assertEqual(r['planner_passes_logged'],3)
            self.assertEqual(r['malformed_format_passes'],1)
            self.assertEqual(r['passes_with_new_files'],1)
            self.assertEqual(r['cached_completed_passes'],1)
            self.assertEqual(r['last_remaining_gap_count'],8)
            self.assertNotIn('prompt',json.dumps(r))

    def test_observed_capacity_replay_uses_only_successful_native_role_samples(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)
            def row(role,kind,seconds,success=True):
                return {'event':'inference_measurement','data':{'role':role,'kind':kind,
                    'seconds':seconds,'success':success,'private_text':'not returned'}}
            for role,rows in (
                ('janus',[row('janus','native',1),row('janus','native',3),row('janus','native',100,False)]),
                ('sentinel',[row('sentinel','native',4)]),
                ('broker',[row('janus','broker',90),row('memory','admission',200)])):
                (p/('inference_'+role+'.jsonl')).write_text('\n'.join(map(json.dumps,rows)),encoding='utf-8')
            out=report(p)['inference_by_role']['observed_capacity_scenarios']
            self.assertEqual(out['status'],'observed_input_scenarios')
            self.assertEqual([(r['role'],r['successful_native_samples']) for r in out['sources']],[('janus',2),('sentinel',1)])
            by_stat={r['duration_statistic']:r for r in out['scenarios']}
            mean=by_stat['mean_seconds']['trials'];p95=by_stat['p95_seconds']['trials']
            self.assertEqual([r['finish_ms'] for r in mean],[6000,4000])
            self.assertEqual([r['total_wait_ms'] for r in mean],[2000,0])
            self.assertEqual([r['finish_ms'] for r in p95],[7000,4000])
            self.assertFalse(out['live_capacity_verified'])
            self.assertFalse(out['authority'])
            self.assertNotIn('private_text',json.dumps(out))
    def test_capacity_scenario_no_observations_is_explicit(self):
        with tempfile.TemporaryDirectory() as root:
            out=report(root)['inference_by_role']['observed_capacity_scenarios']
            self.assertEqual(out['status'],'insufficient_observations')
            self.assertEqual(out['scenarios'],[])


if __name__=='__main__':
    unittest.main()
