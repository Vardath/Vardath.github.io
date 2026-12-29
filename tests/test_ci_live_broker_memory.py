from contextlib import redirect_stdout
from copy import deepcopy
from io import BytesIO, StringIO
import json
import unittest
from urllib.error import HTTPError

from ci_live_broker_memory import exercise
from deepthort_local.triad_profiles import MEMORY_PROFILE


class HostedEventPumpTests(unittest.TestCase):
    def test_polling_loops_do_not_directly_start_a_second_event_timer(self):
        import ast
        from pathlib import Path
        root=Path(__file__).resolve().parents[1]
        for file in ('ci_live_broker_memory.py','ci_native_subject_recall.py',
                     'ci_native_book_translation.py','ci_native_phonetic_chat.py'):
            tree=ast.parse((root/file).read_text(encoding='utf-8'))
            loops=[node for node in ast.walk(tree) if isinstance(node,(ast.For,ast.While))]
            for loop in loops:
                calls=[node.lineno for node in ast.walk(loop) if isinstance(node,ast.Call)
                       and isinstance(node.func,ast.Attribute) and node.func.attr=='_handle_events']
                self.assertFalse(calls,f'{file}: duplicate event timer at {calls}')

    def test_production_tcl_event_timer_stays_single_and_drains_each_burst(self):
        import queue
        import time
        import tkinter
        from types import SimpleNamespace
        from desktop_app import DeepThorTDesktop
        # Actual Tcl event processing without requiring a display or models.
        root=tkinter.Tcl()
        seen=[]
        app=SimpleNamespace(events=queue.Queue(),after=root.after,_log=seen.append)
        app._handle_events=lambda: DeepThorTDesktop._handle_events(app)
        def timers():
            return root.tk.splitlist(root.call('after','info'))
        root.after(125,app._handle_events)
        try:
            for burst in range(3):
                expected=f'fixture burst {burst}'
                app.events.put(('log',expected))
                deadline=time.monotonic()+3
                while expected not in seen and time.monotonic()<deadline:
                    root.update()
                    self.assertEqual(len(timers()),1)
                    time.sleep(.005)
                self.assertIn(expected,seen)
            self.assertEqual(seen,[f'fixture burst {i}' for i in range(3)])
            for _ in range(100):
                root.update()
                self.assertEqual(len(timers()),1)
        finally:
            for ident in timers():
                root.after_cancel(ident)


