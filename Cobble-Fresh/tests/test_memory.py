from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from cobble.reception import Reception
from cobble.state import State

class Memory(unittest.TestCase):
    def test_lanes_keep_verbatim_owner_reference_and_never_guess(self):
        with TemporaryDirectory() as name:
            folder=Path(name)
            state=State(folder/'state.sqlite')
            class Model:
                def answer(self,history,question,memories=()):
                    return '|'.join(row['body'] for row in memories)
            app=Reception(state,'project','chat',Model())
            try:
                self.assertIn('long-term',app.submit('Remember that the spruce artwork uses silver trim.').result())
                self.assertIn('active',app.submit('Remember for this chat the spruce preview resolution is 720p.').result())
                token=state.add_chat('private','chat','The spruce artwork is a different project.')
                state.remember('private','chat',token,'The spruce artwork is a different project.',lane='long_term')
                answer=app.submit('What did I say about spruce artwork?').result()
                self.assertIn('silver trim',answer)
                self.assertIn('720p',answer)
                self.assertNotIn('different project',answer)
                after=State(folder/'state.sqlite')
                self.assertEqual(after.recalled('project','chat','Quartz benchmark',lane='long_term'),())
                with self.assertRaises(ValueError):
                    after.remember('project','chat',token,'The spruce artwork is a different project.',lane='long_term')
            finally:
                app.close()

    def test_owner_confirmed_recall_is_useful_first_and_cleanup_keeps_raw_history(self):
        from datetime import datetime, timezone
        with TemporaryDirectory() as name:
            folder=Path(name)
            state=State(folder/'state.sqlite')
            class Model:
                def answer(self,history,question,memories=()):
                    return '|'.join(r['body'] for r in memories)
            app=Reception(state,'project','chat',Model())
            self.addCleanup(app.close)
            app.submit('Remember that the orchid palette is muted.').result(timeout=2)
            self.assertIn('Nothing changed',app.submit('Mark memory #1 as useful.').result(timeout=2))
            self.assertIn('muted',app.submit('What was the orchid palette?').result(timeout=2))
            self.assertIn('#1:',app.submit('Show recalled memories.').result(timeout=2))
            self.assertIn('saved as useful',app.submit('Mark memory #1 as useful.').result(timeout=2))
            app.submit('Remember for this chat the bright orchid palette is a separate preview.').result(timeout=2)
            reply=app.submit('What is the bright orchid palette?').result(timeout=2)
            self.assertTrue(reply.startswith('the orchid palette is muted.'),reply)
            self.assertIn('separate preview',reply)
            reopened=State(folder/'state.sqlite')
            with reopened.db() as db:
                db.execute('UPDATE memory_recalls SET recalled=0')
                promoted_before=db.execute('SELECT COUNT(*) FROM memory_recalls WHERE memory=1').fetchone()[0]
                turn_count=db.execute('SELECT COUNT(*) FROM chats').fetchone()[0]
            clock=lambda:datetime(2027,3,31,tzinfo=timezone.utc).timestamp()
            self.assertEqual(reopened.prune_memory_traces('other','chat',clock=clock),0)
            self.assertEqual(reopened.prune_memory_traces('project','chat',clock=clock),1)
            with reopened.db() as db:
                self.assertEqual(db.execute('SELECT COUNT(*) FROM memories').fetchone()[0],2)
                self.assertEqual(db.execute('SELECT COUNT(*) FROM chats').fetchone()[0],turn_count)
                self.assertEqual(db.execute('SELECT COUNT(*) FROM memory_recalls WHERE memory=1').fetchone()[0],promoted_before)
            fallback=reopened.recalled('project','chat','bright preview',lane='active')
            self.assertEqual(len(fallback),1)
            self.assertFalse(fallback[0]['useful'])

    def test_explicit_recall_uses_two_local_lanes_without_blocking_chat_or_replacing_notes(self):
        import threading
        from cobble.memory_workers import RecallWorkers
        with TemporaryDirectory() as name:
            state=State(Path(name)/'state.sqlite')
            entered=threading.Event()
            release=threading.Event()
            calls=[]
            class Chat:
                def answer(self,*a,**k):
                    return 'Here is the ordinary answer.'
            class Recall:
                def answer(self,frames,prompt,**options):
                    calls.append(prompt)
                    entered.set()
                    if not release.wait(4):
                        raise RuntimeError('held fixture')
                    return '[9999]'
            worker=RecallWorkers(state,'p','c',Recall())
            reception=Reception(state,'p','c',Chat(),recall_workers=worker)
            try:
                reception.submit('Remember for this chat that the orchid sample is violet.').result(timeout=2)
                reception.submit('Remember that the orchid collection label is Series Lantern.').result(timeout=2)
                pending=reception.submit('Recall saved notes about orchid.')
                self.assertTrue(entered.wait(1))
                self.assertEqual(reception.submit('An unrelated question?').result(timeout=1),
                                 'Here is the ordinary answer.')
                self.assertFalse(pending.done())
                release.set()
                answer=pending.result(timeout=5)
                self.assertIn('Active memory:',answer)
                self.assertIn('Long-term memory:',answer)
                self.assertIn('is violet',answer)
                self.assertIn('Series Lantern',answer)
                self.assertNotIn('9999',answer)
                self.assertEqual(len(calls),2)
            finally:
                release.set()
                reception.close()

    def test_recall_ranking_keeps_every_exact_id_and_rejects_incomplete_sort(self):
        from cobble.memory_workers import RecallWorkers
        with TemporaryDirectory() as name:
            state=State(Path(name)/'state.sqlite')
            for note in ('The orchid palette is muted.', 'The orchid card has a violet border.'):
                token=state.add_chat('p','c',note)
                state.remember('p','c',token,note,lane='active')
            ids=[r['id'] for r in state.recalled('p','c','orchid',lane='active')]
            class Ranker:
                response=''
                def answer(self,history,prompt,**kwargs):
                    if 'exactly 2 IDs' not in prompt:
                        raise AssertionError('The prompt allowed the ranker to silently filter rows')
                    return self.response
            model=Ranker()
            worker=RecallWorkers(state,'p','c',model)
            self.addCleanup(worker.close)
            def active_for(query):
                return {lane:future.result(timeout=2) for lane,future in worker.submit(query)}['active']
            for invalid in ('[1]','[1,1]','[true,2]','[1,777]'):
                model.response=invalid
                observed=active_for('orchid')
                self.assertFalse(observed.verified_model_order)
                self.assertEqual([row['id'] for row in observed.notes],ids)
            model.response=str(list(reversed(ids)))
            observed=active_for('orchid')
            self.assertTrue(observed.verified_model_order)
            self.assertEqual([row['id'] for row in observed.notes],list(reversed(ids)))
            model.response='[1,2]'
            observed=active_for('orchid violet border')
            self.assertTrue(observed.verified_model_order)
            self.assertEqual([row['id'] for row in observed.notes],[2,1])

    def test_single_candidate_model_must_confirm_the_real_id_without_sample_ids(self):
        from cobble.memory_workers import RecallWorkers
        with TemporaryDirectory() as name:
            state=State(Path(name)/'state.sqlite')
            for scope in ('other','p'):
                body='Scored orchid note.'
                token=state.add_chat(scope,'c',body)
                state.remember(scope,'c',token,body,lane='long_term')
            class Ranker:
                response='[24]'
                def answer(inner,history,prompt,**kwargs):
                    self.assertIn('sole supplied note',prompt)
                    self.assertIn('JSON array [2]',prompt)
                    self.assertNotIn('For IDs',prompt)
                    return inner.response
            model=Ranker()
            worker=RecallWorkers(state,'p','c',model)
            try:
                def checked():
                    return {lane:f.result(timeout=2) for lane,f in worker.submit('orchid')}['long_term']
                self.assertFalse(checked().verified_model_order)
                model.response='Here is JSON:\n```json\n[2]\n```'
                self.assertFalse(checked().verified_model_order)
                model.response='```json\n[24]\n```'
                self.assertFalse(checked().verified_model_order)
                model.response='```json\n[2]\n```'
                valid=checked()
                self.assertTrue(valid.verified_model_order)
                self.assertEqual([row['id'] for row in valid.notes],[2])
            finally:
                worker.close()

    def test_recall_worker_process_death_keeps_notes_and_restarts_without_claiming_model_success(self):
        import sys
        from cobble.chat_process import ChatProcess
        from cobble.memory_workers import RecallWorkers, create_recall_engine

        crashing_child = r"""
import json, os, sys
from pathlib import Path
latch=Path(sys.argv[1])
for line in sys.stdin:
    request=json.loads(line)
    assert 'sole supplied note' in request['question']
    if not latch.exists():
        latch.touch()
        os._exit(63)
    print(json.dumps({'answer':'[1]'}),flush=True)
"""
        with TemporaryDirectory() as raw:
            root=Path(raw)
            state=State(root/'state.sqlite')
            win=create_recall_engine(root/'model','win32')
            self.assertIsInstance(win,ChatProcess)
            win.close()
            process=ChatProcess(None,command=[sys.executable,'-I','-c',crashing_child,str(root/'crash')])
            worker=RecallWorkers(state,'project','chat',process)
            listener=Reception(state,'project','chat',None,recall_workers=worker)
            try:
                listener.submit('Remember for this chat that the orchid sample is violet.').result(timeout=2)
                first=listener.submit('Recall saved notes about orchid.').result(timeout=8)
                self.assertIn('the orchid sample is violet',first)
                self.assertIn('recall model stopped',first)
                self.assertIsNone(process._child)
                retry=listener.submit('Recall saved notes about orchid.').result(timeout=8)
                self.assertIn('the orchid sample is violet',retry)
                self.assertNotIn('model stopped',retry)
                reports=state.history('project','chat')
                self.assertEqual([x['state'] for x in reports],['answered']*3)
                self.assertEqual(len(state.list_work('project','chat')),0)
            finally:
                listener.close()
                process.close()
