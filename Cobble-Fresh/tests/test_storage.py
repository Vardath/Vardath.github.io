from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from cobble.storage import DisposableStorage
from cobble.state import State

class Storage(unittest.TestCase):
    def test_requires_record_unused_flag_and_explicit_scope(self):
        with TemporaryDirectory() as raw:
            p=Path(raw); storage=DisposableStorage(State(p/'state.sqlite'),'project',p)
            scratch=storage.create('preview')
            (scratch/'scratch.txt').write_text('derived data')
            side=p/'keep.txt';side.write_text('original')
            query='Delete the disposable folder preview if it is unused.'
            self.assertIn('did not',storage.enqueue(query))
            self.assertTrue(scratch.exists())
            storage.mark_unused('preview')
            self.assertIn('Deleted the unused',storage.enqueue(query))
            self.assertFalse(scratch.exists())
            self.assertEqual(side.read_text(),'original')
            self.assertEqual(storage.usage(),({'name':'preview','state':'deleted'},))

    def test_identity_mismatch_never_deletes_files(self):
        with TemporaryDirectory() as raw:
            p=Path(raw);storage=DisposableStorage(State(p/'state.sqlite'),'p',p)
            scratch=storage.create('work')
            storage.mark_unused('work')
            (scratch/'.cobble-folder.json').write_text('{}')
            self.assertIn('did not delete',storage.enqueue('Delete disposable folder work if it is unused.'))
            self.assertTrue(scratch.is_dir())