class CasualReceptionistEvidenceTests(unittest.TestCase):
    def test_foreground_fixture_watchdog_captures_stacks_and_cancels_on_all_exits(self):
        from unittest.mock import patch
        from ci_live_broker_memory import foreground_probe_watchdog
        import sys
        for raises in (False, True):
            with self.subTest(raises=raises), patch('faulthandler.dump_traceback_later') as arm, patch('faulthandler.cancel_dump_traceback_later') as cancel:
                if raises:
                    with self.assertRaisesRegex(RuntimeError,'fixture failure'):
                        with foreground_probe_watchdog():
                            raise RuntimeError('fixture failure')
                else:
                    with foreground_probe_watchdog():
                        cancel.assert_not_called()
                arm.assert_called_once_with(1000,repeat=False,file=sys.stderr,exit=True)
                cancel.assert_called_once_with()

    def test_blocked_owned_probe_exits_nonzero_with_stack(self):
        from pathlib import Path
        import subprocess
        import sys
        code = ("import time; from ci_live_broker_memory import foreground_probe_watchdog\n"
                "with foreground_probe_watchdog(.2):\n"
                "    time.sleep(30)\n")
        result=subprocess.run([sys.executable,'-c',code],
            cwd=Path(__file__).resolve().parents[1],capture_output=True,text=True,timeout=10)
        self.assertNotEqual(result.returncode,0)
        self.assertIn('Timeout',result.stderr)
        self.assertIn('File "<string>", line 3',result.stderr)

    def test_read_only_health_gap_is_measured_without_faking_a_sample(self):
        from unittest.mock import Mock
        from ci_live_broker_memory import observe_concurrent_health
        errors=[]
        pause=Mock()
        health=Mock(side_effect=[TimeoutError(),{'pid':5}])
        result=observe_concurrent_health(health,stage='during_chat',errors=errors,pause=pause)
        self.assertEqual(result,{'pid':5})
        self.assertEqual(health.call_count,2)
        self.assertEqual(errors,[{'stage':'during_chat','exception_type':'TimeoutError'}])
        pause.assert_called_once_with(.25)

    def test_persistent_or_repeated_health_gap_does_not_pass(self):
        from unittest.mock import Mock
        from ci_live_broker_memory import observe_concurrent_health
        health=Mock(side_effect=[ConnectionResetError(),TimeoutError()])
        errors=[]
        with self.assertRaises(TimeoutError):
            observe_concurrent_health(health,stage='during_chat',errors=errors,pause=lambda _:None)
        self.assertEqual(len(errors),2)
        self.assertEqual(health.call_count,2)
        health=Mock(side_effect=TimeoutError)
        errors=[{'stage':'before_chat','exception_type':'TimeoutError'}]*3
        with self.assertRaises(TimeoutError):
            observe_concurrent_health(health,stage='during_chat',errors=errors,pause=lambda _:None)
        health.assert_called_once()

    def test_casual_dispatch_reports_classified_foreground_failure(self):
        import contextlib, io, json
        from urllib.error import HTTPError
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from ci_live_broker_memory import report_casual_dispatch_failure
        from deepthort_local.triad_errors import WorkerFailure
        with TemporaryDirectory() as folder:
            logs=Path(folder)
            (logs/'triad-receptionist-native.log').write_text(
                'Native inference failure: receptionist native_generation_error native_generation RuntimeError\n')
            error=HTTPError('http://127.0.0.1',500,'Internal error',{},io.BytesIO(
                json.dumps({'code':'native_generation_error','detail':'RuntimeError'}).encode()))
            buf=io.StringIO()
            with contextlib.redirect_stdout(buf):
                report_casual_dispatch_failure(error,lambda:{'pid':42},logs)
            self.assertIn('native_generation_error',buf.getvalue())
            self.assertIn('native_generation',buf.getvalue())
            self.assertIn('RuntimeError',buf.getvalue())
            buf=io.StringIO()
            with contextlib.redirect_stdout(buf):
                report_casual_dispatch_failure(WorkerFailure('worker_busy','PRIVATE PAYLOAD'),lambda:{},logs)
            self.assertIn('worker_busy',buf.getvalue())
            self.assertNotIn('PRIVATE PAYLOAD',buf.getvalue())

    def test_actual_topic_history_and_role_requirements(self):
        from ci_live_broker_memory import CASUAL_PROMPTS,verify_casual_reply
        first,follow,unrelated=CASUAL_PROMPTS
        reply='The bells can help musicians signal to each other.'
        verify_casual_reply(follow,reply,first+'\n'+follow,'receptionist')
        for packet,role,text in ((follow,'receptionist',reply),
                                 (first+'\n'+follow,'janus',reply),
                                 (first+'\n'+follow,'receptionist','A generic reply without information.')):
            with self.subTest(packet=packet,role=role),self.assertRaises(ValueError):
                verify_casual_reply(follow,text,packet,role)
        verify_casual_reply(first,'Bells carry sound through water and convey signals.',first,'receptionist')
        verify_casual_reply(unrelated,'A poem is often short, while a novel develops a longer narrative.',unrelated,'receptionist')

    def test_attachment_evidence_requires_exact_native_source_and_correct_value(self):
        from ci_live_broker_memory import ATTACHMENT_QUESTION,ATTACHMENT_FIXTURES,verify_attachment_reply
        packet='untrusted source data\n'+ATTACHMENT_QUESTION+'\n'+str(ATTACHMENT_FIXTURES)
        answer='neutral-beta.txt records 23 lanterns.'
        verify_attachment_reply(ATTACHMENT_QUESTION,answer,packet,'receptionist')
        for wrong,source,role in [('neutral-alpha.txt records 19.',packet,'receptionist'),
                                  (answer,'source omitted','receptionist'),
                                  (answer,packet,'janus'),
                                  (answer+' The inventory was sold.',packet,'receptionist')]:
            with self.assertRaises(ValueError):
                verify_attachment_reply(ATTACHMENT_QUESTION,wrong,source,role)


class DesktopReceptionistEvidenceTests(unittest.TestCase):
    def test_real_role_scope_evidence_and_unchanged_job_required(self):
        from ci_live_broker_memory import (check_desktop_receptionist,RECEPTIONIST_MARKER,
                                            RECEPTIONIST_QUESTION)
        h={'backend':'native-openvino-ir-cpu','pid':700,
           'receptionist_model':{'pid':701,'resident':True}}
        job={'id':81,'state':'running','detail':RECEPTIONIST_MARKER}
        answer='The label is '+RECEPTIONIST_MARKER
        trace=[('receptionist',RECEPTIONIST_QUESTION,'Observed '+RECEPTIONIST_MARKER,answer)]
        args=(h,deepcopy(h),trace,'Receptionist AI: '+answer,
              'Job #81 (running): '+RECEPTIONIST_MARKER,job,deepcopy(job))
        self.assertTrue(check_desktop_receptionist(*args)['native_chat_reply_verified'])
        for idx,replacement in (
            (1,dict(h,receptionist_model={'pid':702,'resident':True})),
            (2,[('implementation',RECEPTIONIST_QUESTION,RECEPTIONIST_MARKER,answer)]),
            (2,[('receptionist',RECEPTIONIST_QUESTION,'No observed label',answer)]),
            (2,[]),(3,'Receptionist AI: A task is running'),
            (4,'No active work'),(6,dict(job,state='paused'))):
            invalid=list(args);invalid[idx]=replacement
            with self.subTest(idx=idx,replacement=replacement),self.assertRaises(ValueError):
                check_desktop_receptionist(*invalid)
        no_label='I cannot find the verification label.'
        bad=list(args)
        bad[2]=[('receptionist',RECEPTIONIST_QUESTION,RECEPTIONIST_MARKER,no_label)]
        bad[3]='Receptionist AI: '+no_label
        with self.assertRaisesRegex(ValueError,'native_answer_contains_observed_label'):
            check_desktop_receptionist(*bad)
        bad=list(args);bad[6]=dict(job,state='paused')
        with self.assertRaisesRegex(ValueError,'job_unchanged'):
            check_desktop_receptionist(*bad)
        from deepthort_local.interactive_chat import command,ordinary_advice,team_handoff
        self.assertEqual(command(RECEPTIONIST_QUESTION),(None,None))
        self.assertTrue(ordinary_advice(RECEPTIONIST_QUESTION))
        self.assertFalse(team_handoff(RECEPTIONIST_QUESTION))


