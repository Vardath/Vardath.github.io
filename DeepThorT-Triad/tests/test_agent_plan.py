import tempfile,unittest
from contextlib import closing
from pathlib import Path
from deepthort_local.agent_plan import parse_build_plan,PlanError,project_kind
from deepthort_local.job_queue import JobStore

class AgentPlanTests(unittest.TestCase):
 def test_original_game_is_not_x4_mod(self):
  from deepthort_local.x4_sources import x4_request_in_context
  text='Develop a fully playable, single-player, two-dimensional science-fiction game. Take conceptual inspiration from X4: Foundations and RimWorld. Develop an original universe.'
  self.assertEqual(project_kind(text),'game')
  self.assertFalse(x4_request_in_context(text))
  self.assertTrue(x4_request_in_context('Check game files',project_dir='X4Mods'))
  self.assertFalse(x4_request_in_context('Check game files',previous_prompts=[text]))
  self.assertEqual(project_kind('Develop an X4 Foundations mod for Xenon PE'),'x4')
  with tempfile.TemporaryDirectory() as td:
   self.assertEqual(parse_build_plan('{"files":[{"path":"game/main.gd","description":"Game loop"}]}',td,request=text,fragment=True)[0]['path'],'game/main.gd')
 def test_native_output_uses_actual_remaining_context(self):
  from deepthort_local.context_compaction import fit_native_output
  messages=[{'role':'system','content':'system'},{'role':'user','content':'exact request'}]
  history,count,removed,budget=fit_native_output(messages,2048,4096,lambda m:(m,2600))
  self.assertEqual(history,messages)
  self.assertEqual((count,removed,budget),(2600,0,1496))

 def test_parse_valid_and_no_escape(self):
  with tempfile.TemporaryDirectory() as td:
   result=parse_build_plan('{"files":[{"path":"src/main.py","description":"Main program"},{"path":"test_main.py","description":"Unit tests"}]}',td)
   self.assertEqual(result[0]['path'],'src/main.py')
   with self.assertRaises(PlanError):
    parse_build_plan('{"files":[{"path":"../outside.py","description":"Escape path"}]}',td)
   with self.assertRaises(PlanError):
    parse_build_plan('A nice plan',td)
 def test_persist_plan_steps_and_large_prompts(self):
  with tempfile.TemporaryDirectory() as td:
   store=JobStore(Path(td)/'queue.sqlite3')
   job=store.submit(td,'abc','build','Build a game '*1000)
   self.assertEqual(len(store.get(job)['prompt']),13000)
   store.add_plan(job,[{'path':'game.py','description':'Game loop'}])
   step=store.next_step(job)
   self.assertEqual(step['path'],'game.py')
   store.set_step(step['id'],'saved','User approved code')
   self.assertIsNone(store.next_step(job))
   self.assertEqual(JobStore(Path(td)/'queue.sqlite3').steps(job)[0]['state'],'saved')
 def test_migrate_v6(self):
  import sqlite3
  with tempfile.TemporaryDirectory() as td:
   db=Path(td)/'q.sqlite3'
   with closing(sqlite3.connect(db)) as c, c:
    c.execute('''CREATE TABLE jobs (id INTEGER PRIMARY KEY AUTOINCREMENT,project TEXT NOT NULL,chat_id TEXT NOT NULL,
       mode TEXT NOT NULL CHECK(mode IN ('chat','edit','plan')),target TEXT,prompt TEXT NOT NULL,
       state TEXT NOT NULL DEFAULT 'queued',detail TEXT NOT NULL DEFAULT 'Waiting for model',
       result TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
       updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)''')
    c.execute("INSERT INTO jobs(project,chat_id,mode,prompt) VALUES('p','c','chat','preserved')")
   store=JobStore(db)
   self.assertEqual(store.get(1)['prompt'],'preserved')
   self.assertEqual(store.submit('p','c','build','new task'),2)



