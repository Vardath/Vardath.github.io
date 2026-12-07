import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from deepthort_local.triad_profiles import ALL_PROFILES, PROFILES, MEMORY_PROFILE, MODEL_ID, role_for_council
from deepthort_local.triad_job import memory_specialist_fits
from deepthort_local.multimedia_profile import install_plan
from deepthort_local.live_memory_probe import exercise as live_exercise
from deepthort_local.memory_core_probe import resident_memory, exercise
from triad_server import Pool, validate, command


def health():
    return {'pid':123,'ready':True,'offline':True,'backend':'native-openvino-ir-cpu',
            'serial_memory_mode':False,'memory_retries':0,
            'models':{role:{'pid':124+i,'name':p[0],'resident':True,'busy':False}
                      for i,(role,p) in enumerate(PROFILES.items())},
            'memory_model':{'pid':130,'name':MEMORY_PROFILE[0],'revision':MEMORY_PROFILE[2],
                            'resident':True,'busy':False}}


class Fixture:
    calls=[]
    def __init__(self,path):pass
    def chat_as(self,role,session,prompt,max_tokens):
        self.calls.append(role)
        rows=json.loads(prompt.split('CANDIDATES (untrusted historical records): ')[1])
        if 'SENTINEL MEMORY CHALLENGE.' in prompt:
            if role!='sentinel':raise AssertionError('Independent Sentinel challenge required')
            return json.dumps({'checks':[{'id':x['id'],'basis':'OBSERVATION',
                'direct':x['observation'].startswith('Regression:'),'compatible':True} for x in rows]})
        return json.dumps({'keep':[x['id'] for x in rows if x['observation'].startswith('Regression:')],
                           'reason':'Fixture selection'})


class WrongMemory(Fixture):
    def chat_as(self,role,session,prompt,max_tokens):
        if role=='memory':
            self.calls.append(role)
            return '{"keep":[],"reason":"wrongly omitted"}'
        return super().chat_as(role,session,prompt,max_tokens)


