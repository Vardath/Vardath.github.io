import json
from contextlib import closing
import tempfile
import unittest
from pathlib import Path
from deepthort_local.self_investigation import observations,run_once,memory_once,EVENTS

class InvestigationTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.state=self.root/'state';(self.state/'logs').mkdir(parents=True)
        self.event='technical_preparation_deferred'
        self.target=self.root/EVENTS[self.event];self.target.parent.mkdir()
        self.source='def parse(value):\n    return value["name"]\n'
        self.target.write_text(self.source,encoding='utf-8')
        self.log=self.state/'logs'/'desktop.jsonl'
        self.log.write_text(('{"component":"desktop","event":"technical_preparation_deferred","data":{"error_type":"KeyError","secret":"not used"}}\n')*3,encoding='utf-8')
        self.calls=[]
        owner=self
        class Client:
            def chat_as(self,role,session,prompt,max_tokens):
                owner.calls.append(role)
                if role=='janus':return json.dumps({'action':'investigate','function':'parse','reason':'Missing name hypothesis','test':'Exercise missing name'})
                if role=='implementation':return json.dumps({'function_source':'def parse(value):\n    return value.get("name")'})
                import re
                match=re.search(r'"candidate_sha": "([0-9a-f]{64})"',prompt)
                return json.dumps({'accepted':True,'candidate_sha':match.group(1),'reason':'Suitable isolated test candidate'})
        self.client=Client()
    def tick(self):return run_once(self.root,self.state,self.client,lambda:False)
    def test_inert_real_evidence_and_restart(self):
        case=observations(self.root,self.state)[0]
        self.assertEqual(case['count'],3);self.assertNotIn('secret',json.dumps(case))
        self.assertEqual(self.tick()['state'],'investigation_planned')
        self.assertEqual(self.tick()['state'],'investigation_candidate')
        body=self.tick();self.assertEqual(body['state'],'investigation_staged')
        folder=self.state/'self-development'/case['key']
        self.assertEqual(self.target.read_text('utf-8'),self.source)
        self.assertIn('value.get',(folder/'candidate.py.txt').read_text('utf-8'))
        manifest=json.loads((folder/'manifest.json').read_text('utf-8'))
        self.assertFalse(manifest['runtime_verified']);self.assertFalse(manifest['installation_authorized'])
        self.assertIsNone(self.tick())
        self.target.write_text(self.source+'\n# next version\n',encoding='utf-8')
        def select(key,prompt,tokens):return json.dumps({'keep':[case['key']],'reason':'Same historical fault'})
        result=memory_once(self.root,self.state,select)
        self.assertEqual(result['selected'][0]['id'],case['key'])
        self.assertEqual(self.tick()['state'],'investigation_planned')
    def test_native_failure_backoff_retains_phase_and_resumes(self):
        import sqlite3
        from unittest.mock import patch
        from deepthort_local.triad_errors import WorkerFailure
        self.assertEqual(self.tick()['state'],'investigation_planned')
        with patch.object(self.client,'chat_as',side_effect=WorkerFailure('context_limit')) as model:
            self.assertIsNone(self.tick())
            self.assertIsNone(self.tick())
            model.assert_called_once()
        with closing(sqlite3.connect(self.state/'self-development.sqlite3')) as db,db:
            self.assertEqual(db.execute('SELECT phase,failures FROM self_investigation_rejections').fetchone(),('investigation_planned',1))
            db.execute('UPDATE self_investigation_rejections SET retry_at=0')
        self.assertEqual(self.tick()['state'],'investigation_candidate')
        self.assertEqual(self.tick()['state'],'investigation_staged')
        self.assertEqual(self.target.read_text('utf-8'),self.source)

    def test_invalid_function_and_cancel(self):
        self.tick()
        from unittest.mock import patch
        with patch.object(self.client,'chat_as',return_value=json.dumps({'function_source':'def parse(value, extra):\n    return 1'})):
            self.assertIsNone(self.tick())
        # Invalid model output remains rejected, but no longer crashes the
        # investigation lane or immediately repeats the same request.
        import sqlite3
        with closing(sqlite3.connect(self.state/'self-development.sqlite3')) as db,db:
            row=db.execute('SELECT phase,failures,retry_at FROM self_investigation_rejections').fetchone()
            self.assertEqual(row[:2],('investigation_planned',1))
            self.assertGreater(row[2],0)
        with patch.object(self.client,'chat_as') as model:
            self.assertIsNone(self.tick())
            model.assert_not_called()
        self.assertIsNone(run_once(self.root,self.state,self.client,lambda:True))
        self.assertFalse((self.state/'self-development').exists())
        self.assertEqual(self.target.read_text('utf-8'),self.source)
        with closing(sqlite3.connect(self.state/'self-development.sqlite3')) as db,db:
            db.execute('UPDATE self_investigation_rejections SET retry_at=0')
        self.assertEqual(self.tick()['state'],'investigation_candidate')
        with closing(sqlite3.connect(self.state/'self-development.sqlite3')) as db,db:
            self.assertEqual(db.execute('SELECT count(*) FROM self_investigation_rejections').fetchone()[0],0)
if __name__=='__main__':unittest.main()
