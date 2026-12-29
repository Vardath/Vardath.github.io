import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from deepthort_local.client import LocalModelClient
from deepthort_local.triad_errors import WorkerFailure


class SentinelDirectReviewTests(unittest.TestCase):
    def exercise(self,folder,role='sentinel',fail_second=False,budget=768,cancelled=lambda:False):
        client=LocalModelClient(Path(folder)/'history.sqlite')
        seen=[]
        def open_request(req,timeout):
            seen.append(json.loads(req.data))
            if len(seen)==1 or fail_second:
                raise HTTPError(req.full_url,500,'Internal Server Error',{},
                                io.BytesIO(b'{"code":"reasoning_budget"}'))
            return io.BytesIO(json.dumps({'model':'deepthort-triad','triad_role':role,
                     'choices':[{'message':{'content':'{"verdict":"ACCEPT","reason":"Matches exact brief"}'}}]}).encode())
        def execute():
            with patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=open_request)):
                return client.chat('review','Exact accepted source and original brief',max_tokens=budget,
                                   triad_role=role,cancelled=cancelled)
        return client,seen,execute

    def test_same_exact_review_gets_one_non_thinking_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            client,seen,execute=self.exercise(d)
            self.assertEqual(json.loads(execute())['verdict'],'ACCEPT')
            self.assertEqual([x['max_tokens'] for x in seen],[768,480])
            self.assertEqual(seen[0]['messages'],seen[1]['messages'])
            self.assertEqual(len(client.display_history('review')),2)

    def test_exhaustion_does_not_record_or_approve_a_verdict(self):
        with tempfile.TemporaryDirectory() as d:
            client,seen,execute=self.exercise(d,fail_second=True)
            with self.assertRaisesRegex(WorkerFailure,'work remains unapproved'):execute()
            self.assertEqual(len(seen),2)
            self.assertEqual(client.display_history('review'),[])

    def test_other_roles_and_short_retry_budget_do_not_retry(self):
        for role,budget in [('janus',768),('sentinel',480)]:
            with tempfile.TemporaryDirectory() as d:
                _,seen,execute=self.exercise(d,role=role,budget=budget)
                with self.assertRaises(WorkerFailure):execute()
                self.assertEqual(len(seen),1)


if __name__=='__main__':unittest.main()
