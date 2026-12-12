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

    def test_unavailable_watches_do_not_starve_other_files_or_lose_last_digest(self):
        with TemporaryDirectory() as raw:
            root=Path(raw)
            store=State(root/'db.sqlite')
            watcher=FileWatcher(store,'project','chat',root)
            targets=[root/f'watch-{n:02d}.txt' for n in range(26)]
            for path in targets:
                path.write_text('original',encoding='ascii')
                self.assertIn('content changes',watcher.enqueue(f'Notify me when "{path.name}" changes.'))
            for path in targets[:24]:
                path.unlink()
                path.mkdir()
            targets[-1].write_text('changed',encoding='ascii')
            self.assertEqual(watcher.check(),())
            self.assertEqual(watcher.check(),('File content changed: watch-25.txt.',))
            targets[0].rmdir()
            targets[0].write_text('now available',encoding='ascii')
            changes=watcher.check()+watcher.check()
            self.assertEqual(changes,('File content changed: watch-00.txt.',))
            self.assertEqual(watcher.check()+watcher.check(),())
            self.assertEqual([row['response'] for row in store.history('project','chat')],
                             ['File content changed: watch-25.txt.','File content changed: watch-00.txt.'])
