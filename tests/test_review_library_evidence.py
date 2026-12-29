import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from ci_native_role_library import REVIEW_QUESTION, REVIEW_ORIGINAL, REVIEW_LOCATIONS, REVIEW_TARGET
from deepthort_local.client import LocalModelClient
from deepthort_local.role_library import MARKER, REFACTORING_SELECTION, UNCHECKED_REFACTORING, refactoring_evidence_input


class ExactReviewEvidenceTests(unittest.TestCase):
    def test_only_explicit_bounded_positions_and_blocks(self):
        self.assertIsNotNone(refactoring_evidence_input('sentinel',REVIEW_QUESTION))
        for bad in (REVIEW_QUESTION.replace('column 11','column ten'),
                    REVIEW_QUESTION.replace('line 3 UTF-8 column 11','line 2 UTF-8 column 4'),
                    REVIEW_QUESTION+'\n```python\nprint(1)\n```'):
            self.assertIsNone(refactoring_evidence_input('sentinel',bad))
        self.assertIsNone(refactoring_evidence_input('implementation',REVIEW_QUESTION))

    def test_recorded_guess_retry_and_fail_closed(self):
        guess='{"exact":false,"mismatched_lines":[1,2]}'
        correct='{"exact":false,"mismatched_lines":[3]}'
        for behavior in ('exact','bound-select','malformed-native','extra-text','wrong-source','skipped-tool','wrong-final','parser-error','invalid-parser-result'):
            with self.subTest(behavior=behavior), TemporaryDirectory() as root:
                expected={'source':REVIEW_ORIGINAL,'old':'subtotal','new':'base','locations':REVIEW_LOCATIONS}
                request=dict(expected,source=REVIEW_ORIGINAL+'\n') if behavior=='wrong-source' else expected
                frame=MARKER+json.dumps({'operation':'verify-refactoring','input':request})
                if behavior=='bound-select':frame=REFACTORING_SELECTION
                if behavior=='malformed-native':
                    frame=('COBBLE_LIBRARY_REQUEST={"operation":"verify-refactoring","input":{'
                           '"locations":{"line":2,"utf8_column":4},"locations":{"line":3,"utf8_column":11}}}')
                if behavior=='extra-text':frame=REFACTORING_SELECTION+'\nHere is my guess.'
                replies=iter([guess,guess if behavior=='skipped-tool' else frame,
                              '{"exact":false,"mismatched_lines":[1,3]}' if behavior=='wrong-final' else '```json\n'+correct+'\n```'])
                packets=[]
                def ask(req,timeout):
                    packets.append(json.loads(req.data))
                    return io.BytesIO(json.dumps({'model':'deepthort-triad','triad_role':'sentinel',
                        'choices':[{'message':{'content':next(replies)}}]}).encode())
                client=LocalModelClient(Path(root)/'review.sqlite3')
                with (patch('deepthort_local.triad_profiles.runtime_path',return_value=Path(__file__)),
                      patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=ask)),
                      patch('deepthort_local.intelligence_runtime.invoke',
                            return_value={'source':REVIEW_TARGET,'matched':1 if behavior=='invalid-parser-result' else 2},
                            side_effect=RuntimeError('not available') if behavior=='parser-error' else None) as invoke):
                    answer=client.chat_as('sentinel','review-replay',REVIEW_QUESTION,360)
                self.assertIn(REFACTORING_SELECTION,packets[0]['messages'][0]['content'])
                self.assertIn('No answer before evidence',packets[1]['messages'][-1]['content'])
                if behavior in ('exact','bound-select','wrong-final','parser-error','invalid-parser-result'):
                    invoke.assert_called_once_with('--verify-refactoring',expected,timeout=8)
                else:
                    invoke.assert_not_called()
                    self.assertEqual(len(packets),2)
                if behavior in ('exact','bound-select','wrong-final'):
                    self.assertIn('from the local concrete-syntax verifier: '+correct,packets[2]['messages'][-1]['content'])
                elif behavior in ('invalid-parser-result','parser-error'):
                    self.assertEqual(len(packets),2)
                if behavior in ('exact','bound-select'):
                    self.assertEqual(answer,correct)
                else:
                    self.assertEqual(answer,UNCHECKED_REFACTORING)
                self.assertNotIn(guess,client.display_history('review-replay')[-1]['content'])
