import copy,unittest
from ci_native_distinct_broker import worker_rows,verify_delta
from deepthort_local.triad_profiles import MEMORY_PROFILE,PROFILES
from ci_native_distinct_memory import CANDIDATE_REVISION

def health():
    rows=[{'instance':1,'duty':'active','pid':101,'revision':MEMORY_PROFILE[2],'resident':True,'restart_state':'resident','attempted':0,'completed':0,'failed':0},
          {'instance':2,'duty':'long_term','pid':102,'revision':CANDIDATE_REVISION,'resident':True,'restart_state':'resident','attempted':0,'completed':0,'failed':0}]
    return {'pid':500,'backend':'native-openvino-ir-cpu','ready':True,
            'memory_model':{'configured_instances':2,'resident_instances':2,'recall_scopes':['active','long_term','useful'],'instances':rows},
            'models':{role:{'pid':200+i,'resident':True} for i,role in enumerate(PROFILES)},
            'receptionist_model':{'pid':300,'resident':True,'stage':'resident'}}

class NativeDistinctBrokerEvidence(unittest.TestCase):
    def test_exact_six_pids_and_three_memory_scopes_required(self):
        h=health();self.assertEqual(set(worker_rows(h,pid=500)),{'active','long_term'})
        for mutate in (lambda x:x['memory_model']['instances'][1].update(pid=101),
                       lambda x:x['memory_model']['instances'][1].update(revision=MEMORY_PROFILE[2]),
                       lambda x:x['memory_model'].update(recall_scopes=['active','long_term']),
                       lambda x:x['receptionist_model'].update(resident=False),
                       lambda x:x['models']['janus'].update(pid=101),
                       lambda x:x['memory_model'].update(resident_instances=1)):
            bad=copy.deepcopy(h);mutate(bad)
            with self.assertRaises(ValueError):worker_rows(bad,pid=500)
    def test_real_lane_counters_require_matching_pid_and_no_errors(self):
        before=worker_rows(health(),pid=500);after=copy.deepcopy(before)
        for v in after.values():v.update(attempted=4,completed=4)
        recalls=[{'lane':lane,'pid':row['pid'],'native_tool_selected':True} for lane,row in before.items() for _ in range(2)]
        self.assertTrue(verify_delta(before,after,recalls))
        bad=copy.deepcopy(after);bad['active']['failed']=1
        with self.assertRaises(ValueError):verify_delta(before,bad,recalls)
        wrong=copy.deepcopy(recalls);wrong[-1]['pid']=101
        with self.assertRaises(ValueError):verify_delta(before,after,wrong)

if __name__=='__main__':unittest.main()
