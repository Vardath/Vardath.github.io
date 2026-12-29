"""Regress observed direct-answer bypass without substituting a fake tool pass."""
import io,json,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from ci_native_planner_scenarios import CASES
from tests.test_ci_native_planner_scenarios import PlannerScenarioEvidence
from deepthort_local.client import LocalModelClient
from deepthort_local.scenario_evidence import (source_input,selection_prompt,selected_request,
                                                selection_schema,checked_summary,UNCHECKED,requested_fields,result_prompt,
                                                checked_final,FINAL_INVALID)
from deepthort_local.chat_action_router import typed_generation_schema
from deepthort_local.role_library import MARKER

class ScenarioEvidenceTests(unittest.TestCase):
    def test_bound_input_and_native_selection_schema(self):
        for kind,(mode,data,question) in CASES.items():
            with self.subTest(kind=kind):
                scenario=source_input('janus',question)
                self.assertEqual(scenario[0],data)
                self.assertIn(mode,scenario[1])
                prompt=selection_prompt(question,scenario)
                schema=json.loads(typed_generation_schema([{'role':'user','content':prompt}]))
                self.assertIn('none',schema['properties']['operation']['enum'])
                request=selected_request(json.dumps({'operation':mode}),scenario)
                self.assertEqual(json.loads(request[len(MARKER):]),{'operation':mode,'input':data})
                self.assertFalse(selected_request(json.dumps({'operation':mode,'input':{}}),scenario))
                self.assertFalse(selected_request('{"operation":"none"}',scenario))
        q=CASES['bayes'][2]
        self.assertIsNone(source_input('memory',q))
        self.assertIsNone(source_input('janus',q+' Input: {}'))
        self.assertIsNone(source_input('janus',q.replace('"query":"Signal"','"query":"Signal","query":"Alarm"')))
        self.assertIsNone(source_input('janus','What is a Bayesian network?'))
        self.assertIsNone(selection_schema('COBBLE_SCIENTIFIC_LIBRARY_SELECTION\nOPTIONS: ["shell","none"]\n'))

    def test_native_tool_diagnostics_use_exact_scenario_and_verified_summary(self):
        for kind,(mode,data,question) in CASES.items():
            with self.subTest(kind=kind),tempfile.TemporaryDirectory() as folder:
                fixture,_,final=PlannerScenarioEvidence().example(kind)
                actual=fixture[0]['result']
                calls=[]
                def reply(req,timeout):
                    packet=json.loads(req.data);calls.append(packet)
                    if len(calls)==1:
                        # Captured type of failure: native gave a guessed immediate result.
                        answer='{"posterior":0.2,"assumptions_only":"guess","causal_claim_verified":false}'
                    elif len(calls)==2:
                        self.assertIn('Select the evidence library now',packet['messages'][-1]['content'])
                        answer=json.dumps({'operation':mode})
                    else:
                        self.assertIn('Local library evidence',packet['messages'][-1]['content'])
                        schema=json.loads(typed_generation_schema(packet['messages']))
                        self.assertEqual(set(schema['required']),set(json.loads(final)))
                        self.assertFalse(schema['additionalProperties'])
                        self.assertNotIn('enum',schema['properties'][next(iter(schema['required']))])
                        for k,v in json.loads(final).items():
                            self.assertIn(json.dumps({k:v},separators=(',',':'))[1:-1],packet['messages'][-1]['content'])
                        answer=final
                    return io.BytesIO(json.dumps({'model':'deepthort-triad','triad_role':'janus',
                        'choices':[{'message':{'content':answer}}]}).encode())
                with patch('deepthort_local.triad_profiles.runtime_path',return_value=Path(__file__)),\
                     patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=reply)),\
                     patch('deepthort_local.intelligence_runtime.invoke',return_value=actual) as invoke:
                    client=LocalModelClient(Path(folder)/'s.sqlite')
                    self.assertEqual(json.loads(client.chat_as('janus','scenario',question,512)),json.loads(final))
                invoke.assert_called_once_with('--'+mode,data,timeout=30)
                self.assertEqual(len(calls),3)
                self.assertEqual(len(client.display_history('scenario')),2)

    def test_native_invalid_fraction_retries_presentation_without_repeating_tool(self):
        mode,data,question=CASES['bayes']
        fixture,_,final=PlannerScenarioEvidence().example('bayes')
        for bad in ('{"posterior":2/3,"assumptions_only":true,"causal_claim_verified":false}',
                    '{"posterior":"1/3","assumptions_only":true,"causal_claim_verified":false}',
                    '{"posterior":"2/3","assumptions_only":1,"causal_claim_verified":false}'):
            for last,expected in ((final,final),(bad,FINAL_INVALID)):
                with self.subTest(bad=bad,last=last),tempfile.TemporaryDirectory() as folder:
                    answers=iter([json.dumps({'operation':mode}),bad,last])
                    calls=[]
                    def reply(req,timeout):
                        packet=json.loads(req.data);calls.append(packet)
                        if len(calls)>1:
                            schema=json.loads(typed_generation_schema(packet['messages']))
                            self.assertEqual(schema['properties']['posterior'],{'type':'string'})
                        return io.BytesIO(json.dumps({'model':'deepthort-triad','triad_role':'janus',
                            'choices':[{'message':{'content':next(answers)}}]}).encode())
                    with patch('deepthort_local.triad_profiles.runtime_path',return_value=Path(__file__)),\
                         patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=reply)),\
                         patch('deepthort_local.intelligence_runtime.invoke',return_value=fixture[0]['result']) as invoke:
                        result=LocalModelClient(Path(folder)/'s.sqlite').chat_as('janus','scenario',question,512)
                        if expected==FINAL_INVALID:self.assertEqual(result,expected)
                        else:self.assertEqual(json.loads(result),json.loads(expected))
                    self.assertEqual(len(calls),3)
                    invoke.assert_called_once_with('--'+mode,data,timeout=30)

    def test_no_injected_result_schema_or_implicit_json(self):
        mode,data,question=CASES['bayes']
        fixture,_,final=PlannerScenarioEvidence().example('bayes')
        verified=checked_summary(mode+' output on the supplied data only: '+json.dumps(fixture[0]['result']),source_input('janus',question))
        self.assertEqual(requested_fields(question,verified),{'posterior':'string','assumptions_only':'boolean','causal_claim_verified':'boolean'})
        self.assertIsNone(requested_fields('Explain the result in prose.',verified))
        self.assertIsNone(requested_fields('Return only JSON with keys posterior, unknown.',verified))
        self.assertIsNone(typed_generation_schema([{'role':'user','content':result_prompt('question',{'posterior':'number'})}]))
        self.assertIsNone(checked_final('{"posterior":"2/3","authority":true}',{'posterior':'string'},verified))

    def test_no_guessed_result_after_refusal_or_bad_evidence(self):
        mode,data,question=CASES['bayes']
        scenario=source_input('janus',question)
        self.assertIsNone(checked_summary(mode+' output on the supplied data only: {"pyagrum":{},"pgmpy":{}}',scenario))
        for answer,result,expected_calls in [('{"operation":"none"}',{},0),('{"operation":"bayesian-query"}',{},1)]:
            with self.subTest(answer=answer),tempfile.TemporaryDirectory() as folder:
                def reply(req,timeout):
                    return io.BytesIO(json.dumps({'model':'deepthort-triad','triad_role':'janus',
                        'choices':[{'message':{'content':answer}}]}).encode())
                with patch('deepthort_local.triad_profiles.runtime_path',return_value=Path(__file__)),\
                     patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=reply)),\
                     patch('deepthort_local.intelligence_runtime.invoke',return_value=result) as invoke:
                    self.assertEqual(LocalModelClient(Path(folder)/'s.sqlite').chat_as('janus','scenario',question,512),UNCHECKED)
                self.assertEqual(invoke.call_count,expected_calls)

if __name__=='__main__':unittest.main()