class DesktopRebuildTraceRegression(unittest.TestCase):
    BRIEF=(
        r'Make the upgraded app in D:\NewApp. The old app is in D:\OldApp, '
        r'use it as reference material, I want that app but upgraded and working properly.'
        '\nIt must be able to build a game for users as one optional feature.'
    )

    def test_app_rebuild_not_classified_as_game(self):
        from deepthort_local.agent_plan import project_kind
        self.assertEqual(project_kind(self.BRIEF),'general')
        self.assertEqual(project_kind('Build an Android game with a menu.'),'android_game')

    def test_carries_previous_rejections_into_early_granite_retry(self):
        import json
        import tempfile
        from pathlib import Path
        from deepthort_local.agent_plan import PlanError
        from deepthort_local.specification_library import SpecificationIndex,generate_indexed_plan
        with tempfile.TemporaryDirectory() as td:
            project=Path(td)
            idx=SpecificationIndex(project/'sections.sqlite3')
            idx.index(11,self.BRIEF)
            for _ in range(4):
                with self.assertRaises(PlanError):
                    idx.save_response(11,self.BRIEF,0,
                        json.dumps({'files':[{'path':'D:/OldApp/launcher.py','description':'Edit the old app'}]}),
                        project=project)

            class Worker:
                def __init__(self):self.calls=[]
                def chat(self,*args,**kwargs):self.calls.append(('janus',args,kwargs));self.fail()
                def chat_as(self,role,session,prompt,*,max_tokens):
                    self.calls.append((role,prompt,max_tokens))
                    return '{"files":[{"path":"D:/OldApp/launcher.py","description":"Use old path"}]}'
            w=Worker()
            with self.assertRaisesRegex(PlanError,'failed after 5 proposals'):
                generate_indexed_plan(w,idx,11,'rebuild',self.BRIEF,project,section_attempt_limit=5)
            self.assertEqual(len(w.calls),1)
            self.assertEqual(w.calls[0][0],'implementation')
            self.assertIn('EXISTING DESKTOP APP REBUILD',w.calls[0][1])
            self.assertIn(self.BRIEF,w.calls[0][1])
            self.assertLess(w.calls[0][2],1024)
            self.assertEqual(idx.status(11,self.BRIEF)['reviewed'],0)
            with self.assertRaisesRegex(PlanError,'No build was approved'):
                generate_indexed_plan(w,idx,11,'rebuild',self.BRIEF,project,section_attempt_limit=5)
            self.assertEqual(len(w.calls),1)

    def test_dependency_archive_is_rejected_and_corrected_contract_can_resume_once(self):
        import json
        import tempfile
        from pathlib import Path
        from unittest.mock import Mock
        from deepthort_local.agent_plan import PlanError
        from deepthort_local.specification_library import SpecificationIndex,generate_indexed_plan
        brief=self.BRIEF+'\nUse the current dependency lock and documented dispositions to integrate libraries. Google API Python Client.'
        archive=json.dumps({'files':[{'path':'google-api-python-client-3.20.0.tar.gz',
                                      'description':'Third-party package archive'}]})
        lock=json.dumps({'files':[{'path':'requirements-intelligence.txt',
                                   'description':'Maintain exact reviewed library pins and hash-backed readiness'}]})
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);index=SpecificationIndex(root/'sections.sqlite3');index.index(9,brief)
            for _ in range(5):
                with self.assertRaisesRegex(PlanError,'requires a native producer'):
                    index.save_response(9,brief,0,archive,project=root)

            class Worker:
                def __init__(self,value):self.value=value;self.calls=[]
                def chat(self,session,prompt,max_tokens):self.calls.append(prompt);return self.value
                def chat_as(self,role,session,prompt,max_tokens):return self.chat(session,prompt,max_tokens)
            wrong=Worker(archive)
            with self.assertRaisesRegex(PlanError,'failed after 5 proposals'):
                generate_indexed_plan(wrong,index,9,'plan',brief,root,section_attempt_limit=5)
            self.assertEqual(len(wrong.calls),5)
            self.assertIn('DEPENDENCY INTEGRATION IS SOURCE WORK',wrong.calls[0])
            self.assertRegex(wrong.calls[0],r'Observed reference pin: google-api-python-client==[0-9.]+')
            self.assertIn(brief,wrong.calls[0])
            good=Worker(lock)
            with self.assertRaisesRegex(PlanError,'failed after 5 proposals'):
                generate_indexed_plan(good,index,9,'plan',brief,root,section_attempt_limit=5)
            self.assertEqual(good.calls,[])
            self.assertEqual(index.status(9,brief)['reviewed'],0)
            index.index(10,brief)
            for _ in range(5):
                with self.assertRaises(PlanError):
                    index.save_response(10,brief,0,archive,project=root)
            reviewer=Mock()
            _,steps=generate_indexed_plan(good,index,10,'new',brief,root,section_attempt_limit=5,reviewer=reviewer)
            reviewer.assert_called_once()
            self.assertEqual(steps[0]['path'],'requirements-intelligence.txt')
            self.assertEqual(index.status(10,brief)['reviewed'],1)
            self.assertFalse((root/'requirements-intelligence.txt').exists())


if __name__=='__main__':unittest.main()
