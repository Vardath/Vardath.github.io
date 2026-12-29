"""Scripted model-role fixtures for V40's staged dependency graph."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from deepthort_local.conversation_workflow import ConversationStore
from deepthort_local.team_delegation import TeamDelegationStore,run_team
from deepthort_local.team_plan import parse_plan,is_team_request
from deepthort_local.delegation import DelegationError
from deepthort_local.creative_core import request_packet,midi
from deepthort_local.agent_contract import validate_creative_assignment

class TeamTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.conversations=ConversationStore(self.root/'conversation.sqlite3')
        self.assets=self.root/'creative-tasks';self.assets.mkdir()
        self.store=TeamDelegationStore(self.conversations.path,self.assets)
        self.original='/delegate midi Create a four-note rising melody at 100 BPM.'
        self.plan={'tasks':[{'id':'spec','kind':'design','brief':'Specify the melody','depends_on':[]},
                            {'id':'asset','kind':'midi','brief':'Compose specified melody','depends_on':['spec']}]}
        self.ident=self.conversations.submit('team','project','chat',self.original)
    def stage(self,*,requester,scope,brief,cancelled,notify):
        self.assertEqual(requester,'implementation')
        self.assertIn(self.original,brief)
        self.assertIn('C4 D4 E4 F4',brief)
        folder=self.assets/'media-fixture';folder.mkdir()
        packet=request_packet(requester,scope,brief)
        raw=midi({'bpm':100,'notes':[[60,480],[62,480],[64,480],[65,480]]})
        receipt={'status':'artifact_created','artifact':'score.mid','assigned_role':'multimedia',
            'requester':requester,'scope':scope,'project_publication_authorized':False,
            'native_inference_verified':True,'assignment_sha256':validate_creative_assignment(packet),
            'sha256':hashlib.sha256(raw).hexdigest(),'notes':4,'bpm':100}
        (folder/'score.mid').write_bytes(raw)
        (folder/'request.json').write_text(json.dumps(packet),'utf-8')
        (folder/'receipt.json').write_text(json.dumps(receipt),'utf-8')
        return folder,receipt
    def start(self):
        self.assertTrue(self.store.start(self.ident))
        t=self.store.claim(self.ident,'janus')
        self.store.plan(t,json.dumps(self.plan))
        self.assertIsNone(self.store.claim(self.ident,'implementation'))
        self.assertIsNone(self.store.claim(self.ident,'multimedia'))
        return self.store.claim(self.ident,'sentinel')
    def test_actual_dispatch_role_order_and_independent_conversation(self):
        other=self.conversations.submit('other','project','chat','Explain trade.')
        self.assertTrue(self.store.start(self.ident))
        owner=self
        class Client:
            roles=[]
            def chat_as(self,role,session,prompt,max_tokens,*,library_request=None):
                self.roles.append(role)
                owner.assertIn(owner.original,prompt)
                owner.assertEqual(owner.store.next_foreground()['id'],other)
                if role=='janus':return json.dumps(owner.plan)
                if role=='implementation':return json.dumps({'advice':'C4 D4 E4 F4 at 100 BPM.'})
                return 'ACCEPT'
        c=Client()
        answer=run_team(self.store,self.ident,c,self.stage,lambda:False,lambda s:None)
        self.assertEqual(c.roles,['janus','sentinel','implementation','sentinel'])
        self.assertIn('score.mid',answer)
        self.assertIn('no project files were published',answer)
        self.assertEqual(self.conversations.get(self.ident)['state'],'responded')
        self.assertEqual(self.store.summary(self.ident)['state'],'complete')
    def test_rejected_plan_has_no_execution(self):
        review=self.start()
        with self.assertRaises(DelegationError):self.store.approve(review,'REJECT')
        self.assertIsNone(self.store.claim(self.ident,'multimedia'))
        self.store.fail(self.ident,'Rejected graph')
        self.assertEqual(self.conversations.get(self.ident)['state'],'failed')
    def test_receipt_dependency_and_cancel(self):
        review=self.start();self.store.approve(review,'ACCEPT')
        self.assertIsNone(self.store.claim(self.ident,'multimedia'))
        d=self.store.claim(self.ident,'implementation')
        _,bound,_=self.store.assignment(d)
        self.store.design_done(d,bound,'C4 D4 E4 F4 at 100 BPM.')
        m=self.store.claim(self.ident,'multimedia')
        bound,creative=self.store.midi_task(m)
        folder,receipt=self.stage(requester=creative['requester'],scope=creative['scope'],brief=creative['brief'],cancelled=lambda:False,notify=lambda s:None)
        self.store.midi_done(m,bound,folder,receipt)
        check=self.store.claim(self.ident,'sentinel')
        results=self.store.results(check)
        self.store.review_results(check,results,'ACCEPT')
        deliver=self.store.claim(self.ident,'host')
        (folder/'score.mid').write_bytes(b'MThd corrupted')
        with self.assertRaises(DelegationError):self.store.deliver_team(deliver)
        self.conversations.cancel_chat_requests('team','Cancelled')
        with self.assertRaises(DelegationError):self.store.deliver_team(deliver)
    def test_natural_team_scope_and_native_schema(self):
        from deepthort_local.team_plan import team_mode,plan_prompt
        from deepthort_local.chat_action_router import typed_generation_schema
        natural='Ask the team to design a short MIDI melody, then compose a staged MIDI from that design.'
        self.assertEqual(team_mode(natural),'dependent_midi')
        self.assertEqual(team_mode('Have the team provide design advice for a ferry display.'),'design')
        for text in ('Ask the team to build a game.', 'Ask the team to provide design advice and then build it.', 'Ask the team to provide design advice for a display and then upload it.', 'What if we ask the team to design a MIDI melody?',
                     'Do not ask the team to design a MIDI melody, then compose a MIDI from that design.',
                     'Ask the team to design a MIDI melody, then compose MIDI from that design and upload it.'):
            self.assertIsNone(team_mode(text),text)
        self.assertEqual(parse_plan(json.dumps(self.plan),natural),self.plan)
        only_midi={'tasks':[{'id':'asset','kind':'midi','brief':'Compose melody','depends_on':[]}]}
        with self.assertRaisesRegex(ValueError,'depend on a completed design'):
            parse_plan(json.dumps(only_midi),natural)
        schema=json.loads(typed_generation_schema([{'role':'user','content':plan_prompt(natural)}]))
        self.assertEqual(schema['properties']['tasks']['items']['properties']['id']['pattern'],'^[a-z][a-z0-9_]{0,15}$')
        design_schema=json.loads(typed_generation_schema([{'role':'user','content':plan_prompt('Have the team provide design advice for a ferry display.')}]))
        self.assertEqual(design_schema['properties']['tasks']['items']['properties']['kind']['enum'],['design'])
        self.assertIsNone(typed_generation_schema([{'role':'user','content':'Design a game.'}]))

    def test_design_that_only_echoes_assignment_is_not_completed(self):
        review=self.start();self.store.approve(review,'ACCEPT')
        task=self.store.claim(self.ident,'implementation')
        node,bound,_=self.store.assignment(task)
        with self.assertRaisesRegex(DelegationError,'restated the assignment'):
            self.store.design_done(task,bound,node['brief']+'.')
        self.assertIsNone(self.store.claim(self.ident,'multimedia'))
        self.store.fail(self.ident,'No substantive design')

    def test_strict_design_output_does_not_truncate_or_accept_extra_fields(self):
        from deepthort_local.team_plan import parse_design,DESIGN_PREFIX
        from deepthort_local.chat_action_router import typed_generation_schema
        self.assertEqual(parse_design('{"advice":"Specified interface."}'),'Specified interface.')
        for result in ('not JSON','{"advice":""}','{"advice":"a","grant":true}',json.dumps({'advice':'x'*401}),'{"advice":"a","advice":"b"}'):
            with self.assertRaises(ValueError):parse_design(result)
        schema=json.loads(typed_generation_schema([{'role':'user','content':DESIGN_PREFIX+'test'}]))
        self.assertEqual(schema['properties']['advice']['maxLength'],400)

    def test_dependent_team_midi_matches_actual_structured_design(self):
        from deepthort_local.chat_action_router import typed_generation_schema
        from deepthort_local.team_plan import MIDI_DESIGN_PREFIX
        self.original='Ask the team to design a 4-note MIDI melody at 100 BPM, then compose a staged MIDI from that design.'
        self.ident=self.conversations.submit('natural','project','chat',self.original)
        self.assertTrue(self.store.start(self.ident))
        exact={'bpm':100,'notes':[[60,480],[62,240],[64,720],[65,480]]}
        owner=self
        class Client:
            roles=[]
            def chat_as(self,role,session,prompt,max_tokens,*,library_request=None):
                self.roles.append(role)
                if role=='janus':return json.dumps(owner.plan)
                if role=='implementation':
                    schema=json.loads(typed_generation_schema([{'role':'user','content':prompt}]))
                    owner.assertTrue(prompt.startswith(MIDI_DESIGN_PREFIX))
                    owner.assertEqual(schema['required'],['bpm','notes'])
                    return json.dumps(exact)
                return json.dumps({'accepted':True,'reason':'Exact design and dependent render match the request.'})
        def compose(incorrect=False,**kw):
            self.assertIn(json.dumps(exact,separators=(',',':')),kw['brief'])
            folder=self.assets/'exact-team-score';folder.mkdir()
            packet=request_packet(kw['requester'],kw['scope'],kw['brief'])
            score={'bpm':100,'notes':[[60,480],[62,240],[64,480],[65,480]]} if incorrect else exact
            raw=midi(score)
            receipt={'status':'artifact_created','artifact':'score.mid','assigned_role':'multimedia',
                'requester':kw['requester'],'scope':kw['scope'],'project_publication_authorized':False,
                'native_inference_verified':True,'assignment_sha256':validate_creative_assignment(packet),
                'sha256':hashlib.sha256(raw).hexdigest(),'notes':4,'bpm':100}
            (folder/'score.mid').write_bytes(raw)
            (folder/'request.json').write_text(json.dumps(packet),'utf-8')
            (folder/'receipt.json').write_text(json.dumps(receipt),'utf-8')
            return folder,receipt
        observed=[]
        def retry_compose(**kw):
            observed.append(kw['brief'])
            self.assertTrue(kw['accept'](exact))
            self.assertFalse(kw['accept']({'bpm':100,'notes':[[60,480],[62,240],[64,480],[65,480]]}))
            if len(observed)==1:raise ValueError('Score failed exact task acceptance')
            return compose(**kw)
        answer=run_team(self.store,self.ident,Client(),retry_compose,lambda:False,lambda s:None)
        self.assertEqual(len(observed),2)
        self.assertEqual(observed[0],observed[1])
        self.assertIn('score.mid',answer)
        self.assertEqual(self.store.summary(self.ident)['state'],'complete')
        import shutil
        shutil.rmtree(self.assets/'exact-team-score')
        self.ident=self.conversations.submit('natural2','project','chat',self.original)
        self.assertTrue(self.store.start(self.ident))
        with self.assertRaisesRegex(DelegationError,'differs from the exact'):
            run_team(self.store,self.ident,Client(),lambda **kw:compose(True,**kw),lambda:False,lambda s:None)
        self.assertEqual(self.store.summary(self.ident)['state'],'failed')

    def test_scope_and_dag_validation(self):
        self.assertTrue(is_team_request(self.original))
        self.assertFalse(is_team_request('/delegate anything'))
        for bad in [
            {'tasks':[{'id':'x','kind':'shell','brief':'run','depends_on':[]}]},
            {'tasks':[{'id':'x','kind':'midi','brief':'x','depends_on':['x']}]},
            {'tasks':[{'id':'x','kind':'midi','brief':'x','depends_on':[],'grant':True}]},
        ]:
            with self.assertRaises(ValueError):parse_plan(json.dumps(bad),self.original)
        with self.assertRaises(ValueError):parse_plan(json.dumps(self.plan),'/delegate design Discuss music.')
        with self.assertRaises(ValueError):parse_plan('{"tasks":[],"tasks":[]}',self.original)
    def test_fixed_probe(self):
        from deepthort_local.team_probe import exercise
        result=exercise()
        self.assertEqual(result['status'],'passed',result)
    def test_restart_no_replay(self):
        review=self.start();self.store.approve(review,'ACCEPT')
        prior=self.store.claim(self.ident,'implementation')
        self.assertEqual(self.store.recover(),1)
        self.assertFalse(self.store.start(self.ident))
        self.conversations.change(self.ident,'pending','Retry requested by user',allowed=('failed',))
        self.assertTrue(self.store.start(self.ident))
        self.assertEqual(self.store.summary(self.ident)['attempt'],2)
        with self.assertRaises(DelegationError):self.store.assignment(prior)

if __name__=='__main__':unittest.main()
