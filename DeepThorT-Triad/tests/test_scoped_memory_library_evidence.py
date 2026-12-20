import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from urllib.error import HTTPError
from unittest.mock import patch

from ci_memory_evidence_cases import statement
from deepthort_local.client import LocalModelClient
from deepthort_local.role_library import RECALL_CHOICE, RECALL_SELECTION, UNCHECKED_RECALL


class ScopedMemoryEvidenceTests(unittest.TestCase):
    def test_recall_prompt_shows_the_two_json_choices_without_records(self):
        from deepthort_local.role_library import recall_selection_prompt
        for lane in ('active','long_term'):
            _,_,request=statement(lane)
            for retry in (False,True):
                prompt=recall_selection_prompt(request,retry=retry)
                self.assertIn(RECALL_CHOICE,prompt)
                self.assertIn('{"operation":"none"}',prompt)
                self.assertNotIn('"order"',prompt)
                for row in request['records']:
                    self.assertNotIn(row['id'],prompt)
                    self.assertNotIn(row['observation'],prompt)

    def test_guess_is_not_accepted_without_model_selected_tool(self):
        for lane in ('active','long_term'):
            session,question,expected=statement(lane)
            order=[row['id'] for row in reversed(expected['records'])]
            for behavior in ('selected','plain_choice','skipped','extra_text','wrong_lane','bad_proof','wrong_final','bad_input'):
                with self.subTest(lane=lane,behavior=behavior), TemporaryDirectory() as root:
                    valid=json.dumps({'order':order},separators=(',',':'))
                    guess='```json\n'+valid+'\n```'
                    replies=[guess,'```json\n'+RECALL_CHOICE+'\n```',guess]
                    if behavior=='plain_choice':
                        replies=[RECALL_CHOICE,guess]
                    if behavior=='skipped':
                        replies[1]=guess
                    if behavior=='extra_text':
                        replies[1]=RECALL_SELECTION+'\n'+guess
                    if behavior=='wrong_lane':
                        other=statement('long_term' if lane=='active' else 'active')[2]
                        replies[1]='COBBLE_LIBRARY_REQUEST '+json.dumps({'operation':'rank-recall','input':other})
                    if behavior=='wrong_final':
                        replies[2]=json.dumps({'order':order[::-1]})
                    proof={'order':order if behavior!='bad_proof' else [order[0],order[0]]}
                    owner=question if behavior!='bad_input' else question.replace('"query":','"query": 7,"query":',1)
                    packets=[]
                    def ask(req,timeout):
                        packets.append(json.loads(req.data))
                        return io.BytesIO(json.dumps({'model':'deepthort-triad','triad_role':'memory',
                            'choices':[{'message':{'content':replies[len(packets)-1]}}]}).encode())
                    client=LocalModelClient(Path(root)/'memory.sqlite3')
                    with (patch('deepthort_local.triad_profiles.runtime_path',return_value=Path(__file__)),
                          patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=ask)),
                          patch('deepthort_local.intelligence_runtime.invoke',return_value=proof) as invoke):
                        answer=client.chat_as('memory',session,owner,360)
                    if behavior in ('selected','plain_choice','bad_proof','wrong_final'):
                        invoke.assert_called_once_with('--rank-recall',expected,timeout=8)
                    else:
                        invoke.assert_not_called()
                    self.assertEqual(answer,valid if behavior in ('selected','plain_choice') else UNCHECKED_RECALL)
                    if behavior in ('selected','plain_choice','wrong_final'):
                        self.assertIn('Verified scoped ordering: '+valid,packets[-1]['messages'][-1]['content'])
                    if behavior=='bad_input':
                        self.assertEqual(packets,[])
                    for packet in packets:
                        self.assertEqual(packet['memory_lane'],lane)
                        content=packet['messages'][-1]['content']
                        for row in expected['records']:
                            self.assertNotIn(row['observation'],content)
                        if 'Available operations:' in content:
                            for row in expected['records']:
                                self.assertNotIn(row['id'],content)

    def test_only_verified_scoped_final_retries_an_empty_answer(self):
        session,question,expected=statement('long_term')
        order={'order':[row['id'] for row in reversed(expected['records'])]}
        valid=json.dumps(order,separators=(',',':'))
        cases={
            'recover':([RECALL_CHOICE,('empty_answer',500),valid],valid),
            'still_blank':([RECALL_CHOICE,('empty_answer',500),('empty_answer',500)],None),
            'wrong_after_retry':([RECALL_CHOICE,('empty_answer',500),'{"order":[]}'],UNCHECKED_RECALL),
            'other_failure':([RECALL_CHOICE,('native_error',500)],None),
            'other_status':([RECALL_CHOICE,('empty_answer',503)],None),
            'blank_selection':([('empty_answer',500)],None),
        }
        for name,(outcomes,expected_answer) in cases.items():
            with self.subTest(name=name), TemporaryDirectory() as root:
                packets=[]
                def ask(req,timeout):
                    response=outcomes[len(packets)]
                    packets.append(json.loads(req.data))
                    if isinstance(response,tuple):
                        code,status=response
                        raise HTTPError(req.full_url,status,'test',{},
                                        io.BytesIO(json.dumps({'code':code}).encode()))
                    return io.BytesIO(json.dumps({'model':'deepthort-triad','triad_role':'memory',
                              'choices':[{'message':{'content':response}}]}).encode())
                client=LocalModelClient(Path(root)/'memory.sqlite3')
                with (patch('deepthort_local.triad_profiles.runtime_path',return_value=Path(__file__)),
                      patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=ask)),
                      patch('deepthort_local.intelligence_runtime.invoke',return_value=order) as invoke):
                    if expected_answer is None:
                        with self.assertRaises(HTTPError) as caught:
                            client.chat_as('memory',session,question,360)
                        self.assertEqual(json.load(caught.exception)['code'],outcomes[-1][0])
                        self.assertEqual(client.history(session),[])
                    else:
                        self.assertEqual(client.chat_as('memory',session,question,360),expected_answer)
                self.assertEqual(len(packets),len(outcomes))
                self.assertTrue(all(q['memory_lane']=='long_term' for q in packets))
                if name=='blank_selection':
                    invoke.assert_not_called()
                else:
                    invoke.assert_called_once_with('--rank-recall',expected,timeout=8)
                self.assertEqual([q.get('memory_final_retry',False) for q in packets],
                                 [False]*(len(packets)-1)+[len(outcomes)==3])
                self.assertTrue(all(q['max_tokens']==360 for q in packets))
                if len(outcomes)==3:
                    retry=packets[-1]['messages'][-1]['content']
                    self.assertTrue(retry.endswith(valid))
                    self.assertFalse(any(row['observation'] in retry for row in expected['records']))