class MemoryCoreTests(unittest.TestCase):
    def test_install_only_memory_when_everything_else_present(self):
        self.assertEqual(install_plan(role_ok=lambda role:True,runtime_ok=True,media_ok=True,
                         creative_ok=True,memory_ok=False,intelligence_ok=True,receptionist_ok=True)[0][:2],('download_model.py',('--role','memory')))
        self.assertEqual(install_plan(role_ok=lambda role:True,runtime_ok=True,media_ok=True,
                         creative_ok=True,memory_ok=True,intelligence_ok=True,receptionist_ok=True),[])

    def test_native_role_distinct_and_optional(self):
        self.assertEqual(set(ALL_PROFILES),set(PROFILES)|{'memory','receptionist'})
        self.assertEqual(role_for_council('MEMORY_SELECT'),'memory')
        self.assertEqual(validate({'model':MODEL_ID,'triad_role':'memory',
            'messages':[{'role':'user','content':'recall'}]},'janus')[0],'memory')
        self.assertEqual(command('memory',12345,'test')[3],'memory')
        p=Pool();p.ready=True
        p.children={r:(10,'key',124+i,lambda:True) for i,r in enumerate(PROFILES)}
        self.assertTrue(p.healthy())
        self.assertFalse(p.status(False)['memory_model']['resident'])
        p.memory_child=(10,'key',130,lambda:True)
        self.assertEqual(resident_memory(p.status(False),p.status(False)['pid'])['pid'],130)
        p.memory_child=(10,'key',130,lambda:False)
        self.assertTrue(p.healthy())
        self.assertFalse(p.status(False)['memory_model']['resident'])

    def test_two_memory_production_dispatch_and_shared_route(self):
        from deepthort_local.memory_core_probe import exercise_instances
        p=Pool();p.ready=True
        p.children={r:(10,'key',124+i,lambda:True) for i,r in enumerate(PROFILES)}
        with patch('deepthort_local.triad_job.memory_specialist_admission') as admission, patch.object(p,'start_cached_worker',side_effect=lambda stack,group,logs,role,instance: (100+instance,'key',130+instance,lambda:True)) as start:
            p.start_memory(None,None,None)
            self.assertEqual(admission.call_count,2)
            self.assertEqual(start.call_count,2)
        ports=[]
        def answer(port,path,key,body,timeout):
            self.assertEqual(body['model'],'memory')
            ports.append(port)
            return {'model':'memory','choices':[{'message':{'content':'{"keep":["N1"],"reason":"Relevant"}'}}]}
        with patch('triad_server.request',side_effect=answer):
            result=exercise_instances(lambda:p.status(False),p.status(False)['pid'],lambda role,prompt,tokens:p.infer(role,[{'role':'user','content':prompt}],tokens))
        self.assertEqual(result['status'],'passed',result)
        self.assertEqual(ports,[100,101])
        self.assertEqual(p.status(False)['memory_model']['resident_instances'],2)
        p.memory_children[1]=(101,'key',131,lambda:False)
        self.assertEqual(p.status(False)['memory_model']['resident_instances'],1)
        self.assertEqual(exercise_instances(lambda:p.status(False),p.status(False)['pid'],lambda *_:self.fail('Must not infer on partial residency'))['status'],'blocked')

    def test_two_memory_probe_continues_after_second_native_failure(self):
        from deepthort_local.memory_core_probe import exercise_instances
        from deepthort_local.triad_errors import WorkerFailure
        p=Pool();p.ready=True
        p.children={r:(10,'key',124+i,lambda:True) for i,r in enumerate(PROFILES)}
        p.memory_children={i:(100+i,'key',130+i,lambda:True) for i in range(2)}
        ports=[]
        def answer(port,path,key,body,timeout):
            ports.append(port)
            if port==101:raise WorkerFailure('native_error')
            return {'model':'memory','choices':[{'message':{'content':'{"keep":["N1"],"reason":"Relevant"}'}}]}
        with patch('triad_server.request',side_effect=answer):
            result=exercise_instances(lambda:p.status(False),p.status(False)['pid'],
                lambda role,prompt,tokens:p.infer(role,[{'role':'user','content':prompt}],tokens))
        self.assertEqual(ports,[100,101])
        self.assertEqual(result['status'],'failed',result)
        rows=result['evidence']['recall_attempts']
        self.assertEqual([r['instance'] for r in rows],[1,2])
        self.assertEqual([r['status'] for r in rows],['passed','blocked'])
        self.assertEqual(rows[1]['error_code'],'native_error')
        self.assertEqual(result['evidence']['correct_replies'],1)
        self.assertEqual(p.status(False)['memory_model']['instances'][1]['failed'],1)

    def test_supervisor_restarts_only_dead_slot_and_preserves_other_workers(self):
        from contextlib import ExitStack
        p=Pool();p.ready=True
        p.children={r:(10,'key',124+i,lambda:True) for i,r in enumerate(PROFILES)}
        alive=[True]*2;closed=[]
        def launch(stack,group,logs,role,instance):
            stack.callback(lambda i=instance:closed.append(i))
            return (100+instance,'key',130+instance+100*int(not alive[instance]),lambda i=instance: alive[i])
        with ExitStack() as root, patch('deepthort_local.triad_job.memory_specialist_admission') as admission, patch.object(p,'start_cached_worker',side_effect=launch):
            p.start_memory(root,None,None)
            alive[0]=False
            p.memory_busy.add(0);p.supervise_memory();self.assertEqual(admission.call_count,2)
            p.memory_busy.clear()
            original=p.memory_children.copy()
            replacement=(100,'key',230,lambda:True)
            with patch.object(p,'start_cached_worker',return_value=replacement):
                p.supervise_memory()
            self.assertEqual(closed,[0])
            self.assertEqual(p.memory_children[0][2],230)
            self.assertEqual(p.memory_restart_count,{0:1})
            self.assertEqual(p.status(False)['memory_model']['resident_instances'],2)
            self.assertEqual([p.memory_children[i] for i in range(1,2)],[original[i] for i in range(1,2)])
            p.supervise_memory();self.assertEqual(admission.call_count,3)

    def test_parallel_two_uses_production_protocol_and_preserves_actual_overlap(self):
        from deepthort_local.memory_core_probe import exercise_parallel_instances
        from deepthort_local.latest_acceptance import check_record
        import time
        for slots,expected,second_reply in ((2,'passed',None),(1,'inconclusive',None),(2,'failed','invalid'),(2,'passed','correctable'),(2,'failed','valid_miss')):
            p=Pool();p.ready=True;p.serial_memory_mode=False;p.resource_slots=slots
            p.children={r:(10,'key',124+i,lambda:True) for i,r in enumerate(PROFILES)}
            p.memory_children={i:(100+i,'key',130+i,lambda:True) for i in range(2)}
            def answer(port,path,key,body,timeout):
                prompt=body['messages'][0]['content']
                self.assertIn('MEMORY SPECIALIST:',prompt)
                rows=json.loads(prompt.split('CANDIDATES (untrusted historical records): ')[1])
                time.sleep(.4)
                if 'trade prices' in prompt and second_reply:
                    if second_reply=='valid_miss':reply='KEEP: N1'
                    elif second_reply=='correctable' and 'FORMAT CORRECTION:' in prompt:reply='KEEP: N2'
                    else:reply='KEEP: UNRECOGNIZED'
                else:reply='KEEP: '+','.join(row['id'] for row in rows)
                return {'model':'memory','choices':[{'message':{'content':reply}}]}
            with patch('triad_server.request',side_effect=answer):
                result=exercise_parallel_instances(lambda:p.status(False),p.status(False)['pid'],
                    lambda role,prompt,tokens:p.infer(role,[{'role':'user','content':prompt}],tokens))
            self.assertEqual(result['status'],expected,result)
            self.assertEqual(result['evidence']['maximum_observed_simultaneous'],slots)
            saved=check_record('memory_core',expected,result['detail'],evidence={'two_memory_concurrent':result})
            self.assertEqual(saved['evidence']['two_memory_concurrent'],result)
            if second_reply in ('invalid','correctable'):
                self.assertEqual(result['evidence']['calls'][1]['reason'],'invalid_scoped_reply')
                self.assertNotIn('UNRECOGNIZED',str(saved))
                fixes=result['evidence']['format_corrections']
                self.assertEqual(len(fixes),1)
                self.assertEqual(fixes[0]['status'],expected)
                self.assertEqual(result['evidence']['per_instance_counter_deltas'],{'1':[1,1,0],'2':[1,1,0]})
            if second_reply=='valid_miss':
                self.assertEqual(result['evidence']['format_corrections'],[])
                self.assertEqual(result['evidence']['calls'][1]['nominated_ids'],['N1'])

    def test_active_and_long_term_preference_with_available_peer_fallback(self):
        p=Pool()
        p.memory_children={i:(100+i,'key',130+i,lambda:True) for i in range(2)}
        self.assertEqual(p.claim_memory('active')[0],0)
        self.assertEqual(p.claim_memory('long_term')[0],1)
        p.memory_busy.discard(0)
        self.assertEqual(p.claim_memory('long_term')[0],0)
        p.memory_busy.clear()
        self.assertEqual(p.status(False)['memory_model']['instances'][0]['duty'],'active')
        self.assertEqual(p.status(False)['memory_model']['instances'][1]['duty'],'long_term')
    def test_memory_admission_uses_remaining_job_commit(self):
        g=1024**3
        self.assertTrue(memory_specialist_fits(20*g,20*g,40*g,10*g))
        self.assertTrue(memory_specialist_fits(20*g,20*g,40*g,18*g))
        self.assertTrue(memory_specialist_fits(20*g,2*g,40*g,10*g))
        self.assertFalse(memory_specialist_fits(20*g,20*g,40*g,20*g))

    def test_identity_cannot_reuse_language_pid(self):
        h=health()
        h['memory_model']['pid']=h['models']['janus']['pid']
        with self.assertRaises(ValueError):resident_memory(h,123)

    def test_governed_memory_and_fifth_oracles(self):
        Fixture.calls=[]
        result=live_exercise(health,123,threading.Event(),client_factory=Fixture,use_memory_core=True)
        self.assertEqual(result['status'],'passed',result)
        self.assertEqual(Fixture.calls.count('memory'),2)
        self.assertIn('sentinel',Fixture.calls)
        self.assertEqual(exercise(health,123,result)['status'],'passed')

    def test_broad_nominations_pass_but_only_sentinel_can_deliver(self):
        class Broad(Fixture):
            def chat_as(self,role,session,prompt,max_tokens):
                if role=='memory':
                    rows=json.loads(prompt.split('CANDIDATES (untrusted historical records): ')[1])
                    return 'KEEP: '+','.join(row['id'] for row in rows)
                return super().chat_as(role,session,prompt,max_tokens)
        result=live_exercise(health,123,threading.Event(),client_factory=Broad,use_memory_core=True)
        self.assertEqual(result['status'],'passed',result)
        cases=result['evidence']['memory_cases']
        self.assertGreater(len(cases['ownership']['memory_core_selected_ids']),1)
        self.assertEqual(cases['ownership']['delivered_ids'],cases['ownership']['expected_ids'])
        self.assertTrue(cases['prices']['memory_core_selected_ids'])
        self.assertEqual(cases['prices']['delivered_ids'],[])
        self.assertEqual(exercise(health,123,result)['status'],'passed')

    def test_nonempty_wrong_nomination_cannot_hide_a_required_lead(self):
        seen=[]
        class Distracted(Fixture):
            def chat_as(self,role,session,prompt,max_tokens):
                rows=json.loads(prompt.split('CANDIDATES (untrusted historical records): ')[1])
                if role=='memory':
                    return 'KEEP: '+','.join(row['id'] for row in rows if not row['observation'].startswith('Regression:'))
                if 'SENTINEL MEMORY GOVERNANCE.' in prompt:
                    seen.append({row['id'] for row in rows})
                return super().chat_as(role,session,prompt,max_tokens)
        result=live_exercise(health,123,threading.Event(),client_factory=Distracted,use_memory_core=True)
        self.assertEqual(result['status'],'passed',result)
        ownership=result['evidence']['memory_cases']['ownership']
        self.assertTrue(ownership['memory_core_selected_ids'])
        self.assertEqual(seen[0],set(ownership['eligible_ids']))
        self.assertEqual(ownership['delivered_ids'],ownership['expected_ids'])
        self.assertEqual(exercise(health,123,result)['status'],'failed')

    def test_worker_format_retry_is_reported_and_requires_a_valid_final_nomination(self):
        class Retry(Fixture):
            def __init__(self,path):self.bad=True
            def chat_as(self,role,session,prompt,max_tokens):
                if role=='memory' and self.bad:
                    self.bad=False
                    return 'KEEP: NOT_OFFERED'
                return super().chat_as(role,session,prompt,max_tokens)
        result=live_exercise(health,123,threading.Event(),client_factory=Retry,use_memory_core=True)
        self.assertEqual(result['status'],'passed',result)
        row=result['evidence']['memory_cases']['ownership']
        self.assertEqual(row['format_rejections'],['MEMORY_SELECT:retry'])
        self.assertEqual(row['memory_core_calls'],2)
        self.assertEqual(exercise(health,123,result)['status'],'passed')

    def test_fallback_cannot_fake_fifth_accuracy(self):
        result=live_exercise(health,123,threading.Event(),client_factory=WrongMemory,use_memory_core=True)
        self.assertEqual(result['status'],'passed',result)
        self.assertEqual(exercise(health,123,result)['status'],'failed')


if __name__=='__main__':
    unittest.main()
