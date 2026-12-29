"""Consistency checks for the same read paths on Windows and POSIX."""
import hashlib
import os
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from deepthort_local import action_guards as guards, condition_monitor, studio_inspection, studio_media
from deepthort_local.discovery_catalog import DiscoveryStore
from deepthort_local.technical_research import ResearchStore
from deepthort_local.tool_evidence import log_evidence


class FileHandleTests(unittest.TestCase):
    def test_native_id_not_compared_to_path_inode(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            path=root/'report.txt'
            data=b'evidence line\n'
            path.write_bytes(data)
            movie=root/'audio.wav'
            movie.write_bytes(data)
            digest=hashlib.sha256(data).hexdigest()

            def simulated_windows_id(stream):
                s=os.fstat(stream.fileno())
                return (s.st_dev, int(s.st_ino).to_bytes(16,'little'), s.st_size,
                        s.st_mtime_ns, s.st_ctime_ns)
            with patch.object(guards,'os',SimpleNamespace(name='nt',fstat=os.fstat)), \
                    patch.object(guards,'_windows_handle_identity',side_effect=simulated_windows_id):
                self.assertEqual(log_evidence(path,tail_bytes=5),(digest,data[-5:]))
                self.assertEqual(studio_inspection.inspect_bytes(root,path.name)['sha256'],digest)
                self.assertEqual(studio_media.read_prefix(root,movie.name,5)[2],data[:5])
                self.assertTrue(condition_monitor.observe(root,dict(kind='sha256_equals',path=path.name,value=digest))['matched'])

    def test_disagreement_between_windows_handles_is_a_real_failure(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'report.txt'
            path.write_bytes(b'evidence\n')
            a=(1,b'A'*16,9,2,3)
            b=(1,b'B'*16,9,2,3)
            with patch.object(guards,'os',SimpleNamespace(name='nt',fstat=os.fstat)), \
                    patch.object(guards,'_windows_handle_identity',side_effect=[a,a,a,b]):
                with self.assertRaisesRegex(ValueError,'Process log changed'):
                    log_evidence(path)


class DatabaseLifetimeTests(unittest.TestCase):
    def test_catalog_and_research_close_connections(self):
        with tempfile.TemporaryDirectory() as folder:
            original=sqlite3.connect
            opened=[]
            def connect(*a,**kw):
                db=original(*a,**kw)
                opened.append(db)
                return db
            with patch.object(sqlite3,'connect',side_effect=connect):
                DiscoveryStore(Path(folder)/'catalog.sqlite3')
                ResearchStore(Path(folder)/'research.sqlite3')
            try:
                self.assertGreaterEqual(len(opened),2)
                for db in opened:
                    with self.assertRaisesRegex(sqlite3.ProgrammingError,'closed'):
                        db.execute('SELECT 1')
            finally:
                for db in opened:
                    db.close()
