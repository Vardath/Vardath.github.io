import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from ci_native_role_library import CODE_QUESTION, CODE_SOURCE
from deepthort_local.client import LocalModelClient
from deepthort_local.role_library import MARKER, structural_evidence_input, verified_structure_format


class CodingEvidenceTests(unittest.TestCase):
    def test_explicit_single_block_only(self):
        self.assertEqual(structural_evidence_input('implementation',CODE_QUESTION),
                         {'source':CODE_SOURCE,'suffix':'.js'})
        self.assertIsNone(structural_evidence_input('memory',CODE_QUESTION))
        self.assertIsNone(structural_evidence_input('implementation',CODE_QUESTION+'\n```js\nx()\n```'))
        self.assertIsNone(structural_evidence_input('implementation','Explain this JavaScript'))

    def test_recorded_guess_is_not_used_without_exact_source_evidence(self):
        wrong={'declaration_line':3,'direct_call_lines':[5]}
        good={'declaration_line':2,'direct_call_lines':[5]}
        result={'symbols':[{'name':'formatLabel','kind':'js_function','line':2,'signature':'js_function formatLabel'}],
                'references':[{'name':'formatLabel','line':5}],'module_paths':[]}
        for choice in ('exact','edited','no-tool','parser-error'):
            with self.subTest(choice=choice), TemporaryDirectory() as d:
                data={'source':CODE_SOURCE if choice!='edited' else CODE_SOURCE+'\n', 'suffix':'.js'}
                frame=MARKER+json.dumps({'operation':'structural-source','input':data})
                replies=iter((json.dumps(wrong),json.dumps(wrong) if choice=='no-tool' else frame,'```json\n'+json.dumps(good)+'\n```'))
                client=LocalModelClient(Path(d)/'db.sqlite')
                requests=[]
                def reply(request,timeout):
                    requests.append(json.loads(request.data))
                    return io.BytesIO(json.dumps({'model':'deepthort-triad','triad_role':'implementation',
                        'choices':[{'message':{'content':next(replies)}}]}).encode())
                with (patch('deepthort_local.triad_profiles.runtime_path',return_value=Path(__file__)),
                      patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=reply)),
                      patch('deepthort_local.intelligence_runtime.invoke',return_value=result,
                            side_effect=RuntimeError('unavailable') if choice=='parser-error' else None) as dispatch):
                    answer=client.chat_as('implementation','coding-replay',CODE_QUESTION,360)
                self.assertIn('No answer before evidence',requests[1]['messages'][-1]['content'])
                if choice=='exact':
                    self.assertEqual(json.loads(answer),good)
                    self.assertNotIn('```',client.display_history('coding-replay')[-1]['content'])
                    self.assertIn('structural-source output',requests[2]['messages'][-1]['content'])
                    dispatch.assert_called_once_with('--structural-source',data,timeout=8)
                else:
                    self.assertIn('could not verify',answer)
                    self.assertEqual(len(requests),2)
                    self.assertEqual(dispatch.call_count,1 if choice=='parser-error' else 0)
                self.assertNotIn(json.dumps(wrong),str(client.display_history('coding-replay')))

    def test_only_one_valid_json_body_is_accepted(self):
        for answer in ('```json\n{"line":2}\n```\ntext','{"line":2,"line":3}',
                       '```json\n{"line":NaN}\n```','```js\n{"line":2}\n```'):
            with self.subTest(answer=answer):
                self.assertIn('could not return',verified_structure_format(answer,CODE_QUESTION))
        bare='{"line":2}'
        self.assertEqual(verified_structure_format('```JSON\r\n'+bare+'\r\n```',CODE_QUESTION),bare)
        self.assertEqual(verified_structure_format(bare,CODE_QUESTION),bare)
        self.assertEqual(verified_structure_format('Plain answer','Check structural source.'),'Plain answer')
