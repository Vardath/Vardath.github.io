import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile
from cobble.state import State

class Diagnostics(unittest.TestCase):
    def test_explicit_conversation_inclusion_and_scoped_events(self):
        with TemporaryDirectory() as name:
            root=Path(name)
            state=State(root/'state.sqlite')
            token=state.add_chat('public','main','Include only when requested')
            state.finish_chat(token,'Local answer; password: "worker-demo-secret"')
            state.add_chat('secret','main','Must not be in the archive')
            job=state.register_work('public','main','Actual request',1)
            lease=state.claim_work(job)
            state.progress(job,'running','waiting_verification',r'Verified one file. Folder: C:\Users\FixtureOwner\private. Authorization: Bearer fixture-sensitive-value',1,lease=lease)
            plain=root/'plain.zip'
            result=state.export_diagnostics('public','main',plain)
            self.assertEqual((result['event_count'],result['conversation_turns']),(5,0))
            with ZipFile(plain) as z:
                self.assertNotIn('conversations.jsonl',z.namelist())
                values=[json.loads(line) for line in z.read('events.jsonl').splitlines()]
                self.assertEqual([r['kind'] for r in values],
                                 ['chat_received','chat_result','work_created','work_progress','work_progress'])
                self.assertNotIn('detail',values[-1])
                self.assertNotIn('detail',json.loads(z.read('work.jsonl')))
                self.assertNotIn(b'FixtureOwner',z.read('events.jsonl')+z.read('work.jsonl'))
                self.assertEqual(json.loads(z.read('manifest.json'))['mode'],'support_metadata')
                self.assertTrue(all(v['time_utc'].endswith('Z') for v in values))
            with self.assertRaises(FileExistsError):
                state.export_diagnostics('public','main',plain,include_conversation=True)
            private=root/'private.zip'
            state.export_diagnostics('public','main',private,include_conversation=True)
            with ZipFile(private) as z:
                retained=z.read('conversations.jsonl')
                self.assertIn(b'Include only when requested',retained)
                self.assertNotIn(b'Must not be in the archive',retained)
                self.assertNotIn(b'worker-demo-secret',retained)
                self.assertIn(b'credential removed',retained)
                self.assertIn(b'Verified one file',z.read('events.jsonl'))
                self.assertNotIn(b'fixture-sensitive-value',z.read('events.jsonl')+z.read('work.jsonl'))
                self.assertEqual(json.loads(z.read('manifest.json'))['mode'],'private_workflow')
