from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from cobble.file_watch import FileWatcher
from cobble.state import State

class FileWatch(unittest.TestCase):
    def test_reopen_contents_checked_without_duplicate(self):
        with TemporaryDirectory() as raw:
            p=Path(raw); s=State(p/'db.sqlite'); f=p/'report.txt'
            f.write_text('same')
            a=FileWatcher(s,'project','chat',p)
            self.assertIn('check report.txt',a.enqueue('Tell me when report.txt changes.'))
            self.assertEqual(a.check(),())
            f.write_text('same')
            self.assertEqual(a.check(),())
            f.write_text('changed')
            b=FileWatcher(State(s.filename),'project','chat',p)
            self.assertEqual(b.check(),('File content changed: report.txt.',))
            self.assertEqual(a.check(),())
            self.assertEqual(FileWatcher(s,'other','chat',p).check(),())
            a.enqueue('Stop watching report.txt.')
            f.write_text('new change')
            self.assertEqual(b.check(),())
            self.assertEqual(len(s.history('project','chat')),1)

    def test_rejects_escape_and_links(self):
        with TemporaryDirectory() as raw:
            p=Path(raw); a=FileWatcher(State(p/'db.sqlite'),'p','c',p)
            self.assertIn('No file watch',a.enqueue('Tell me when ../sensitive.txt changes.'))
            link=p/'link.txt'
            link.symlink_to('/tmp')
            self.assertIn('No file watch',a.enqueue('Tell me when link.txt changes.'))
