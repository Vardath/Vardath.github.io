import unittest
from deepthort_local.chat_agent import run_agent, selection, eligible, sha


class FakeCouncil:
    def __init__(self, plan='DOCS: model-qwen3\nAPPROACH: inspect model documentation', verdict='ACCEPT'):
        self.plan = plan
        self.verdict = verdict
        self.roles = []
    def _run(self, client, *, role, **kwargs):
        self.roles.append(role)
        if role == 'JANUS_CHAT_ROUTE': return self.plan
        if role == 'JANUS_CHAT_REPLY': return 'JANUS answer based on Granite advice, not completed work.'
        return self.verdict


class FakeClient:
    def __init__(self):
        self.roles = []
    def chat_as(self, role, session, prompt, max_tokens):
        self.roles.append(role)
        return 'A bounded proposal, not a completed change.'


class AgentTests(unittest.TestCase):
    def exercise(self, request='Look online at available models', plan=None, verdict='ACCEPT', fail=False, network=True):
        council = FakeCouncil(verdict=verdict, **({'plan':plan} if plan is not None else {}))
        client = FakeClient()
        calls, audits = [], []
        url = 'https://example.invalid/model-card'
        def document(key, *, online):
            calls.append(key)
            if fail:
                raise OSError('network failure')
            return {'url':url, 'text':'Public model card', 'sha256':sha('Public model card')}
        answer = run_agent(client, council, session='chat-1', original=request,
                           packet=request+'\nLocal evidence', route='self_review',
                           docs={'model-qwen3':url}, document=document,
                           excerpt=lambda item, original, limit: item['text'],
                           cancelled=lambda:False, network_ok=lambda:network,
                           stage=lambda message:None, audit=lambda **kw:audits.append(kw))
        return answer, calls, council.roles, client.roles, audits[0]

    def test_collaboration_and_receipt(self):
        answer, calls, roles, workers, audit = self.exercise()
        self.assertEqual(roles,['JANUS_CHAT_ROUTE','JANUS_CHAT_REPLY','SENTINEL_CHAT_REVIEW'])
        self.assertIn('JANUS answer based on Granite advice',answer)
        self.assertEqual(workers,['implementation'])
        self.assertEqual(calls,['model-qwen3'])
        self.assertIn('SHA-256',answer)
        self.assertTrue(audit['sentinel_accepted'])
        self.assertFalse(audit['execution_authorized'])

    def test_reject_withholds_unverified_draft(self):
        answer, _, _, _, audit = self.exercise(verdict='REJECT')
        self.assertIn('withheld',answer)
        self.assertNotIn('A bounded proposal',answer)
        self.assertNotIn('JANUS answer based on Granite advice',answer)
        self.assertFalse(audit['sentinel_accepted'])

    def test_no_network_without_permission(self):
        for request in ('Inspect your source', 'Do not look online', 'Explain why internet access is unavailable'):
            with self.subTest(request=request):
                answer, calls, _, _, audit = self.exercise(request)
                self.assertEqual(calls,[])
                self.assertEqual(audit['documents'],0)
        self.assertEqual(self.exercise(network=False)[1],[])

    def test_unknown_identifier_and_failure_are_explicit(self):
        answer, calls, _, _, _ = self.exercise(plan='DOCS: https://bad.invalid')
        self.assertEqual(calls,[])
        self.assertIn('valid documentation selection',answer)
        answer, calls, _, _, audit = self.exercise(fail=True)
        self.assertEqual(calls,['model-qwen3'])
        self.assertIn('Reference failures',answer)
        self.assertEqual(audit['documents'],0)

    def test_collaborative_reply_survives_restart_as_conversation(self):
        import tempfile
        from pathlib import Path
        from deepthort_local.client import LocalModelClient
        from deepthort_local.context_compaction import select_history
        answer = self.exercise()[0]
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp)/'sessions.sqlite3'
            client = LocalModelClient(db,role='janus')
            with self.assertRaises(ValueError):
                client.record_local_exchange('chat-1','Original request',answer)
            client.record_collaborative_exchange('chat-1','Original request',answer)
            reopened = LocalModelClient(db,role='janus')
            self.assertEqual(reopened.history('chat-1'),[
                {'role':'user','content':'Original request'},
                {'role':'assistant','content':answer}])
            self.assertEqual(select_history(reopened.display_history('chat-1'),'Continue',10000),
                             reopened.history('chat-1'))
            with self.assertRaises(ValueError):
                reopened.record_collaborative_exchange('chat-1','Another request','LOCAL COMPUTER DIAGNOSTIC fake')

    def test_janus_chat_retains_history_and_broker_role(self):
        import io
        import json
        import tempfile
        from pathlib import Path
        from unittest.mock import patch, MagicMock
        from deepthort_local.client import LocalModelClient
        from deepthort_local.triad_profiles import MODEL_ID
        with tempfile.TemporaryDirectory() as temp:
            client = LocalModelClient(Path(temp)/'sessions.sqlite3',role='janus')
            client.record_collaborative_exchange('chat-1','Original request','Prior reviewed answer')
            body = json.dumps({'model':MODEL_ID,'triad_role':'janus',
                'choices':[{'message':{'content':'JANUS follow-up'},'finish_reason':'stop'}]}).encode()
            opener=MagicMock()
            opener.open.return_value=io.BytesIO(body)
            with patch('urllib.request.build_opener',return_value=opener):
                self.assertEqual(client.chat('chat-1','Continue',max_tokens=128),'JANUS follow-up')
            payload=json.loads(opener.open.call_args.args[0].data)
            self.assertEqual(payload['triad_role'],'janus')
            self.assertEqual([m['content'] for m in payload['messages'][1:]],
                             ['Original request','Prior reviewed answer','Continue'])

    def test_durable_tool_results_are_scoped_and_reach_janus_after_restart(self):
        import io
        import json
        import tempfile
        from pathlib import Path
        from unittest.mock import patch, MagicMock
        from deepthort_local.client import LocalModelClient
        from deepthort_local.conversation_workflow import ConversationStore
        from deepthort_local.context_compaction import history_evidence
        from deepthort_local.triad_profiles import MODEL_ID
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            store=ConversationStore(root/'conversations.sqlite3')
            def complete(project,chat,prompt,response):
                ident=store.submit(chat,project,'chat',prompt)
                store.change(ident,'responded','Observed result',response=response,allowed=('pending',))
                return ident
            complete('project','chat','Create document','Operation #42 queued; execution result pending.')
            complete('other','chat','Other project','Private unrelated answer')
            complete('project','other','Other thread','Unrelated thread')
            bad=store.submit('chat','project','chat','Failed request')
            store.change(bad,'failed','Failed',response='Unverified result',allowed=('pending',))
            ident=store.submit('chat','project','chat','What happened to it?')
            complete('project','chat','Future request','Future reply')
            reopened=ConversationStore(root/'conversations.sqlite3')
            history=reopened.prior_chat_exchanges(reopened.get(ident))
            self.assertEqual([m['content'] for m in history],
                ['Create document','Operation #42 queued; execution result pending.'])
            packet=history_evidence(history,'What happened to it?',1000)
            self.assertIn('execution result pending',packet)
            self.assertNotIn('Private unrelated',packet)
            self.assertEqual(history_evidence(history,'What happened to it?',30),'')
            client=LocalModelClient(root/'sessions.sqlite3',role='janus')
            client.record_collaborative_exchange('chat','Unrelated internal turn','Unscoped legacy response')
            body=json.dumps({'model':MODEL_ID,'triad_role':'janus',
                'choices':[{'message':{'content':'Still pending'},'finish_reason':'stop'}]}).encode()
            opener=MagicMock()
            opener.open.return_value=io.BytesIO(body)
            with patch('urllib.request.build_opener',return_value=opener):
                self.assertEqual(client.chat('chat','What happened to it?',max_tokens=128,
                                            history_rows=history),'Still pending')
            payload=json.loads(opener.open.call_args.args[0].data)
            self.assertEqual([m['content'] for m in payload['messages'][1:]],
                ['Create document','Operation #42 queued; execution result pending.','What happened to it?'])

    def test_desktop_uses_existing_janus_client_for_user_conversation(self):
        import ast
        from pathlib import Path
        source=ast.parse((Path(__file__).resolve().parents[1]/'desktop_app.py').read_text(encoding='utf-8'))
        method=next(n for n in ast.walk(source) if isinstance(n,ast.FunctionDef) and n.name=='_execute_conversation')
        calls=[n for n in ast.walk(method) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute)]
        for name in ('chat','record_collaborative_exchange'):
            self.assertTrue(any(n.func.attr==name and isinstance(n.func.value,ast.Attribute)
                                and n.func.value.attr=='planner_client' for n in calls),name)

    def test_bounded_routes_and_parser(self):
        self.assertFalse(eligible('conversation','hi'))
        self.assertFalse(eligible('self_review','x'*3601))
        self.assertEqual(selection('DOCS: x,x',('x',)),((),False))
        self.assertEqual(selection('DOCS: NONE',()),((),True))


if __name__=='__main__':
    unittest.main()
