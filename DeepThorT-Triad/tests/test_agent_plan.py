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

if __name__=='__main__':unittest.main()
