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
                if role=='janus' and not prompt.startswith('COBBLE_SELF_INVESTIGATION_CANDIDATE'):return json.dumps({'action':'investigate','function':'parse','reason':'Missing name hypothesis','test':'Exercise missing name'})
                if role in ('implementation','janus'):return json.dumps({'function_source':'def parse(value):\n    return value.get("name")'})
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
    def test_real_fault_location_groups_only_same_current_source(self):
        from deepthort_local.self_investigation import fault_location,sha
        source='def parse(value):\n    return value["name"]\ndef other(value):\n    return value["different"]\n'
        # The fixture asserts exact saved bytes: avoid platform LF translation.
        self.target.write_bytes(source.encode('utf8'))
        ns={};exec(compile(source,str(self.target),'exec'),ns)  # fixed host-owned fixture only
        def locate(name):
            try:ns[name]({})
            except KeyError as exc:return fault_location(self.root,self.event,exc)
        first=locate('parse');second=locate('other')
        self.assertEqual(first,{'function':'parse','line':2,'source_sha':sha(source)})
        self.assertEqual(second['function'],'other')
        def write(locations):
            self.log.write_text(''.join(json.dumps({'component':'desktop','event':self.event,'data':{'error_type':'KeyError','fault_location':v}})+'\n' for v in locations),encoding='utf8')
        write([first,first,second,None]);self.assertEqual(observations(self.root,self.state),[])
        write([first,first,first,second,None]);case=observations(self.root,self.state)[0]
        self.assertEqual(case['functions'],['parse']);self.assertEqual(case['evidence']['location'],first)
        self.assertEqual(case['count'],3);self.assertNotIn(str(self.root),json.dumps(case['evidence']))
        crlf=source.replace('\n','\r\n')
        self.target.write_bytes(crlf.encode('utf8'))
        self.assertEqual(observations(self.root,self.state),[])
        self.assertEqual(locate('parse')['source_sha'],sha(crlf))
        self.assertNotEqual(locate('parse')['source_sha'],first['source_sha'])
        self.target.write_bytes((source+'# new version\n').encode('utf8'))
        self.assertEqual(observations(self.root,self.state),[])

    def test_native_prompt_uses_source_and_rejects_placeholder_hypothesis(self):
        from deepthort_local.self_investigation import _plan,PLAN_PREFIX
        from deepthort_local.chat_action_router import typed_generation_schema
        case=observations(self.root,self.state)[0]
        with self.assertRaisesRegex(ValueError,'schema placeholders'):
            _plan(json.dumps({'action':'investigate','function':'parse','reason':'hypothesis','test':'specific regression needed'}),case)
        prompts=[];outer=self.client
        class Trace:
            def chat_as(self,role,session,prompt,max_tokens):
                prompts.append(prompt);return outer.chat_as(role,session,prompt,max_tokens)
        self.assertEqual(run_once(self.root,self.state,Trace(),lambda:False)['state'],'investigation_planned')
        self.assertTrue(prompts[0].startswith(PLAN_PREFIX));self.assertIn('return value',prompts[0]);self.assertIn('historical event and exception type only',prompts[0])
        schema=json.loads(typed_generation_schema([{'role':'user','content':prompts[0]}]))
        self.assertEqual(schema['properties']['action']['enum'],['investigate','none'])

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
        self.assertEqual(self.calls[-1],'janus')  # independent author after malformed code
        with closing(sqlite3.connect(self.state/'self-development.sqlite3')) as db,db:
            self.assertEqual(db.execute('SELECT count(*) FROM self_investigation_rejections').fetchone()[0],0)
if __name__=='__main__':unittest.main()
