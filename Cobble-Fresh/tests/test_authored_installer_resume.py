"""A source-free installer may resume its own original, never a different one."""
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from cobble.python_package import PythonPackager
from cobble.state import State

REQUEST=('Build a Windows records app called "Workshop Stock" with text Part, '
         'integer Count (0 to 90), choice Shelf (Main|Overflow). And make an installer.')


class InstallerResume(unittest.TestCase):
    def test_resume_uses_same_request_state_and_only_unpublished_scope(self):
        with TemporaryDirectory() as directory:
            root=Path(directory).resolve()
            state=State(root/'state.sqlite')
            compiler=root/'zig.exe'
            compiler.touch()
            with patch('cobble.python_package.suitable_runtime',return_value=root), patch(
                    'cobble.tool_installer.configured_nsis',return_value=root/'makensis.exe'):
                first=PythonPackager(state,'project','owner',root,compiler)
                initial=[]
                first._schedule_linked=lambda token,*work:initial.append((token,work))
                result=first.enqueue(REQUEST)
                assert initial and result.work_id==initial[0][0]
                token=result.work_id
                lease=state.claim_work(token)
                self.assertTrue(lease)
                first.close()
                self.assertEqual(state.detect_expired('project','owner',clock=lambda:time.time()+7200),(token,))
                reopened=State(root/'state.sqlite')
                other=PythonPackager(reopened,'project','other',root,compiler)
                self.assertFalse(other.can_continue(token))
                other.close()
                retry=PythonPackager(reopened,'project','owner',root,compiler)
                restored=[]
                retry._schedule_linked=lambda job,*work:bool(restored.append((job,work)) is None)
                try:
                    self.assertTrue(retry.can_continue(token))
                    target=root/'workshop_stock'
                    target.mkdir()
                    sentinel=target/'keep.txt'
                    sentinel.write_text('existing',encoding='utf-8')
                    self.assertFalse(retry.continue_job(token))
                    self.assertEqual(sentinel.read_text(encoding='utf-8'),'existing')
                    sentinel.unlink()
                    target.rmdir()
                    with reopened.db() as db:
                        initial_plan=db.execute(
                            'SELECT plan FROM authored_installer_plans WHERE work_id=?',(token,)).fetchone()[0]
                        db.execute('UPDATE authored_installer_plans SET plan=? WHERE work_id=?',(b'{}',token))
                    self.assertFalse(retry.continue_job(token))
                    with reopened.db() as db:
                        db.execute('UPDATE authored_installer_plans SET plan=? WHERE work_id=?',(initial_plan,token))
                    self.assertTrue(retry.continue_job(token))
                    self.assertEqual(restored,initial)
                    self.assertEqual(len(reopened.list_work('project','owner')),1)
                    self.assertEqual(reopened.latest_work('project','owner',token)['state'],'queued')
                finally:
                    retry.close()
