import json
import tempfile
import unittest
from pathlib import Path
from deepthort_local.anomaly_detection import analyze,review,execute
SPEC={'csv':'data.csv','delimiter':',','column':'value','baseline_rows':4,
      'missing_tokens':['NA'],'iqr_multiplier':'1.5'}
RAW=b'value\n1\n2\n3\n4\n-2\n2\n8\nNA\n'
class AnomalyTests(unittest.TestCase):
    def test_exact_threshold_and_rows(self):
        r=analyze(RAW,SPEC)
        self.assertEqual(r['lower_threshold']['exact'],'-1/2')
        self.assertEqual(r['upper_threshold']['exact'],'11/2')
        self.assertEqual([x['data_row'] for x in r['examples']],[5,7])
        self.assertEqual((r['below'],r['above'],r['unflagged'],r['monitoring_missing']),(1,1,1,1))
        self.assertFalse(r['anomalies_verified'])
    def test_zero_iqr_and_missing_baseline(self):
        r=analyze(b'value\n2\n2\n2\n2\n2\n3\n',SPEC)
        self.assertTrue(r['degenerate_zero_iqr']);self.assertEqual(r['above'],1)
        with self.assertRaises(ValueError):analyze(b'value\n2\nNA\n2\n2\n3\n',SPEC)
    def test_guarded_report(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);(root/'data.csv').write_bytes(RAW)
            (root/'spec.json').write_text(json.dumps(SPEC),encoding='utf-8')
            plan,_=review(root,'spec.json','flags.json')
            self.assertEqual(execute(root,plan)['flagged'],2)
            self.assertEqual(json.loads((root/'flags.json').read_text()),analyze(RAW,SPEC))
            plan,_=review(root,'spec.json','later.json')
            (root/'data.csv').write_bytes(RAW+b'4\n')
            with self.assertRaises(ValueError):execute(root,plan)
            self.assertFalse((root/'later.json').exists())

    def test_optional_change_points_preserve_iqr_and_row_identity(self):
        from unittest.mock import patch
        raw=b'value\n1\n1\n1\n1\n8\n8\n8\n8\n'
        spec=dict(SPEC,change_points={'count':1,'min_segment':2})
        with patch('deepthort_local.intelligence_runtime.invoke',return_value={'points':[4]}) as call:
            result=analyze(raw,spec)
            points=result.pop('change_points')
            self.assertEqual(points['status'],'candidate_segmentation')
            self.assertEqual(points['points'],[{'after_data_row':4,'next_data_row':5}])
            self.assertEqual(result,analyze(raw,SPEC))
            call.assert_called_once_with('--change-points',{'values':['1']*4+['8']*4,'spec':spec['change_points']},timeout=30)
        for invalid in ([0],[7],[4,4],[True],['4']):
            with patch('deepthort_local.intelligence_runtime.invoke',return_value={'points':invalid}):
                self.assertEqual(analyze(raw,spec)['change_points']['status'],'unavailable')
        with patch('deepthort_local.intelligence_runtime.invoke',side_effect=ValueError('missing')):
            self.assertEqual(analyze(raw,spec)['change_points']['status'],'unavailable')
        with patch('deepthort_local.intelligence_runtime.invoke') as call:
            self.assertEqual(analyze(RAW,spec)['change_points']['status'],'missing_rows')
            self.assertEqual(analyze(b'value\n2\n2\n2\n2\n2\n2\n',spec)['change_points']['status'],'constant_signal')
            self.assertEqual(analyze(raw,dict(SPEC,change_points={'count':5,'min_segment':2}))['change_points']['status'],'insufficient_rows')
            call.assert_not_called()

    def test_change_point_gain_filter_removes_forced_weak_boundary(self):
        from unittest.mock import patch
        raw=b'value\n'+b'0\n'*4+b'10\n'*8
        spec=dict(SPEC,change_points={'count':2,'min_segment':2,'min_gain_fraction':'1/10'})
        with patch('deepthort_local.intelligence_runtime.invoke',return_value={'points':[4,8]}) as call:
            result=analyze(raw,spec)
            cp=result.pop('change_points')
            self.assertEqual(cp['points'],[{'after_data_row':4,'next_data_row':5}])
            self.assertEqual(cp['native_candidate_count'],2)
            self.assertEqual(cp['gain_checks'],[
                {'after_data_row':4,'left_start_data_row':1,'right_end_data_row':8,'meets_min_gain':True},
                {'after_data_row':8,'left_start_data_row':5,'right_end_data_row':12,'meets_min_gain':False}])
            self.assertEqual(result,analyze(raw,SPEC))
            call.assert_called_once_with('--change-points',
                {'values':['0']*4+['10']*8,'spec':spec['change_points']},timeout=30)
        with patch('deepthort_local.intelligence_runtime.invoke',return_value={'points':[4,8]}):
            strict=dict(SPEC,change_points=dict(spec['change_points'],min_gain_fraction='1'))
            self.assertEqual(analyze(raw,strict)['change_points']['status'],'no_candidate_meets_gain')
        with patch('deepthort_local.intelligence_runtime.invoke') as call:
            for invalid in ('0','-1','2',True,None):
                with self.assertRaises(ValueError):
                    analyze(raw,dict(SPEC,change_points=dict(spec['change_points'],min_gain_fraction=invalid)))
            call.assert_not_called()

    def test_optional_sequential_drift_preserves_iqr_and_detection_rows(self):
        from unittest.mock import patch
        raw=b'value\n0\n0\n0\n0\n1\n1\n1\n1\n'
        spec=dict(SPEC,sequential_drift={'delta':'1/500'})
        with patch('deepthort_local.intelligence_runtime.invoke',return_value={'signals':[6]}) as call:
            result=analyze(raw,spec)
            drift=result.pop('sequential_drift')
            self.assertEqual(drift['status'],'candidate_drift')
            self.assertEqual(drift['signals'],[{'detected_at_data_row':6}])
            self.assertEqual(result,analyze(raw,SPEC))
            call.assert_called_once_with('--sequential-drift',{'values':['0']*4+['1']*4,'spec':spec['sequential_drift']},timeout=30)
        with patch('deepthort_local.intelligence_runtime.invoke',return_value={'signals':[]}):
            self.assertEqual(analyze(raw,spec)['sequential_drift']['status'],'no_signal_observed')
        for bad in ([0],[9],[6,6],[True],['6'],[7,6]):
            with patch('deepthort_local.intelligence_runtime.invoke',return_value={'signals':bad}):
                self.assertEqual(analyze(raw,spec)['sequential_drift']['status'],'unavailable')
        with patch('deepthort_local.intelligence_runtime.invoke',side_effect=ValueError('missing')):
            self.assertEqual(analyze(raw,spec)['sequential_drift']['status'],'unavailable')
        with patch('deepthort_local.intelligence_runtime.invoke') as call:
            self.assertEqual(analyze(RAW,spec)['sequential_drift']['status'],'missing_rows')
            self.assertEqual(analyze(b'value\n2\n2\n2\n2\n3\n',spec)['sequential_drift']['status'],'normalization_required')
            call.assert_not_called()
        for delta in ('0','1','-1/2'):
            with self.assertRaises(ValueError):analyze(raw,dict(SPEC,sequential_drift={'delta':delta}))
