import unittest
from unittest.mock import Mock,patch
from deepthort_local.intelligence_evaluation import cases,score,evaluate,creative_evaluation_reply
from deepthort_local.symbolic_reasoning import cycle_evidence

class IntelligenceEvaluationTests(unittest.TestCase):
    def test_playwright_replay_checks_exact_labels_and_values(self):
        from deepthort_local.intelligence_browser_replay import replay_page
        page=Mock(url='about:blank')
        inputs=page.locator.return_value
        inputs.count.return_value=2
        first=Mock();second=Mock()
        first.count.return_value=second.count.return_value=1
        first.get_attribute.return_value='f0';second.get_attribute.return_value='f1'
        page.get_by_label.side_effect=[first,second]
        inputs.nth.side_effect=[first,second]
        first.input_value.return_value='A';second.input_value.return_value=''
        rows=[{'name':'title','value':'A'},{'name':'description','value':''}]
        result=replay_page(page,rows)
        self.assertEqual(result['backend'],'playwright')
        self.assertTrue(result['accessible_labels_verified'])
        self.assertFalse(result['submitted'])
        first.fill.assert_called_once_with('A',timeout=3000)
        second.fill.assert_called_once_with('',timeout=3000)
        page.url='https://example.com'
        with self.assertRaises(ValueError):replay_page(page,rows)

    def test_playwright_replay_rejects_ambiguous_label(self):
        from deepthort_local.intelligence_browser_replay import replay_page
        page=Mock(url='about:blank')
        page.locator.return_value.count.return_value=1
        page.get_by_label.return_value.count.return_value=2
        with self.assertRaises(ValueError):replay_page(page,[{'name':'title','value':'A'}])
        page.get_by_label.return_value.fill.assert_not_called()

    def test_dependency_observations_follow_declared_extras_and_cycles(self):
        from importlib.metadata import PackageNotFoundError
        from types import SimpleNamespace
        from intelligence_library_probe import dependency_observations
        from deepthort_local.triad_profiles import RUNTIME_VERSION
        packages={
            'alpha':SimpleNamespace(version='1',requires=['beta[feature]>=2','unused; extra == "other"']),
            'beta':SimpleNamespace(version='1',requires=['gamma; extra == "feature"','alpha>=2']),
            'openvino-genai':SimpleNamespace(version=RUNTIME_VERSION,requires=['numpy>=1']),
            'numpy':SimpleNamespace(version='2',requires=[]),
        }
        def lookup(name):
            if name not in packages:raise PackageNotFoundError(name)
            return packages[name]
        report=dependency_observations('alpha==1 --hash=sha256:'+'a'*64,distribution=lookup)
        self.assertEqual({(x['package'],x['status']) for x in report['issues']},
                         {('alpha','incompatible'),('beta','incompatible'),('gamma','missing')})
        self.assertEqual(report['outside_direct_pins'],['beta','numpy'])
        packages['alpha'].requires=['beta[feature]>=1']
        packages['beta'].requires=['gamma; extra == "feature"','alpha>=1']
        packages['gamma']=SimpleNamespace(version='1',requires=[])
        report=dependency_observations('alpha==1 --hash=sha256:'+'a'*64,distribution=lookup)
        self.assertEqual(report['issues'],[])
        self.assertEqual(report['outside_direct_pins'],['beta','gamma','numpy'])

    def test_dependency_observations_parse_real_manifest(self):
        from pathlib import Path
        from importlib.metadata import PackageNotFoundError
        from intelligence_library_probe import dependency_observations
        source=(Path(__file__).resolve().parents[1]/'requirements-intelligence.txt').read_text('utf-8')
        def missing(name):raise PackageNotFoundError(name)
        report=dependency_observations(source,distribution=missing)
        names={x['package'] for x in report['issues']}
        self.assertTrue({'openvino-genai','gepa','optuna','sympy'}<=names)

    def test_disjoint_role_cases_and_exact_semantics(self):
        import json
        for role in ('janus','sentinel','implementation','memory','multimedia'):
            train,val,holdout=cases(role)
            all_rows=train+val+holdout
            self.assertEqual(len({r['input'] for r in all_rows}),len(all_rows))
            for row in all_rows:
                self.assertEqual(score(row,json.dumps(row['expected']))[0],1)
                self.assertEqual(score(row,'invalid')[0],0)

    def test_optimizer_callback_and_no_production_adoption(self):
        def optimizer(**kw):
            kw['ask'](kw['role'],kw['seed'],kw['train'][0]['input'])
            return {'role':kw['role'],'production_changed':False}
        ask=Mock(return_value='{}')
        value=evaluate('janus',ask,optimizer=optimizer)
        self.assertEqual(value['native_requests'],1)
        self.assertFalse(value['production_changed'])
        self.assertEqual(ask.call_args.args[0],'janus')

    def test_only_verified_cyclic_core_is_evidence(self):
        graph={'A':('B',),'B':('A',)}
        proc=Mock();proc.stdout='{"status":"inconsistent","conflicting_requirements":["R0","R1"]}'
        run=Mock(return_value=proc)
        with patch('deepthort_local.intelligence_plugins.installed',return_value=True):
            self.assertIn('Z3 identified',cycle_evidence(graph,run=run))
            proc.stdout='{"status":"inconsistent","conflicting_requirements":["R0"]}'
            self.assertEqual(cycle_evidence(graph,run=run),'')
            proc.stdout='{"status":"inconsistent","conflicting_requirements":["unknown"]}'
            self.assertEqual(cycle_evidence(graph,run=run),'')

    def test_z3_cycle_consumer_delegates_and_checks_evidence(self):
        from pathlib import Path
        import tempfile
        graph={'A':('B',),'B':('A',)}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            response={'status':'inconsistent','conflicting_requirements':['R0','R1']}
            with (patch('deepthort_local.intelligence_plugins.installed',return_value=False),
                  patch('deepthort_local.intelligence_runtime.invoke',return_value=response) as invoke):
                self.assertIn('Z3 identified',cycle_evidence(graph,root=root))
                invoke.assert_called_once_with('--symbolic',
                    {'tasks':['A','B'],'requirements':[('R0','B','A'),('R1','A','B')]},
                    root=root,run=None,timeout=15)
                invoke.return_value=dict(response,conflicting_requirements=['R0'])
                self.assertEqual(cycle_evidence(graph,root=root),'')
                invoke.side_effect=ValueError('native unavailable')
                self.assertEqual(cycle_evidence(graph,root=root),'')

    def test_z3_independent_dispatch_reports_validated_result(self):
        from pathlib import Path
        import tempfile
        from deepthort_local.intelligence_runtime import invoke
        from deepthort_local.triad_profiles import runtime_path
        from deepthort_local.intelligence_mode_identity import ROOTS
        from types import SimpleNamespace
        import json
        expected={'status':'inconsistent','conflicting_requirements':['R0','R1']}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            exe=runtime_path(root)
            exe.parent.mkdir(parents=True)
            exe.touch()
            self.assertTrue(exe.is_file())
            self.assertIn('--symbolic',ROOTS)
            run=Mock(return_value=SimpleNamespace(stdout=json.dumps(expected)))
            with patch('deepthort_local.intelligence_plugins.installed',return_value=False):
                result=invoke('--symbolic',{'tasks':['A','B'],'requirements':[['R0','B','A'],['R1','A','B']]},root=root,run=run,timeout=15)
            self.assertEqual(result,expected)
            self.assertEqual(run.call_args.args[0][-2:],['--independent-mode','--symbolic'])

    def test_browser_consumer_attempts_independent_dispatch_and_preserves_fallback(self):
        from contextlib import contextmanager
        from pathlib import Path
        from deepthort_local import browser_automation as browser
        # Import the dispatcher before mocking the profile module's path.
        # Its module-level imported alias must remain the real function.
        from deepthort_local import intelligence_runtime as dispatcher,triad_profiles
        self.assertIs(dispatcher.runtime_path,triad_profiles.runtime_path)
        rows=[{'name':'title','value':'literal'}]
        calls=[]
        @contextmanager
        def connection(plan,directory,*,yield_endpoint=False):
            calls.append(yield_endpoint)
            yield (12345,'/fixture') if yield_endpoint else object()
        receipt={'backend':'playwright','controls_filled':1,'dom_values_verified':True,
                 'submitted':False,'accessible_labels_verified':True,'native_browser_input_used':True,
                 'live_website_filled':False,'external_site_tested':False}
        with (patch.object(browser,'validate',return_value=({'browser':'edge'},Path('result.json'),rows)),
             patch.object(browser,'native_connection',connection),
             patch.object(browser.guard,'publish',return_value='digest') as publish,
             patch('deepthort_local.triad_profiles.runtime_path') as runtime,
             patch('deepthort_local.intelligence_plugins.installed',return_value=False),
             patch.object(dispatcher,'invoke',return_value=receipt) as invoke,
             patch.object(browser,'replay',return_value={'controls_filled':1,'dom_values_verified':True,'submitted':False}) as replay):
            import json
            runtime.return_value.is_file.return_value=True
            self.assertEqual(browser.execute('.',{'output':'result.json'})['controls_filled'],1)
            self.assertEqual(invoke.call_args.args[0],'--browser-form-replay')
            self.assertEqual(calls,[True])
            replay.assert_not_called()
            self.assertEqual(json.loads(publish.call_args.args[0])['backend'],'playwright')
            invoke.return_value=dict(receipt,submitted=True)
            browser.execute('.',{'output':'result.json'})
            self.assertEqual(calls,[True,True,False])
            self.assertEqual(json.loads(publish.call_args.args[0])['backend'],'cdp')
            runtime.return_value.is_file.return_value=False
            invoke.reset_mock()
            browser.execute('.',{'output':'result.json'})
            invoke.assert_not_called()
            self.assertEqual(calls[-1],False)
        self.assertIs(dispatcher.runtime_path,triad_profiles.runtime_path)

    def test_gemma_evaluation_uses_creative_revision_and_exact_amendment(self):
        import json
        from deepthort_local.creative_profile import REVISION
        train,_,_=cases('multimedia')
        row=train[0]
        wrong=dict(row['expected'],bpm=row['expected']['bpm']-15)
        self.assertLess(score(row,json.dumps(wrong))[0],1)
        def optimizer(**kw):
            self.assertEqual(kw['role'],'multimedia')
            kw['ask']('multimedia',kw['seed'],row['input'])
            return {'production_changed':False}
        ask=Mock(return_value=json.dumps(row['expected']))
        result=evaluate('multimedia',ask,optimizer=optimizer)
        self.assertEqual(result['revision'],REVISION)
        self.assertEqual(result['native_requests'],1)
        self.assertFalse(result['production_changed'])

    def test_creative_evaluation_reads_verified_artifact_not_text_broker(self):
        import json,tempfile
        from pathlib import Path
        from deepthort_local.creative_core import midi,digest
        from deepthort_local.creative_profile import REVISION
        expected=cases('multimedia')[0][0]['expected']
        with tempfile.TemporaryDirectory() as td:
            folder=Path(td)
            raw=midi(expected)
            (folder/'score.mid').write_bytes(raw)
            def create(**kw):
                self.assertEqual(kw['requester'],'acceptance')
                self.assertIn('exact prompt',kw['brief'])
                return folder,{'native_inference_verified':True,'revision':REVISION,
                    'scope':kw['scope'],'status':'artifact_created',
                    'project_publication_authorized':False,'artifact':'score.mid',
                    'brief_sha256':digest(kw['brief'].encode('utf-8')),
                    'sha256':digest(raw)}
            self.assertEqual(json.loads(creative_evaluation_reply('instruction','exact prompt',create=create)),expected)
            (folder/'score.mid').write_bytes(b'changed')
            with self.assertRaisesRegex(RuntimeError,'identity changed'):
                creative_evaluation_reply('instruction','exact prompt',create=create)


