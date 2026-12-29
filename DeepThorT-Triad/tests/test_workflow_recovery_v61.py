import json
import tempfile
import unittest
from pathlib import Path
from deepthort_local.janus_engine import JanusStore
from deepthort_local.tool_workflows import ToolWorkflows,freeze
from deepthort_local.workflow_recovery import recovery_snapshot,verify_recovery
from deepthort_local.workflow_design import parse_draft
from tests.test_tool_workflows_v61 import Recipes


class RecoveryTests(unittest.TestCase):
    def test_checked_prefix_reused_without_replaying_and_partial_not_overwritten(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t).resolve();j=JanusStore(root/'janus.sqlite');w=ToolWorkflows(j);r=Recipes(root)
            parent=w.approve(freeze(r,root,[{'recipe_id':1,'input':''},{'recipe_id':2,'input':'out1.json'}]),user_approved=True)
            w.tick();a=j.claim_next_action()
            (root/'out1.json').write_text('{"x":1}')
            log=root/'first.log';log.write_text('ok')
            j.update_action(a['id'],'succeeded',detail='ok',returncode=0,output_file=str(log))
            self.assertIn('checked',w.tick());w.tick();b=j.claim_next_action()
            (root/'out2.json').write_text('partial')
            import hashlib
            log2=root/'second.log';data=b'x'*8100000+b'failed conversion';log2.write_bytes(data)
            j.update_action(b['id'],'failed',detail='conversion failed',returncode=1,output_file=str(log2))
            self.assertIn('blocked',w.tick())
            snap=recovery_snapshot(w,parent)
            self.assertEqual(snap['prefix'][0]['output'],'out1.json')
            self.assertTrue(snap['failure']['partial_output_present'])
            self.assertIn('failed conversion',snap['failure']['log_tail'])
            self.assertEqual(snap['failure']['log_sha256'],hashlib.sha256(data).hexdigest())
            self.assertLessEqual(len(snap['failure']['log_tail']),1800)
            with self.assertRaises(ValueError):
                freeze(r,root,[{'recipe_id':2,'input':'out1.json'}],continuation=True)
            continuation=freeze(r,root,[{'recipe_id':3,'input':'out1.json'}],continuation=True)
            continuation['recovery']=snap
            w.approve(continuation,user_approved=True)
            with self.assertRaises(ValueError):w.approve(continuation,user_approved=True)
            w=ToolWorkflows(j)
            self.assertIn('queued',w.tick())
            c=j.claim_next_action()
            self.assertEqual(json.loads(c['argv_json'])[-1],str(root/'out3.json'))
            self.assertEqual((root/'out2.json').read_text(),'partial')
            self.assertEqual(len(j.actions()),3)
            (root/'out1.json').write_text('{"x":2}')
            with self.assertRaises(ValueError):verify_recovery(w,snap,str(root))

    def test_old_blocked_workflow_and_successor_discovery_survive_history_window(self):
        from deepthort_local.conversation_workflow import ConversationStore
        from deepthort_local.workflow_design import source_binding,WorkflowDrafts
        from deepthort_local.workflow_recovery import next_recovery
        with tempfile.TemporaryDirectory() as t:
            root=Path(t).resolve();j=JanusStore(root/'janus.sqlite');w=ToolWorkflows(j);r=Recipes(root)
            conversations=ConversationStore(root/'conversations.sqlite3')
            request=conversations.submit('chat',str(root),'draft_plan','Produce the two checked outputs')
            binding=source_binding(conversations.get(request))
            drafts=WorkflowDrafts(root/'drafts.sqlite')
            manifest=freeze(r,root,[{'recipe_id':1,'input':''},{'recipe_id':2,'input':'out1.json'}])
            manifest['specification']=binding
            parent=w.approve(manifest,user_approved=True)
            self.assertIn('queued',w.tick(conversations=conversations))
            a=j.claim_next_action();self.assertIsNotNone(a)
            (root/'out1.json').write_text('{"x":1}')
            log=root/'first.log';log.write_text('ok')
            j.update_action(a['id'],'succeeded',detail='ok',returncode=0,output_file=str(log))
            self.assertIn('checked',w.tick(conversations=conversations))
            self.assertIn('queued',w.tick(conversations=conversations))
            b=j.claim_next_action();self.assertIsNotNone(b)
            j.update_action(b['id'],'failed',detail='conversion failed',returncode=1)
            self.assertIn('blocked',w.tick(conversations=conversations))
            def add_history():
                with j.connect() as db:
                    row=db.execute('SELECT project,manifest,manifest_sha,created_at FROM tool_workflows WHERE id=?',(parent,)).fetchone()
                    db.executemany("INSERT INTO tool_workflows(project,manifest,manifest_sha,created_at,state) VALUES(?,?,?,?,'complete')",[row]*110)
            add_history()
            j=JanusStore(root/'janus.sqlite');w=ToolWorkflows(j)
            self.assertNotIn(parent,[x['id'] for x in w.list(root)])
            snapshot=next_recovery(w,conversations,drafts,root)
            self.assertEqual(snapshot,recovery_snapshot(w,parent))
            self.assertEqual(snapshot['prefix'][0]['output'],'out1.json')
            drafts.bind_recovery(request,snapshot)
            self.assertIsNone(next_recovery(w,conversations,drafts,root))
            continuation=freeze(r,root,[{'recipe_id':3,'input':'out1.json'}],continuation=True)
            continuation['recovery']=snapshot
            successor=w.approve(continuation,user_approved=True)
            add_history()
            j=JanusStore(root/'janus.sqlite');w=ToolWorkflows(j)
            self.assertNotIn(successor,[x['id'] for x in w.list(root)])
            # Even without the optional draft record, an old approved
            # successor prevents proposing another continuation.
            self.assertIsNone(next_recovery(w,conversations,WorkflowDrafts(root/'other.sqlite'),root))
            self.assertEqual(w.blocked_recovery_candidates(root),[])
            with self.assertRaises(ValueError):w.approve(continuation,user_approved=True)

    def test_recovery_can_exceed_three_distinct_attempts_but_not_repeat_failure(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t).resolve();j=JanusStore(root/'janus.sqlite');w=ToolWorkflows(j);r=Recipes(root)
            parent=w.approve(freeze(r,root,[{'recipe_id':1,'input':''},{'recipe_id':2,'input':'out1.json'}]),user_approved=True)
            w.tick();a=j.claim_next_action()
            (root/'out1.json').write_text('{"x":1}')
            log=root/'first.log';log.write_text('ok')
            j.update_action(a['id'],'succeeded',detail='ok',returncode=0,output_file=str(log))
            self.assertIn('checked',w.tick())
            w.tick();a=j.claim_next_action()
            j.update_action(a['id'],'failed',detail='conversion failed',returncode=1)
            self.assertIn('blocked',w.tick())
            snapshot=recovery_snapshot(w,parent)
            self.assertEqual(snapshot['depth'],1)
            for recipe_id in range(3,9):
                continuation=freeze(r,root,[{'recipe_id':recipe_id,'input':'out1.json'}],continuation=True)
                continuation['recovery']=snapshot
                ident=w.approve(continuation,user_approved=True)
                self.assertIn('queued',w.tick());a=j.claim_next_action()
                self.assertIsNotNone(a)
                j.update_action(a['id'],'failed',detail='conversion failed',returncode=1)
                self.assertIn('blocked',w.tick())
                j=JanusStore(root/'janus.sqlite');w=ToolWorkflows(j)
                snapshot=recovery_snapshot(w,ident)
                self.assertEqual(snapshot['depth'],recipe_id-1)
                self.assertTrue(verify_recovery(w,snapshot,str(root)))
            previous=snapshot
            continuation=freeze(r,root,[{'recipe_id':3,'input':'out1.json'}],continuation=True)
            continuation['recovery']=snapshot
            ident=w.approve(continuation,user_approved=True)
            self.assertIn('queued',w.tick());a=j.claim_next_action()
            j.update_action(a['id'],'failed',detail='conversion failed',returncode=1)
            self.assertIn('blocked',w.tick())
            with self.assertRaisesRegex(ValueError,'repeated without a new checked stage'):
                recovery_snapshot(w,ident)
            self.assertTrue(verify_recovery(w,previous,str(root)))
            (root/'out1.json').write_text('{"x":2}')
            with self.assertRaises(ValueError):verify_recovery(w,previous,str(root))

    def test_single_stage_allowed_only_for_continuation(self):
        recipes=[{'recipe_id':1,'input_required':True,'output':'new.json'}]
        answer=json.dumps({'stages':[{'recipe_id':1,'input':'checked.json'}],'missing':[]})
        with self.assertRaises(ValueError):parse_draft(answer,recipes,['checked.json'])
        self.assertEqual(len(parse_draft(answer,recipes,['checked.json'],continuation=True)['stages']),1)

if __name__=='__main__':unittest.main()