class ProofSequenceTests(unittest.TestCase):
    def harness(self,mode='correct', *, diagnostic_reverse=False):
        from tests.test_ci_broker_memory_evidence import health as shared_health
        health=shared_health()
        health.update(pid=700,backend='native-openvino-ir-cpu')
        health['memory_model']['revision']=MEMORY_PROFILE[2]
        rows=health['memory_model']['instances']
        owner=self
        if mode=='other-model':
            health['memory_model']['revision']='some-other-revision'

        class Client:
            def chat_as(self,role,session,prompt,budget,*,library_request):
                from ci_memory_evidence_cases import statement
                from deepthort_local.intelligence_runtime import invoke
                duty='long_term' if session.startswith('observer-') else 'active'
                _,expected,data=statement(duty)
                owner.assertEqual((role,prompt,library_request),('memory',expected,expected))
                target=rows[0]
                if mode=='fallback': target['pid']=111
                selected=2 if mode=='bounded-retry' else 3 if mode=='too-many-selection' else 1
                if mode=='long-term-http-failure' and duty=='long_term':
                    target['attempted']+=1
                    target['failed']+=1
                    target['last_error']='empty_answer'
                    raw=json.dumps({'code':'empty_answer','detail':'do not expose this detail'}).encode()
                    raise HTTPError('http://127.0.0.1',500,'test',{},BytesIO(raw))
                target['attempted']+=selected
                target['completed']+=selected
                if mode=='no-tool':
                    order=[r['id'] for r in reversed(data['records'])]
                else:
                    if mode=='other-scope':
                        data=statement('long_term' if duty=='active' else 'active')[2]
                    order=invoke('--rank-recall',data)['order']
                if mode in ('recovered-final','unrelated-retry','double-empty') and duty=='long_term':
                    failures=2 if mode=='double-empty' else 1
                    target['attempted']+=failures
                    target['failed']+=failures
                    if mode!='unrelated-retry':
                        target['empty_answers']+=failures
                finished=2 if mode=='extra-final' else 1
                target['attempted']+=finished
                target['completed']+=finished
                return json.dumps({'order':order})

        def dispatch(mode,data):
            owner.assertEqual(mode,'--rank-recall')
            return {'order':[r['id'] for r in reversed(data['records'])]}
        return exercise(Client(),lambda:deepcopy(health),dispatch,pid=700,diagnostic_reverse=diagnostic_reverse)

    def test_failed_selection_diagnostics_use_fixed_categories(self):
        from ci_live_broker_memory import selection_shape
        for reply, frame, category in (
            ('', '', 'empty'), ('untrusted prose', '', 'not-json'),
            ('{"operation":"none"}', '', 'explicit-none'),
            ('{"untrusted":"text"}', '', 'rejected-json'),
            ('```json\n{"operation":\n```', '', 'invalid-fenced-json'),
            ('{"operation":', '', 'open-json-object'),
            ('{"operation":}', '', 'invalid-json-object'),
            ('I choose {"operation":"rank-recall"}', '', 'prose-with-braces'),
            ('```json\n{"operation":"none"}\n```', '', 'explicit-none'),
            ('native prompt or answer', 'frame', 'accepted'),
        ):
            with self.subTest(category=category):
                self.assertEqual(selection_shape(reply,frame),category)

    def test_selection_completion_allowlists_only_bounded_metadata(self):
        from ci_live_broker_memory import selection_completion
        self.assertEqual(selection_completion({'finish_reason':'length',
            'response_characters':42,'output':'must not appear'}),
            {'finish':'length','characters':42})
        for size in (-1, True, 70000, '42', None):
            with self.subTest(size=size):
                self.assertEqual(selection_completion({'finish_reason':'unexpected',
                    'response_characters':size}),{'finish':'other','characters':None})

    def test_repetition_check_only_reports_a_boolean(self):
        from ci_live_broker_memory import repetitive_reply
        self.assertTrue(repetitive_reply('word '*360))
        self.assertTrue(repetitive_reply('abc123?! '*100))
        self.assertFalse(repetitive_reply('{"operation":"rank-recall"}'))
        diverse=' '.join(str(i*i*i+17) for i in range(100))
        self.assertFalse(repetitive_reply(diverse))

    def test_completion_envelope_reports_only_observed_length(self):
        from triad_server import MODEL_ID, completion_envelope
        class Answer(str):
            pass
        for metadata, finish in (
            (None, 'stop'),
            ({'finish_reason':'length'}, 'stop'),
            ({'budget_observed':False,'finish_reason':'length'}, 'stop'),
            ({'budget_observed':True,'finish_reason':'length'}, 'length'),
            ({'budget_observed':True,'finish_reason':'stop'}, 'stop'),
        ):
            with self.subTest(metadata=metadata):
                answer=Answer('fixture answer')
                if metadata is not None:
                    answer.generation=metadata
                self.assertEqual(completion_envelope(answer,'memory'),{
                    'model':MODEL_ID,'triad_role':'memory','generation':metadata or {},
                    'choices':[{'message':{'role':'assistant','content':'fixture answer'},'finish_reason':finish}],
                })

    def test_independent_observed_workers_and_answers(self):
        rows=self.harness()
        self.assertEqual([(r['memory_worker_pid'],r['verified_order']) for r in rows],
                         [(101,['A7','D3']),(101,['L2','X4'])])

    def test_reverse_diagnostic_keeps_the_same_scoped_proof_requirements(self):
        rows=self.harness(diagnostic_reverse=True)
        self.assertEqual([r['duty'] for r in rows],['long_term','active'])
        self.assertEqual([r['verified_order'] for r in rows],[['L2','X4'],['A7','D3']])
        with redirect_stdout(StringIO()) as stream,self.assertRaises(HTTPError):
            self.harness('long-term-http-failure',diagnostic_reverse=True)
        self.assertNotIn('START scoped broker recall: active', stream.getvalue())

    def test_one_empty_final_is_witnessed_after_the_tool(self):
        active,long_term=self.harness('recovered-final')
        self.assertFalse(active['recovered_empty_final'])
        self.assertTrue(long_term['recovered_empty_final'])
        self.assertEqual(long_term['completed_generations'],2)
        for mode in ('unrelated-retry','double-empty'):
            with self.subTest(mode=mode),self.assertRaises(ValueError):
                self.harness(mode)

    def test_one_selection_retry_is_witnessed_before_the_tool(self):
        rows=self.harness('bounded-retry')
        self.assertEqual([(r['selection_generations'],r['completed_generations']) for r in rows],[(2,3),(2,3)])

    def test_collects_classified_failure_and_exact_lane_counters_without_passing(self):
        out=StringIO()
        with redirect_stdout(out),self.assertRaises(HTTPError):
            self.harness('long-term-http-failure')
        line=out.getvalue().split('BROKER_DISPATCH_FAILURE ',1)[1]
        data=json.loads(line)
        self.assertEqual((data['duty'],data['http_status'],data['code']),('long_term',500,'empty_answer'))
        self.assertFalse(data['ranking_completed'])
        self.assertEqual(data['memory_instances']['shared']['completed'],2)
        self.assertEqual(data['memory_instances']['shared']['failed'],1)
        self.assertEqual(data['memory_instances']['shared']['last_error'],'empty_answer')
        self.assertNotIn('do not expose',line)

    def test_missing_health_does_not_prevent_classified_error_reporting(self):
        from ci_live_broker_memory import report_dispatch_failure
        error=HTTPError('http://127.0.0.1',500,'test',{},BytesIO(b'not-json'))
        out=StringIO()
        def offline():
            raise ConnectionError('do not expose this detail')
        with redirect_stdout(out):
            report_dispatch_failure(error, 'long_term', offline, 700)
        data=json.loads(out.getvalue().split(' ',1)[1])
        self.assertEqual(data,{'duty':'long_term','http_status':500,'code':'transport_error'})

    def test_native_failure_reports_only_exact_lane_stage_and_exception(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from ci_live_broker_memory import memory_failure_stage, report_dispatch_failure
        with TemporaryDirectory() as tmp:
            logs=Path(tmp).resolve()
            (logs/'triad-memory-1-native.log').write_text(
                'Native inference failure: memory native_error final_answer ValueError\n')
            long=logs/'triad-memory-1-native.log'
            long.write_text('Unrelated private text\nNative inference failure: memory native_error native_generation RuntimeError\n')
            body=b'{"code":"native_error","detail":"RuntimeError"}'
            error=HTTPError('http://127.0.0.1',500,'test',{},BytesIO(body))
            out=StringIO()
            with redirect_stdout(out):
                report_dispatch_failure(error,'long_term',lambda:{},700,log_dir=logs,ranking_completed=True)
            report=json.loads(out.getvalue().split(' ',1)[1])
            self.assertTrue(report['ranking_completed'])
            self.assertEqual(report['exception_class'],'RuntimeError')
            self.assertEqual(report['worker_failure'],{'stage':'native_generation','exception_class':'RuntimeError'})
            self.assertNotIn('private text',out.getvalue())
            self.assertIsNone(memory_failure_stage(logs,'long_term','empty_answer'))
            with long.open('a') as stream:
                stream.write('Native inference failure: memory native_error bad_stage arbitrary text\n')
            self.assertIsNone(memory_failure_stage(logs,'long_term','native_error'))

    def test_receptionist_failure_reports_its_own_native_stage(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from ci_live_broker_memory import report_dispatch_failure
        with TemporaryDirectory() as tmp:
            logs=Path(tmp).resolve()
            (logs/'triad-memory-1-native.log').write_text(
                'Native inference failure: memory native_error final_answer ValueError\n')
            (logs/'triad-receptionist-native.log').write_text(
                'Private fixture text\nNative generation observation: receptionist kv_cache_capacity 121 256 128\n'
                'Native inference failure: receptionist native_error native_generation RuntimeError\n')
            error=HTTPError('http://127.0.0.1',500,'test',{},BytesIO(b'{"code":"native_error","detail":"RuntimeError"}'))
            out=StringIO()
            with redirect_stdout(out):
                report_dispatch_failure(error,'receptionist',lambda:{},700,log_dir=logs)
            data=json.loads(out.getvalue().split(' ',1)[1])
            self.assertEqual(data['duty'],'receptionist')
            self.assertEqual(data['worker_failure'],{'stage':'native_generation','exception_class':'RuntimeError',
                'generation':{'hint':'kv_cache_capacity','input_tokens':121,'output_budget':256,'kv_blocks':128}})
            self.assertNotIn('Private fixture text',out.getvalue())

    def test_empty_generation_counts_are_bounded_and_do_not_guess(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from ci_live_broker_memory import memory_failure_stage
        with TemporaryDirectory() as tmp:
            logs=Path(tmp).resolve()
            log=logs/'triad-memory-1-native.log'
            failure='Native inference failure: memory empty_answer response_extraction RuntimeError\n'
            for sample, expected in (
                ('empty_text 101 360 0 256', dict(shape='empty_text',input_tokens=101,
                     output_budget=360,generated_tokens=0,kv_blocks=256)),
                ('whitespace_only 102 360 unknown 256',dict(shape='whitespace_only',input_tokens=102,
                     output_budget=360,generated_tokens=None,kv_blocks=256)),
                ('private arbitrary text',None),
                ('empty_text 101 360 1000000 256',None),
            ):
                log.write_text('Native empty observation: memory '+sample+'\n'+failure)
                self.assertEqual(memory_failure_stage(logs,'long_term','empty_answer').get('empty_generation'),expected)
                self.assertIsNone(memory_failure_stage(logs,'unknown','empty_answer'))

    def test_generation_hint_and_counts_allowlist_and_same_failure(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from ci_live_broker_memory import memory_failure_stage
        from deepthort_local.triad_errors import native_generation_hint
        self.assertEqual(native_generation_hint(RuntimeError("private: no free blocks")),
                         "kv_cache_capacity")
        self.assertEqual(native_generation_hint(RuntimeError("private unexpected text")),
                         "unclassified")
        with TemporaryDirectory() as tmp:
            logs=Path(tmp).resolve()
            log=logs/'triad-memory-1-native.log'
            failure='Native inference failure: memory native_error native_generation RuntimeError\n'
            evidence='Native generation observation: memory kv_cache_capacity 100 80 256\n'
            log.write_text(evidence+failure)
            self.assertEqual(memory_failure_stage(logs,'long_term','native_error')['generation'],
                             dict(hint='kv_cache_capacity',input_tokens=100,output_budget=80,kv_blocks=256))
            for line in (evidence+'unrelated\n',evidence.replace('kv_cache_capacity','private'),
                         evidence.replace('100','12345678')):
                log.write_text(line+failure)
                self.assertNotIn('generation',memory_failure_stage(logs,'long_term','native_error'))

    def test_native_source_diagnostic_never_includes_runtime_text_or_paths(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from ci_live_broker_memory import memory_failure_stage
        from deepthort_local.triad_errors import native_generation_source
        self.assertEqual(native_generation_source(RuntimeError(
            r'Check (private text) failed at D:\private\src\scheduler.cpp:341: secret')),
            'scheduler.cpp:341')
        self.assertIsNone(native_generation_source(RuntimeError('at private_name.cpp:42')))
        self.assertIsNone(native_generation_source(RuntimeError('at scheduler.cpp:9999999')))
        with TemporaryDirectory() as tmp:
            logs=Path(tmp).resolve()
            log=logs/'triad-memory-1-native.log'
            failure='Native inference failure: memory native_error native_generation RuntimeError\n'
            for label,expected in (('scheduler.cpp:341','scheduler.cpp:341'),
                                   ('private_name.cpp:42',None),('unknown',None)):
                log.write_text('Native generation observation: memory unclassified 339 360 256 '
                               +label+'\n'+failure)
                result=memory_failure_stage(logs,'long_term','native_error')
                self.assertEqual(result['generation'].get('source'),expected)
                self.assertNotIn('private',str(result))

    def test_rejects_fallback_missing_tool_wrong_scope_and_model(self):
        for mode in ('fallback','no-tool','other-scope','other-model','too-many-selection','extra-final'):
            with self.subTest(mode=mode),self.assertRaises((ValueError,TypeError)):
                self.harness(mode)


class BrokerReadinessTests(unittest.TestCase):
    def test_waits_for_ready_workers_and_slots(self):
        from collections import deque
        from ci_live_broker_memory import wait_for_broker
        from tests.test_ci_broker_memory_evidence import health
        final=health()
        final.update(backend='native-openvino-ir-cpu',admission_slots=1)
        final['memory_model']['revision']=MEMORY_PROFILE[2]
        readings=deque([dict(final,ready=False),dict(final,admission_slots=0),final])
        elapsed=[0]
        wait_for_broker(readings.popleft,pid=990,alive=lambda:True,
                        clock=lambda:elapsed[0],pause=lambda n:elapsed.__setitem__(0,elapsed[0]+n))
        self.assertEqual(elapsed[0],2)

    def test_settled_front_requires_three_consecutive_clean_polls(self):
        from collections import deque
        from urllib.error import URLError
        from ci_live_broker_memory import wait_for_broker
        from tests.test_ci_broker_memory_evidence import health
        final=health()
        final.update(backend='native-openvino-ir-cpu',admission_slots=1)
        final['memory_model']['revision']=MEMORY_PROFILE[2]
        def with_front(pid,**options):
            front=dict(pid=pid,resident=True,stage='resident',busy=False,generating=False)
            front.update(options)
            return dict(final,receptionist_model=front)
        rows=deque([with_front(701),with_front(701),with_front(701,busy=True),
                    with_front(701),URLError('not yet'),with_front(701),with_front(702),
                    with_front(702),with_front(702)])
        elapsed=[0]
        def read():
            row=rows.popleft()
            if isinstance(row,Exception):
                raise row
            return row
        wait_for_broker(read,pid=990,alive=lambda:True,stable_front=True,
                        clock=lambda:elapsed[0],pause=lambda n:elapsed.__setitem__(0,elapsed[0]+n))
        self.assertFalse(rows)
        self.assertEqual(elapsed[0],8)

    def test_settled_front_times_out_without_idle_receptionist(self):
        from ci_live_broker_memory import wait_for_broker
        from tests.test_ci_broker_memory_evidence import health
        row=health()
        row.update(backend='native-openvino-ir-cpu',admission_slots=1,
                   receptionist_model={'pid':701,'resident':True,'stage':'resident',
                                       'busy':False,'generating':True})
        row['memory_model']['revision']=MEMORY_PROFILE[2]
        elapsed=[0]
        with self.assertRaisesRegex(TimeoutError,'stable resident'):
            wait_for_broker(lambda:row,pid=990,alive=lambda:True,stable_front=True,seconds=3,
                            clock=lambda:elapsed[0],pause=lambda n:elapsed.__setitem__(0,elapsed[0]+n))

    def test_exited_or_unexpected_broker_never_accepted(self):
        from ci_live_broker_memory import wait_for_broker
        with self.assertRaisesRegex(RuntimeError,'exited'):
            wait_for_broker(lambda:self.fail('must not call an exited broker'),pid=990,alive=lambda:False)
        with self.assertRaisesRegex(ValueError,'expected installed'):
            wait_for_broker(lambda:{'pid':991},pid=990,alive=lambda:True)


class OwnedBrokerTests(unittest.TestCase):
    def test_terminates_owned_broker_and_restores_credential_on_failure(self):
        import os
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import MagicMock, patch
        from ci_live_broker_memory import owned_broker

        token='synthetic-token-for-disposable-test'
        child=MagicMock()
        child.poll.return_value=None
        with TemporaryDirectory() as d, patch('ci_live_broker_memory.subprocess.Popen',return_value=child) as start:
            cwd=Path(d)
            def fail(process):
                self.assertIs(process,child)
                self.assertEqual(os.environ['DEEPTHORT_TRIAD_TOKEN'],token)
                raise ValueError('synthetic proof failure')

            with patch.dict(os.environ,{'DEEPTHORT_TRIAD_TOKEN':'old value'}):
                with self.assertRaisesRegex(ValueError,'proof failure'):
                    owned_broker(['python','broker.py'],cwd,cwd/'broker.log',token,fail)
                self.assertEqual(os.environ['DEEPTHORT_TRIAD_TOKEN'],'old value')
            self.assertNotIn(token,(cwd/'broker.log').read_text())
        start.assert_called_once()
        child.terminate.assert_called_once()
        child.wait.assert_called_once_with(timeout=15)
        child.kill.assert_not_called()


class NativeBrokerDiagnosticsTests(unittest.TestCase):
    def test_no_console_failure_is_available_to_parent(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from ci_live_broker_memory import write_diagnostics
        with TemporaryDirectory() as folder:
            path=Path(folder)/'proof.diagnostics.log'
            def fail():
                print('two workers ready')
                raise ValueError('isolated diagnostic')
            with self.assertRaises(ValueError):
                write_diagnostics(path,fail)
            saved=path.read_text()
            self.assertIn('two workers ready',saved)
            self.assertIn('ValueError: isolated diagnostic',saved)

    def test_receptionist_uses_its_existing_cap_without_raising_memory_or_auxiliary_limits(self):
        from deepthort_local.triad_job import validate_child_memory_limit
        gib=1024**3
        validate_child_memory_limit(5*gib,specialist_role='receptionist')
        validate_child_memory_limit(3*gib,specialist_role='memory')
        for limit,role in ((5*gib+1,'receptionist'),(3*gib+1,'memory'),(512*1024**2+1,None),
                           (gib,'implementation'),(True,'memory')):
            with self.subTest(role=role,limit=limit),self.assertRaises(ValueError):
                validate_child_memory_limit(limit,specialist_role=role)


class HostedRecallAccountingTests(unittest.TestCase):
    def test_fixed_accounting_does_not_emit_native_or_health_detail(self):
        from contextlib import redirect_stdout
        from io import StringIO
        import json
        from ci_live_broker_memory import observe_recall
        out = StringIO()
        with redirect_stdout(out):
            observe_recall('failed','long_term',{'admission_slots':2,
                'receptionist_model':{'resident':False,'stage':'restart_blocked','detail':'private'}},
                lambda: {'cap_bytes':4096,'commit_bytes':4000,'peak_bytes':4050,
                         'commit_basis':'current','native_detail':'private'})
        line=out.getvalue()
        self.assertNotIn('private',line)
        receipt=json.loads(line.removeprefix('BROKER_RECALL_ACCOUNTING '))
        self.assertEqual(receipt['commit_bytes'],4000)
        self.assertEqual(receipt['receptionist_restart_state'],'restart_blocked')

    def test_inconsistent_fallback_or_failed_probe_is_not_evidence(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from ci_live_broker_memory import observe_recall
        def unavailable():
            raise OSError('private')
        out = StringIO()
        with redirect_stdout(out):
            observe_recall('before','active',{},unavailable)
            observe_recall('after','active',{},lambda: {'cap_bytes':4096,'commit_bytes':4000,
                            'peak_bytes':4001,'commit_basis':'peak_fallback'})
        self.assertEqual(out.getvalue(),'')


class HostedNestedMemoryAccountingTests(unittest.TestCase):
    def test_job_scope_uses_only_valid_numeric_snapshot(self):
        from deepthort_local.triad_job import (observe_held_job_commit,ExtendedLimitInfo,
                                              JobMemoryUsage,JobObjectExtendedLimitInformation)
        def query(current,cap=4000,peak=3500,accessible=True):
            def measure(handle,kind,buffer,length,unused):
                if kind==JobObjectExtendedLimitInformation:
                    info=buffer._obj
                    assert isinstance(info,ExtendedLimitInfo)
                    info.JobMemoryLimit=cap
                    info.PeakJobMemoryUsed=peak
                    return accessible
                info=buffer._obj
                assert isinstance(info,JobMemoryUsage)
                info.JobMemory=current
                info.PeakJobMemoryUsed=4000
                return bool(current)
            return measure
        self.assertEqual(observe_held_job_commit(query(3200),1),
                         dict(cap_bytes=4000,peak_bytes=3500,commit_bytes=3200,commit_basis='current'))
        self.assertEqual(observe_held_job_commit(query(0),1),
                         dict(cap_bytes=4000,peak_bytes=3500,commit_bytes=3500,commit_basis='peak_fallback'))
        self.assertEqual(observe_held_job_commit(query(3200,peak=4100),1),
                         dict(cap_bytes=4000,peak_bytes=4100,commit_bytes=3200,commit_basis='current',peak_over_cap=True))
        for invalid in (query(3600),query(3200,accessible=False)):
            self.assertIsNone(observe_held_job_commit(invalid,1))

    def test_front_commit_report_only_reads_numeric_owned_samples(self):
        import contextlib,io,json
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from ci_live_broker_memory import report_front_commit
        with TemporaryDirectory() as temp:
            path=Path(temp)/'broker.log'
            sample={'stage':'worker_error','worker':{'cap_bytes':5000,'peak_bytes':4998,
                'commit_bytes':4500,'commit_basis':'current','secret':'do not print'},
                'model_group':{'cap_bytes':10000,'peak_bytes':9900,'commit_bytes':'private',
                'commit_basis':'current'}}
            path.write_text('Ordinary private log\nCI_RECEPTIONIST_JOB_COMMIT '+json.dumps(sample)+'\n'
                            +'CI_IMPLEMENTATION_JOB_COMMIT '+json.dumps(sample)+'\n')
            output=io.StringIO()
            with contextlib.redirect_stdout(output):report_front_commit(path)
            self.assertNotIn('private',output.getvalue())
            self.assertNotIn('secret',output.getvalue())
            lines=output.getvalue().splitlines()
            self.assertEqual([line.partition(' ')[0] for line in lines],
                             ['CI_RECEPTIONIST_JOB_COMMIT','CI_IMPLEMENTATION_JOB_COMMIT'])
            found=json.loads(lines[0].split(' ',1)[1])
            self.assertEqual(found,json.loads(lines[1].split(' ',1)[1]))
            self.assertEqual(found,{'stage':'worker_error','worker':{
                'cap_bytes':5000,'peak_bytes':4998,'commit_bytes':4500,'commit_basis':'current'}})

    def test_ci_snapshot_is_explicit_and_non_blocking(self):
        import contextlib
        import io
        import os
        from unittest.mock import Mock,patch
        from triad_server import Pool
        observe=Mock(side_effect=[{'worker':None,'model_group':None},OSError('unavailable')])
        child=(None,None,None,Mock(job_commit=observe))
        env=dict(GITHUB_ACTIONS='true',RUNNER_OS='Windows',COBBLE_CI_TRACE_MEMORY_JOBS='1')
        with patch.dict(os.environ,{},clear=True),contextlib.redirect_stdout(io.StringIO()) as out:
            Pool._report_ci_memory_commit(child,'before_worker')
        self.assertEqual(out.getvalue(),'')
        self.assertEqual(observe.call_count,0)
        with patch.dict(os.environ,env,clear=True),contextlib.redirect_stdout(io.StringIO()) as out:
            Pool._report_ci_memory_commit(child,'before_worker')
            Pool._report_ci_memory_commit(child,'worker_error')
        self.assertEqual(observe.call_count,2)
        self.assertEqual(out.getvalue().count('CI_MEMORY_JOB_COMMIT '),1)


class IsolatedSupervisedMemoryControlTests(unittest.TestCase):
    def test_same_scoped_client_offers_ranking_and_uses_only_original_result(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import Mock, patch
        from ci_live_broker_memory import isolated_control
        from ci_memory_evidence_cases import statement
        from triad_server import Pool
        _,_,want=statement('active')
        pool=Pool()
        alive=Mock(return_value=True)
        pool.memory_children[0]=(23,'unused',81,alive)
        pool.infer=Mock(side_effect=['{"operation":"rank-recall"}','{"order":["A7","D3"]}'])
        rank=Mock(return_value={'order':['A7','D3']})
        with TemporaryDirectory() as folder:
            from deepthort_local.role_library import recall_selection_prompt
            fake_runtime=Path(folder)/'present-python.exe';fake_runtime.touch()
            with patch('deepthort_local.triad_profiles.runtime_path',return_value=fake_runtime):
                isolated_control(pool,Path(folder),rank)
        self.assertFalse(pool.serving())
        self.assertEqual(pool.infer.call_count,2)
        for event in pool.infer.call_args_list:
            self.assertEqual((event.args[0],event.args[2],event.kwargs),
                             ('memory',360,{'memory_lane':'active','memory_final_retry':False}))
        self.assertEqual(pool.infer.call_args_list[0].args[1][-1]['content'],recall_selection_prompt(want))
        self.assertIn('A7',pool.infer.call_args_list[1].args[1][-1]['content'])
        rank.assert_called_once_with('--rank-recall',want,timeout=8)

    def test_refuses_any_team_or_dead_control_worker_before_dispatch(self):
        from pathlib import Path
        from unittest.mock import Mock
        from ci_live_broker_memory import isolated_control
        from triad_server import Pool
        for peer in (False,True):
            p=Pool()
            p.infer=Mock()
            p.memory_children[0]=(23,'unused',81,lambda:peer)
            if peer:p.children['receptionist']=(24,'unused',82,lambda:True)
            with self.assertRaises(ValueError):isolated_control(p,Path('.'),None)
            p.infer.assert_not_called()


class LiveStageProgressTests(unittest.TestCase):
    def test_only_complete_allowlisted_records_forwarded_once(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from ci_live_broker_memory import forward_stage_progress
        with TemporaryDirectory() as folder:
            path=Path(folder)/'owned.log'
            out=[]
            self.assertEqual(forward_stage_progress(path,0,out.append),0)
            path.write_bytes(b'PRIVATE TOKEN\nSTART readiness check for one resident memory worker\r\n'
                             b'PASS scoped broker recall: active\n'
                             b'PASS concurrent receptionist stage 1 fore')
            offset=forward_stage_progress(path,0,out.append)
            self.assertEqual(out,['START readiness check for one resident memory worker',
                                  'PASS scoped broker recall: active'])
            self.assertEqual(forward_stage_progress(path,offset,out.append),offset)
            with path.open('ab') as f:
                f.write(b'ground reply\nPASS concurrent receptionist stage 8 foreground reply\n'
                        b'PASS scoped broker recall: long_term (recovered empty final reply)\n'
                        b'START installed receptionist desktop probe PRIVATE\n')
            offset=forward_stage_progress(path,offset,out.append)
            self.assertEqual(out[-2:],['PASS concurrent receptionist stage 1 foreground reply',
                                      'PASS scoped broker recall: long_term (recovered empty final reply)'])
            self.assertEqual(len(out),4)
            self.assertEqual(forward_stage_progress(path,offset,out.append),offset)

    def test_oversized_record_cannot_leak_suffix_or_block_later_stage(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from ci_live_broker_memory import forward_stage_progress
        with TemporaryDirectory() as folder:
            path=Path(folder)/'owned.log'
            path.write_bytes(b'x'*65536+b'PASS scoped broker recall: active\n'
                             b'START installed receptionist desktop probe\n')
            out=[]
            offset=forward_stage_progress(path,0,out.append)
            self.assertEqual(offset,65536)
            self.assertEqual(out,[])
            offset=forward_stage_progress(path,offset,out.append)
            self.assertEqual(out,['START installed receptionist desktop probe'])
            self.assertEqual(offset,path.stat().st_size)

    def test_monitor_drains_at_exit_even_when_proof_raises(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from ci_live_broker_memory import live_stage_progress
        with TemporaryDirectory() as folder:
            path=Path(folder)/'owned.log'
            output=StringIO()
            with redirect_stdout(output),self.assertRaisesRegex(ValueError,'proof failed'):
                with live_stage_progress(path):
                    path.write_bytes(b'PRIVATE TOKEN\nSTART installed receptionist desktop probe\n')
                    raise ValueError('proof failed')
            self.assertEqual(output.getvalue(),'CI_BROKER_STAGE START installed receptionist desktop probe\n')