class DSPyPreparationTests(unittest.TestCase):
    def test_structured_evaluation_uses_same_role_cases_and_strict_score(self):
        import json
        from deepthort_local.intelligence_dspy import compare_role
        _,_,rows=cases('janus')
        replies=[]
        for row in rows:
            replies.extend([json.dumps(row['expected']),json.dumps({'result':row['expected']})])
        ask=Mock(side_effect=replies)
        result=compare_role('janus',ask,format_prompt=lambda instruction,prompt:[
            {'role':'system','content':instruction+' Return result object.'},
            {'role':'user','content':prompt}])
        self.assertEqual(result['baseline_mean'],1)
        self.assertEqual(result['structured_mean'],1)
        self.assertEqual(result['native_requests'],6)
        self.assertFalse(result['production_changed'])
        self.assertTrue(all(call.args[0]=='janus' for call in ask.call_args_list))

    def test_no_json_repair_and_no_missing_source_or_creative_substitution(self):
        from deepthort_local.intelligence_dspy import exact_result,checked_messages,compare_role
        for raw in ('{"result":{}} trailing','{"result":{},"result":{}}','{"result":[]}','{"result":{},"extra":0}'):
            with self.assertRaises(ValueError):exact_result(raw)
        with self.assertRaises(ValueError):
            checked_messages([{'role':'system','content':'system'},{'role':'user','content':'omitted'}],'original')
        ask=Mock()
        with self.assertRaises(ValueError):compare_role('multimedia',ask)
        ask.assert_not_called()


    def test_existing_evaluation_keeps_gepa_evidence_and_measures_dspy(self):
        from deepthort_local.intelligence_evaluation import evaluate_backends
        baseline=Mock(return_value={'native_requests':8,'candidate':'original','production_changed':False})
        ask=Mock(return_value='{}')
        def dspy(role,call,**kw):
            call(role,'instruction','prompt')
            return {'native_requests':1,'production_changed':False}
        result=evaluate_backends('janus',ask,gepa_evaluator=baseline,dspy_evaluator=dspy)
        self.assertEqual(result['candidate'],'original')
        self.assertEqual(result['dspy_comparison']['status'],'measured')
        self.assertEqual(result['combined_native_requests'],9)
        self.assertEqual(result['dspy_native_requests'],1)
        self.assertFalse(result['production_changed'])
        def unavailable(role,call,**kw):
            call(role,'instruction','prompt')
            raise ImportError('missing')
        result=evaluate_backends('janus',ask,gepa_evaluator=baseline,dspy_evaluator=unavailable)
        self.assertEqual(result['dspy_comparison']['status'],'unavailable')
        self.assertEqual(result['candidate'],'original')
        self.assertEqual(result['dspy_native_requests'],1)
        skip=Mock()
        result=evaluate_backends('multimedia',ask,gepa_evaluator=baseline,dspy_evaluator=skip)
        self.assertEqual(result['dspy_comparison']['status'],'not_applicable_artifact_route')
        skip.assert_not_called()


    def test_dspy_35_typed_prompt_converts_only_plain_local_text(self):
        from dataclasses import dataclass
        from types import SimpleNamespace
        from deepthort_local.intelligence_dspy import local_messages
        @dataclass
        class Part:
            text:str
            continuation:tuple=()
        @dataclass
        class Message:
            role:str
            parts:tuple
            continuation:tuple=()
        prompt='Keep original source.'
        def convert(message,system='System instruction'):
            return local_messages(SimpleNamespace(system=system,messages=(message,)),prompt,
                                  message_type=Message,text_type=Part)
        user=Message('user',(Part('Request: '),Part(prompt)))
        self.assertEqual(convert(user),[{'role':'system','content':'System instruction'},
                                       {'role':'user','content':'Request: '+prompt}])
        for invalid in (Message('assistant',(Part(prompt),)),Message('user',(object(),)),
                        Message('user',(Part(prompt,('state',)),)),
                        Message('user',(Part(prompt),),('state',)),Message('user',(Part('missing'),))):
            with self.assertRaises(ValueError):convert(invalid)
        with self.assertRaises(ValueError):convert(user,system=('not plain text',))


    def test_dspy_smoke_fixture_executes_serialization_and_paired_scoring(self):
        from intelligence_library_probe import dspy_smoke
        def formatter(instruction,prompt):
            return [{'role':'system','content':instruction+' Return result.'},
                    {'role':'user','content':prompt}]
        result=dspy_smoke(formatter=formatter)
        self.assertEqual(result['native_requests'],6)
        self.assertEqual(result['baseline_mean'],1.0)
        self.assertEqual(result['structured_mean'],1.0)
        self.assertFalse(result['production_changed'])
