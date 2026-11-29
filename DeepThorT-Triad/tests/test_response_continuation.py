import unittest

from deepthort_local.response_continuation import extend_response, exhausted


def length(text):
    return text, 'length', {'admitted_output_tokens': 512, 'generated_tokens': 512,
                            'budget_observed': True, 'finish_reason': 'length'}


def stop(text):
    return text, 'stop', {'admitted_output_tokens': 512, 'generated_tokens': 20,
                          'budget_observed': True, 'finish_reason': 'stop'}


class ContinuationTests(unittest.TestCase):
    def setUp(self):
        self.messages = [{'role': 'system', 'content': 'trusted system'},
                         {'role': 'user', 'content': 'Exact original request'}]

    def run_chunks(self, chunks, *, cancelled=lambda: False, budget=lambda: 100000):
        iterator = iter(chunks)
        first = next(iterator)
        packets = []
        def ask(packet):
            packets.append(packet)
            return next(iterator)
        result = extend_response(first, self.messages, ask,
                                 cancelled=cancelled, budget=budget)
        return result, packets

    def test_many_windows_and_natural_stop(self):
        pieces = ['segment %d; ' % i for i in range(12)]
        result, packets = self.run_chunks([length(x) for x in pieces[:-1]] + [stop(pieces[-1])])
        self.assertEqual(result, (''.join(pieces), 'complete', 12))
        self.assertEqual(len(packets), 11)
        for packet in packets:
            self.assertEqual(packet[0], self.messages[0])
            self.assertTrue(packet[-1]['content'].startswith('Exact original request'))
        self.assertEqual(self.messages[-1]['content'], 'Exact original request')

    def test_exact_overlap_and_partial_word(self):
        suffix = 'substantial exact boundary replay'
        result, _ = self.run_chunks([length('Start: '+suffix), length(suffix+'; unfin'), stop('ished.')])
        self.assertEqual(result[0], 'Start: '+suffix+'; unfinished.')
        self.assertEqual(result[1], 'complete')

    def test_repeated_fragment_stops(self):
        result, _ = self.run_chunks([length('same fragment'), length('same fragment')])
        self.assertEqual(result, ('same fragment', 'no_progress', 2))

    def test_unmeasured_initial_response_does_not_continue(self):
        result, packets = self.run_chunks([('one reply', 'length', {})])
        self.assertEqual(result, ('one reply', 'single', 1))
        self.assertFalse(packets)
        self.assertFalse(exhausted('length', {'budget_observed': True,
                         'finish_reason': 'length', 'admitted_output_tokens': 512,
                         'generated_tokens': 511}))

    def test_cancelled_and_resource_budget(self):
        result, packets = self.run_chunks([length('partial')], cancelled=lambda: True)
        self.assertEqual(result, ('partial', 'cancelled', 1))
        self.assertFalse(packets)
        result, _ = self.run_chunks([length('partial')], budget=lambda: 7)
        self.assertEqual(result[1], 'resource_budget')

    def test_failed_call_and_unknown_completion(self):
        result, _ = self.run_chunks([length('partial')])
        self.assertEqual(result, ('partial', 'request_failed', 1))
        result, _ = self.run_chunks([length('partial '), ('more', 'stop', {})])
        self.assertEqual(result, ('partial more', 'completion_unobserved', 2))

    def test_client_persists_only_one_exchange(self):
        import io
        import json
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from deepthort_local.client import LocalModelClient
        from deepthort_local.triad_profiles import MODEL_ID
        payloads = []
        replies = iter([length('first '), stop('second')])

        class Opener:
            def open(self, request, timeout):
                packet = json.loads(request.data)
                payloads.append(packet)
                content, reason, generation = next(replies)
                return io.BytesIO(json.dumps({
                    'model': MODEL_ID, 'triad_role': packet['triad_role'],
                    'choices': [{'message': {'content': content}, 'finish_reason': reason}],
                    'generation': generation}).encode())

        with tempfile.TemporaryDirectory() as folder:
            client = LocalModelClient(Path(folder) / 'messages.sqlite3')
            with patch('urllib.request.build_opener', return_value=Opener()):
                answer = client.chat('fixture', 'Original prompt', visible_prompt='Visible prompt',
                                     continue_output=True)
            self.assertEqual(answer, 'first second')
            history = client.display_history('fixture')
            self.assertEqual([(x['role'], x['content']) for x in history],
                             [('user', 'Visible prompt'), ('assistant', answer)])
            self.assertEqual(len(payloads), 2)
            self.assertTrue(payloads[1]['messages'][-1]['content'].startswith('Original prompt'))
            with self.assertRaises(ValueError):
                client.chat('fixture', 'Return JSON', triad_role='sentinel', continue_output=True)


if __name__ == '__main__':
    unittest.main()
