import tempfile
import unittest
from pathlib import Path
from deepthort_local.unattended_work import ActivityWatch,INFERENCE_SECONDS,QUEUE_SECONDS,CLIENT_SECONDS
from deepthort_local.video_planning import requested_seconds,outline,save_plan,load_plan,binding,create_plan
from deepthort_local.video_render import file_hash,stamp,concat_manifest
from deepthort_local.visual_probe import scenario

class LongWorkTests(unittest.TestCase):
    def test_watchdog_renews_on_activity_not_wall_time(self):
        class Child:
            def activity(self):return (counter[0],0,0)
        counter=[0];clock=[0]
        watch=ActivityWatch(Child(),idle=30,clock=lambda:clock[0],interval=0)
        for minute in range(100):
            clock[0]+=60;counter[0]+=1
            watch.check('render')
        clock[0]+=31
        with self.assertRaisesRegex(TimeoutError,'no observed'):watch.check('render')

    def test_production_has_no_wall_clock_leases(self):
        self.assertIsNone(CLIENT_SECONDS)
        self.assertIsNone(INFERENCE_SECONDS)
        self.assertIsNone(QUEUE_SECONDS)
        from deepthort_local.role_inbox import RoleInbox
        self.assertIsNone(RoleInbox('janus').wait_seconds)

    def test_resource_rejection_retries_identical_packet_beyond_old_ceiling(self):
        import io,json
        from urllib.error import HTTPError
        from unittest.mock import patch
        from deepthort_local.client import LocalModelClient,MODEL_ID
        from deepthort_local.triad_errors import WorkerFailure
        class Reply(io.BytesIO):
            pass
        class Opener:
            def __init__(self):
                self.packets=[]
            def open(self,req,timeout=None):
                self.packets.append(req.data)
                if len(self.packets)<=6:
                    raise HTTPError(req.full_url,500,'resource',{},io.BytesIO(b'{"code":"memory_pressure"}'))
                return Reply(json.dumps({'model':MODEL_ID,'triad_role':'implementation',
                    'choices':[{'message':{'content':'done'},'finish_reason':'stop'}]}).encode())
        with tempfile.TemporaryDirectory() as tmp:
            model=LocalModelClient(Path(tmp)/'chat.sqlite3')
            opener=Opener()
            with patch('deepthort_local.client.local_opener',return_value=opener),patch('deepthort_local.client.time.sleep') as sleep:
                self.assertEqual(model.chat('scope','exact original prompt'),'done')
            self.assertEqual(len(opener.packets),7)
            self.assertEqual(len(set(opener.packets)),1)
            self.assertGreater(sleep.call_count,50)
            self.assertEqual(model.history('scope'),[{'role':'user','content':'exact original prompt'},{'role':'assistant','content':'done'}])
            opener=Opener()
            with patch('deepthort_local.client.local_opener',return_value=opener),patch('deepthort_local.client.time.sleep') as sleep:
                with self.assertRaises(WorkerFailure):
                    model.chat('cancel','cancel me',cancelled=lambda:sleep.call_count>=60)
            self.assertEqual(model.history('cancel'),[])
            self.assertGreater(len(opener.packets),3)

    def test_exact_inference_after_confirmed_worker_exit_and_pre_dispatch_refusal(self):
        import io,json
        from urllib.error import HTTPError
        from unittest.mock import Mock,patch
        from deepthort_local.client import LocalModelClient,MODEL_ID
        failures=[(503,'worker_busy'),(500,'worker_exit'),(500,'worker_exit')]
        payloads=[]
        def open_packet(req,timeout):
            payloads.append(req.data)
            if failures:
                status,code=failures.pop(0)
                raise HTTPError(req.full_url,status,'fixture',{},io.BytesIO(json.dumps({'code':code}).encode()))
            return io.BytesIO(json.dumps({'model':MODEL_ID,'triad_role':'implementation',
                'choices':[{'message':{'content':'recovered'},'finish_reason':'stop'}]}).encode())
        with tempfile.TemporaryDirectory() as tmp:
            model=LocalModelClient(Path(tmp)/'chat.sqlite3')
            opener=Mock();opener.open.side_effect=open_packet
            with patch('deepthort_local.client.local_opener',return_value=opener),patch('deepthort_local.client.time.sleep') as delay:
                self.assertEqual(model.chat('recovery','exact request'),'recovered')
            self.assertEqual(len(payloads),4)
            self.assertEqual(len(set(payloads)),1)
            self.assertEqual(delay.call_count,50)
            self.assertEqual([row['content'] for row in model.history('recovery')],['exact request','recovered'])
            for status,code in ((503,'native_error'),(500,'transport_error'),(500,'context_limit')):
                opener.open.reset_mock()
                opener.open.side_effect=lambda req,timeout: (_ for _ in ()).throw(
                    HTTPError(req.full_url,status,'fixture',{},io.BytesIO(json.dumps({'code':code}).encode())))
                with patch('deepthort_local.client.local_opener',return_value=opener),patch('deepthort_local.client.time.sleep') as delay:
                    with self.assertRaises(HTTPError):model.chat('refused','no replay')
                opener.open.assert_called_once()
                delay.assert_not_called()
            opener.open.reset_mock()
            opener.open.side_effect=ConnectionResetError('ambiguous client connection')
            with patch('deepthort_local.client.local_opener',return_value=opener),patch('deepthort_local.client.time.sleep') as delay:
                with self.assertRaises(ConnectionResetError):model.chat('refused','no replay')
            opener.open.assert_called_once()
            delay.assert_not_called()
            self.assertEqual(model.history('refused'),[])
            diagnostic=LocalModelClient(Path(tmp)/'diagnostic.sqlite3',timeout=10)
            opener.open.reset_mock()
            opener.open.side_effect=lambda req,timeout: (_ for _ in ()).throw(
                HTTPError(req.full_url,500,'fixture',{},io.BytesIO(b'{"code":"worker_exit"}')))
            with patch('urllib.request.build_opener',return_value=opener),patch('deepthort_local.client.time.sleep') as delay:
                with self.assertRaises(HTTPError):diagnostic.chat('diagnostic','bounded probe')
            opener.open.assert_called_once()
            delay.assert_not_called()

    def test_receptionist_confirmed_empty_answer_recovery_is_read_only_and_bounded(self):
        import io,json
        from urllib.error import HTTPError
        from unittest.mock import Mock,patch
        from deepthort_local.client import LocalModelClient,MODEL_ID
        original='You are Cobble’s receptionist. Observed work: label WREN-361. What label?'
        packets=[]
        def attempt(req,timeout):
            packets.append(json.loads(req.data))
            if len(packets)==1:
                raise HTTPError(req.full_url,500,'fixture',{},io.BytesIO(b'{"code":"empty_answer"}'))
            return io.BytesIO(json.dumps({'model':MODEL_ID,'triad_role':'receptionist',
                'choices':[{'message':{'content':'WREN-361'},'finish_reason':'stop'}]}).encode())
        with tempfile.TemporaryDirectory() as tmp:
            model=LocalModelClient(Path(tmp)/'chat.sqlite3')
            opener=Mock();opener.open.side_effect=attempt
            with patch('deepthort_local.client.local_opener',return_value=opener):
                self.assertEqual(model.chat_as('receptionist','front',original,256),'WREN-361')
            self.assertEqual(len(packets),2)
            self.assertIn(original,packets[1]['messages'][-1]['content'])
            self.assertEqual(packets[1]['max_tokens'],128)
            self.assertEqual([r['content'] for r in model.history('front')],[original,'WREN-361'])
            for code,count in [('empty_answer',2),('native_generation_error',2),('native_error',1),('context_limit',1)]:
                opener.open.reset_mock()
                opener.open.side_effect=lambda req,timeout: (_ for _ in ()).throw(
                    HTTPError(req.full_url,500,'fixture',{},io.BytesIO(json.dumps({'code':code}).encode())))
                with patch('deepthort_local.client.local_opener',return_value=opener):
                    with self.assertRaises(HTTPError):model.chat_as('receptionist','failed',original,256)
                self.assertEqual(opener.open.call_count,count)
                self.assertEqual(model.history('failed'),[])
            packets.clear()
            def generation_attempt(req,timeout):
                packets.append(json.loads(req.data))
                if len(packets)==1:
                    raise HTTPError(req.full_url,500,'fixture',{},io.BytesIO(b'{"code":"native_generation_error"}'))
                return io.BytesIO(json.dumps({'model':MODEL_ID,'triad_role':'receptionist','choices':[{'message':{'content':'WREN-361'},'finish_reason':'stop'}]}).encode())
            opener.open.side_effect=generation_attempt
            with patch('deepthort_local.client.local_opener',return_value=opener):
                self.assertEqual(model.chat_as('receptionist','front-native',original,256),'WREN-361')
            self.assertEqual(len(packets),2)
            self.assertIn(original,packets[1]['messages'][-1]['content'])
            self.assertEqual(packets[1]['max_tokens'],128)
            self.assertEqual([r['content'] for r in model.history('front-native')],[original,'WREN-361'])
            for role,prompt,codes,expected in (
                ('receptionist',original,('native_generation_error','empty_answer'),2),
                ('receptionist',original,('empty_answer','native_generation_error'),2),
                ('receptionist','Another receptionist message',('native_generation_error',),1),
                ('janus',original,('native_generation_error',),1),
            ):
                attempts=[]
                def reject(req,timeout):
                    code=codes[min(len(attempts),len(codes)-1)]
                    attempts.append(code)
                    raise HTTPError(req.full_url,500,'fixture',{},io.BytesIO(json.dumps({'code':code}).encode()))
                opener.open.side_effect=reject
                with patch('deepthort_local.client.local_opener',return_value=opener):
                    with self.assertRaises(HTTPError):
                        model.chat_as(role,'mixed-failure',prompt,256)
                self.assertEqual(len(attempts),expected)
                self.assertEqual(model.history('mixed-failure'),[])


    def test_native_response_watchdog_aborts_stalled_worker(self):
        import threading
        from deepthort_local.unattended_work import supervised_response
        from deepthort_local.triad_errors import WorkerFailure
        released=threading.Event()
        class Child:
            def __call__(self):return not released.is_set()
            def activity(self):return (0,0,0)
            def abort(self):released.set()
        class Stalled:
            def __init__(self,alive):pass
            def check(self,label):raise TimeoutError('fixture stall')
        def call():
            released.wait(2)
            return 'late response'
        with self.assertRaisesRegex(WorkerFailure,'worker_exit'):
            supervised_response(call,Child(),poll=.01,watch_factory=Stalled)
        self.assertTrue(released.is_set())
        self.assertEqual(supervised_response(lambda:'completed',lambda:True),'completed')

    def test_ambiguous_native_response_waits_for_confirmed_cleanup(self):
        from unittest.mock import patch
        from deepthort_local.unattended_work import supervised_response
        from deepthort_local.triad_errors import WorkerFailure
        events=[]
        class Child:
            def __call__(self):return True
            def activity(self):return (0,0,0)
            def abort(self):
                events.append('abort')
                if events.count('abort')==1:raise RuntimeError('cleanup unconfirmed')
                events.append('confirmed')
        def ambiguous():
            events.append('call')
            raise ConnectionResetError('fixture')
        with patch('deepthort_local.unattended_work.time.sleep',side_effect=lambda seconds:events.append(seconds)):
            with self.assertRaisesRegex(WorkerFailure,'worker_exit'):
                supervised_response(ambiguous,Child(),poll=.01)
        self.assertEqual(events,['call','abort',30,'abort','confirmed'])
        events.clear()
        def explicit():raise WorkerFailure('memory_pressure')
        with self.assertRaisesRegex(WorkerFailure,'memory_pressure'):
            supervised_response(explicit,Child(),poll=.01)
        self.assertEqual(events,[])

    def test_native_receiver_drained_before_recovery_returns(self):
        import threading
        from deepthort_local.unattended_work import supervised_response
        from deepthort_local.triad_errors import WorkerFailure
        stopped=threading.Event();drained=threading.Event()
        class Child:
            def __call__(self):return not stopped.is_set()
            def activity(self):return (0,0,0)
            def abort(self):stopped.set()
        class Stalled:
            def __init__(self,alive):pass
            def check(self,label):raise TimeoutError('fixture')
        def call():
            stopped.wait(2)
            drained.set()
            raise ConnectionResetError()
        with self.assertRaisesRegex(WorkerFailure,'worker_exit'):
            supervised_response(call,Child(),poll=.01,watch_factory=Stalled)
        self.assertTrue(drained.is_set())

    def test_ten_hour_plan_and_large_manifest_roundtrip(self):
        request,plan=scenario()
        request['prompt']='/video Produce a 10-hour narrated documentary'
        self.assertEqual(requested_seconds(request['prompt']),36000)
        self.assertEqual(requested_seconds('Create a ten hour video'),36000)
        plan['binding']=binding(request)
        plan['outline']['target_seconds']=36000
        row=plan['scripts'][0]
        plan['outline']['scenes']=[{'title':str(i),'intent':'Continue documentary'} for i in range(800)]
        plan['scripts']=[{**row,'scene':i+1,'narration':'A continuing narrated section. '*20} for i in range(800)]
        outline(plan['outline'])
        with tempfile.TemporaryDirectory() as tmp:
            path=save_plan(tmp,request,plan)
            self.assertGreater(path.stat().st_size,65536)
            self.assertEqual(load_plan(path,request),plan)
        self.assertEqual(stamp(36000000),'10:00:00,000')

    def test_actual_paged_planning_keeps_target_and_context(self):
        import json
        request,template=scenario()
        request['prompt']='/video Produce a 6-minute narrated documentary'
        calls=[];reviews=[]
        class Council:
            def _run(self,client,**kw):
                calls.append(kw['prompt'])
                if kw['role']=='JANUS_VIDEO_OUTLINE':
                    if 'Continue the same long-form' in kw['prompt']:
                        return json.dumps({'scenes':[{'title':'Page two '+str(i),'intent':'Continue'} for i in range(2)]})
                    return json.dumps({**template['outline'],'target_seconds':360,'scenes':[{'title':'Page one '+str(i),'intent':'Start'} for i in range(6)]})
                return json.dumps({k:v for k,v in template['scripts'][0].items() if k!='scene'})
        def review(value,focus):
            reviews.append(focus);return {'accepted':True}
        result=create_plan(None,Council(),request,review=review)
        self.assertEqual(result['outline']['target_seconds'],360)
        self.assertEqual(len(result['scripts']),8)
        self.assertEqual(len(calls),10)
        self.assertEqual(len(reviews),10)
        self.assertTrue(all(len(p)<=7500 for p in calls))

    def test_paged_plan_resumes_accepted_pages_and_scripts_after_reopen(self):
        import json,sqlite3
        from contextlib import closing
        from unittest.mock import Mock
        request,template=scenario()
        request['prompt']='/video Produce a 6-minute narrated documentary'
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);calls=[];reviews=[];stop=[False]
            class Council:
                def __init__(self):self.db_path=root/'council.sqlite3'
                def _run(self,client,**kw):
                    calls.append(kw['prompt'])
                    if kw['role']=='JANUS_VIDEO_OUTLINE':
                        if 'Continue the same long-form' in kw['prompt']:
                            return json.dumps({'scenes':[{'title':'Page two '+str(i),'intent':'Continue'} for i in range(2)]})
                        return json.dumps({**template['outline'],'target_seconds':360,
                            'scenes':[{'title':'Page one '+str(i),'intent':'Start'} for i in range(6)]})
                    return json.dumps({k:v for k,v in template['scripts'][0].items() if k!='scene'})
            def review(value,focus):
                reviews.append(focus)
                if focus=='Video scene 2 narration and imagery':stop[0]=True
                return {'accepted':True,'evidence_sha':'a'*64}
            with self.assertRaisesRegex(ValueError,'cancelled'):
                create_plan(None,Council(),request,review=review,cancelled=lambda:stop[0])
            self.assertEqual(len(calls),4);self.assertEqual(len(reviews),4)
            saved_reviews=list(reviews)
            stop[0]=False
            def finish_review(value,focus):
                reviews.append(focus);return {'accepted':True,'evidence_sha':'b'*64}
            stages=[]
            result=create_plan(None,Council(),request,review=finish_review,stage=stages.append)
            self.assertEqual(len(calls),10);self.assertEqual(len(reviews),10)
            self.assertEqual(reviews[:4],saved_reviews)
            self.assertEqual(len(set(reviews)),10)
            self.assertEqual(len([s for s in stages if s.startswith('Reuse accepted ')]),4)
            self.assertEqual(result['outline']['target_seconds'],360)
            self.assertEqual(len(result['scripts']),8)
            self.assertEqual(load_plan(save_plan(root/'plans',request,result),request),result)
            no_review=Mock(side_effect=AssertionError('Accepted review repeated'))
            self.assertEqual(create_plan(None,Council(),request,review=no_review),result)
            no_review.assert_not_called();self.assertEqual(len(calls),10)
            progress=root/'video-planning-progress'/f"request-{request['id']}.sqlite3"
            with closing(sqlite3.connect(progress)) as db,db:
                db.execute("UPDATE accepted_video_stage_v1 SET body_sha='invalid'")
            with self.assertRaisesRegex(ValueError,'evidence changed'):
                create_plan(None,Council(),request,review=no_review)

    def test_rejected_video_stage_corrects_without_repeating_accepted_work(self):
        import json
        from deepthort_local.specification_guard import SpecificationRejected
        request,template=scenario()
        request['prompt']='/video Produce a 6-minute narrated documentary'
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);calls=[];reviews=[]
            class Council:
                db_path=root/'council.sqlite3'
                def _run(self,client,**kw):
                    prompt=kw['prompt'];calls.append((kw['evidence_sha'],prompt))
                    if kw['role']=='JANUS_VIDEO_OUTLINE':
                        if 'Continue the same long-form' in prompt:
                            if 'CORRECT THE PREVIOUS' not in prompt:return '{"scenes":[]}'
                            return json.dumps({'scenes':[{'title':'Later '+str(i),'intent':'Continue'} for i in range(2)]})
                        return json.dumps({**template['outline'],'target_seconds':360,
                            'scenes':[{'title':'Start '+str(i),'intent':'Start'} for i in range(6)]})
                    return json.dumps({k:v for k,v in template['scripts'][0].items() if k!='scene'})
            def review(value,focus):
                reviews.append(focus)
                if focus=='Video scene 1 narration and imagery' and reviews.count(focus)==1:
                    raise SpecificationRejected('Use the original scene intent')
                return {'accepted':True}
            result=create_plan(None,Council(),request,review=review)
            self.assertEqual(len(result['scripts']),8)
            self.assertEqual(len(calls),12);self.assertEqual(len(set(k for k,_ in calls)),12)
            self.assertEqual(reviews.count('Video production outline'),1)
            self.assertEqual(reviews.count('Video scene 1 narration and imagery'),2)
            self.assertTrue(any('Incomplete long-video storyboard page' in q for _,q in calls))
            self.assertTrue(any('Use the original scene intent' in q for _,q in calls))
            self.assertEqual(create_plan(None,Council(),request,review=lambda *a:self.fail('Repeated accepted review')),result)
            self.assertEqual(len(calls),12)

    def test_stalled_video_stage_retains_correction_identity_across_retry(self):
        import json
        from deepthort_local.video_planning import CORRECTIONS_PER_STAGE
        request,template=scenario()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);calls=[];bad=[True]
            class Council:
                db_path=root/'council.sqlite3'
                def _run(self,client,**kw):
                    calls.append((kw['role'],kw['evidence_sha'],kw['prompt']))
                    if kw['role']=='JANUS_VIDEO_OUTLINE':return json.dumps(template['outline'])
                    if bad[0]:return 'not JSON'
                    return json.dumps({k:v for k,v in template['scripts'][0].items() if k!='scene'})
            reviews=[]
            def review(value,focus):reviews.append(focus);return {'accepted':True}
            with self.assertRaisesRegex(ValueError,'accepted work retained'):
                create_plan(None,Council(),request,review=review)
            self.assertEqual(len(calls),CORRECTIONS_PER_STAGE+2)
            self.assertEqual(reviews,['Video production outline'])
            old={key for _,key,_ in calls}
            bad[0]=False
            result=create_plan(None,Council(),request,review=review)
            self.assertEqual(len(result['scripts']),3)
            self.assertTrue(all(key not in old for _,key,_ in calls[CORRECTIONS_PER_STAGE+2:]))
            self.assertEqual(reviews.count('Video production outline'),1)
            self.assertTrue('CORRECT THE PREVIOUS' in calls[CORRECTIONS_PER_STAGE+2][2])

    def test_duration_report_does_not_certify_short_long_form_output(self):
        from deepthort_local.video_production import duration_report
        result=duration_report(36000,28800,label='Narration duration')
        self.assertIn('7200.000s short of target',result)
        self.assertIn('80.00% of target',result)
        self.assertIn('30.000s over target',duration_report(36000,36030,label='Rendered duration'))
        self.assertIn('matches target at reported measurement precision',duration_report(36000,36000,label='Rendered duration'))
        self.assertIn('Less than 0.001s short',duration_report(36000,35999.9999,label='Rendered duration'))
        for invalid in (0,-1,float('nan'),float('inf'),True):
            with self.assertRaises(ValueError):
                duration_report(36000,invalid,label='Rendered duration')
        with self.assertRaises(ValueError):
            duration_report(True,36000,label='Rendered duration')

    def test_concat_absolute_boundaries_do_not_accumulate_rounding(self):
        from decimal import Decimal
        rows=[{'scene':i+1,'start_frame':i,'end_frame':i+1} for i in range(864)]
        manifest=concat_manifest(rows)
        durations=[Decimal(line.split()[1]) for line in manifest.splitlines() if line.startswith('duration ')]
        self.assertEqual(len(durations),864)
        self.assertEqual(sum(durations),Decimal(36))
        self.assertEqual(manifest.splitlines()[0],"file 'scene-01/clip.mp4'")
        with self.assertRaises(ValueError):
            concat_manifest([{'scene':1,'start_frame':1,'end_frame':2}])

    def test_streamed_media_hash_not_small_file_cap(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'clip.mp4';path.write_bytes(b'fixture')
            with self.assertRaises(ValueError):file_hash(path,1)
            self.assertEqual(file_hash(path,None),file_hash(path))

if __name__=='__main__':unittest.main()
