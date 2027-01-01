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
        self.assertEqual(install_plan(reference_ok=True,translator_ok=lambda _:True,role_ok=lambda role:True,runtime_ok=True,media_ok=True,
                         creative_ok=True,memory_ok=False,intelligence_ok=True,receptionist_ok=True)[0][:2],('download_model.py',('--role','memory')))
        self.assertEqual(install_plan(reference_ok=True,translator_ok=lambda _:True,role_ok=lambda role:True,runtime_ok=True,media_ok=True,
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

    def test_single_memory_start_and_both_scopes_use_one_process(self):
        from deepthort_local.memory_core_probe import exercise_instances
        p=Pool();p.ready=True
        p.children={r:(10,'key',124+i,lambda:True) for i,r in enumerate(PROFILES)}
        with patch('deepthort_local.triad_job.memory_specialist_admission') as admission, patch.object(
                p,'start_cached_worker',return_value=(100,'key',130,lambda:True)) as start:
            p.start_memory(None,None,None)
            self.assertEqual(admission.call_count,1)
            self.assertEqual(start.call_count,1)
            with self.assertRaisesRegex(ValueError,'Only one'):
                p.launch_memory_instance(1,None,None)
        ports=[]
        def answer(port,path,key,body,timeout):
            self.assertEqual(body['model'],'memory')
            ports.append(port)
            return {'model':'memory','choices':[{'message':{'content':'{"keep":["N1"],"reason":"Relevant"}'}}]}
        with patch('triad_server.request',side_effect=answer):
            for scope in ('active','long_term'):
                p.infer('memory',[{'role':'user','content':'Recall '+scope}],96,memory_lane=scope)
            result=exercise_instances(lambda:p.status(False),p.status(False)['pid'],
                lambda role,prompt,tokens:p.infer(role,[{'role':'user','content':prompt}],tokens),count=1)
        self.assertEqual(result['status'],'passed',result)
        self.assertEqual(ports,[100,100,100])
        memory=p.status(False)['memory_model']
        self.assertEqual((memory['configured_instances'],memory['resident_instances']),(1,1))
        self.assertEqual(memory['recall_scopes'],['active','long_term','useful'])
        self.assertEqual(memory['instances'][0]['completed'],3)

    def test_supervisor_replaces_only_the_one_dead_process(self):
        from contextlib import ExitStack
        p=Pool();p.ready=True
        p.children={r:(10,'key',124+i,lambda:True) for i,r in enumerate(PROFILES)}
        previous=dict(p.children)
        alive=[True];closed=[]
        def launch(stack,group,logs,role,instance):
            stack.callback(lambda:closed.append(instance))
            return (100,'key',130,lambda:alive[0])
        with ExitStack() as root, patch('deepthort_local.triad_job.memory_specialist_admission') as admission, patch.object(p,'start_cached_worker',side_effect=launch):
            p.start_memory(root,None,None)
            alive[0]=False
            p.memory_busy.add(0);p.supervise_memory();self.assertEqual(admission.call_count,1)
            p.memory_busy.clear()
            with patch.object(p,'start_cached_worker',return_value=(100,'key',230,lambda:True)):
                p.supervise_memory()
            self.assertEqual(closed,[0])
            self.assertEqual(p.memory_children[0][2],230)
            self.assertEqual(p.memory_restart_count,{0:1})
            self.assertEqual(p.status(False)['memory_model']['resident_instances'],1)
            self.assertEqual(p.children,previous)
            p.supervise_memory();self.assertEqual(admission.call_count,2)

    def test_concurrent_scope_requests_share_one_serial_worker(self):
        from concurrent.futures import ThreadPoolExecutor
        import time
        p=Pool();p.ready=True;p.serial_memory_mode=False
        p.children={r:(10,'key',124+i,lambda:True) for i,r in enumerate(PROFILES)}
        p.memory_children={0:(100,'key',130,lambda:True)}
        first=threading.Event();release=threading.Event(); observed=[]
        def answer(port,path,key,body,timeout):
            scope=body['messages'][0]['content']
            observed.append((port,scope))
            if scope=='active':
                first.set()
                if not release.wait(3): raise AssertionError('test did not release worker')
            return {'model':'memory','choices':[{'message':{'content':scope}}]}
        def recall(scope):
            return p.infer('memory',[{'role':'user','content':scope}],96,memory_lane=scope)
        with patch('triad_server.request',side_effect=answer),ThreadPoolExecutor(max_workers=2) as pool:
            one=pool.submit(recall,'active')
            self.assertTrue(first.wait(3))
            two=pool.submit(recall,'long_term')
            stop=time.monotonic()+2
            try:
                while p.locks['memory'].waiting()!=1 and time.monotonic()<stop:time.sleep(.02)
                self.assertEqual(p.locks['memory'].waiting(),1)
                self.assertEqual(observed,[(100,'active')])
            finally:
                release.set()
            self.assertEqual((one.result(3),two.result(3)),('active','long_term'))
        self.assertEqual(observed,[(100,'active'),(100,'long_term')])

    def test_failed_scope_is_not_replayed_or_sent_to_hidden_peer(self):
        from deepthort_local.triad_errors import WorkerFailure
        p=Pool();p.ready=True
        p.children={r:(10,'key',124+i,lambda:True) for i,r in enumerate(PROFILES)}
        p.memory_children={0:(100,'key',130,lambda:True),1:(101,'key',131,lambda:True)}
        with patch('triad_server.request',side_effect=WorkerFailure('native_error')) as send:
            with self.assertRaises(WorkerFailure):
                p.infer('memory',[{'role':'user','content':'long term'}],96,memory_lane='long_term')
            self.assertEqual(send.call_count,1)
            self.assertEqual(send.call_args.args[0],100)
        model=p.status(False)['memory_model']
        self.assertEqual(model['resident_instances'],1)
        self.assertEqual(model['instances'][0]['failed'],1)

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
