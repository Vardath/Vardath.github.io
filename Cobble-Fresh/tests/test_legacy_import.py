import hashlib
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from cobble.legacy_import import import_chat
from cobble.state import State

class LegacyImport(unittest.TestCase):
    def test_only_chosen_conversation_is_copied_and_work_never_resumes(self):
        with TemporaryDirectory() as directory:
            root=Path(directory); snapshot=root/'original.db'; state=State(root/'new.db')
            with sqlite3.connect(snapshot) as old:
                old.execute('CREATE TABLE conversation_requests (id INTEGER PRIMARY KEY, project,chat_id,mode,prompt,response,state,created_at)')
                old.executemany('INSERT INTO conversation_requests VALUES(?,?,?,?,?,?,?,?)',[
                    (1,'P','C','chat','Question','Answer','complete','yesterday'),
                    (2,'P','C','chat','Pending request','','pending','today'),
                    (3,'P','C','draft_plan','Private plan','','pending','today'),
                    (4,'P','unselected','chat','Unselected conversation','ignored','complete','today')])
            baseline=hashlib.sha256(snapshot.read_bytes()).hexdigest()
            args=dict(old_project='P',old_chat='C',new_project='isolated',new_chat='current')
            first=import_chat(state,snapshot,**args)
            second=import_chat(state,snapshot,**args)
            self.assertEqual((first['imported_chat_turns'],second['duplicates_skipped']),(2,2))
            turns=state.history('isolated','current')
            self.assertEqual([(t['request'],t['response']) for t in turns],[('Question','Answer'),('Pending request',None)])
            self.assertEqual(state.list_work('isolated','current'),())
            self.assertEqual(hashlib.sha256(snapshot.read_bytes()).hexdigest(),baseline)
