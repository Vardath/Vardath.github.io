from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase

from cobble.reception import Reception
from cobble.state import State


class InstallerStatusTest(TestCase):
    def test_status_uses_scoped_installation_evidence_and_detects_changed_file(self):
        with TemporaryDirectory() as name:
            root=Path(name).resolve()
            db=State(root/'state.sqlite')
            receiver=Reception(db,'demo','chat',None,work=SimpleNamespace(formula=SimpleNamespace(root=root)))
            other=Reception(db,'other','chat',None)
            try:
                token=db.register_work('demo','chat','Build a Windows installer.',1,installer_path='test/test-Setup.exe')
                waiting=receiver.submit("Where's my installer?").result()
                self.assertIn(f'Job #{token} is queued',waiting)
                self.assertIn('No verified installer',other.submit("Where is my installer?").result())
                lease=db.claim_work(token)
                db.progress(token,'running','waiting_verification','Probed the installer.',1,lease=lease)
                payload=b'controlled exact installer bytes'
                path=root/'test'/'test-Setup.exe'
                path.parent.mkdir()
                path.write_bytes(payload)
                db.progress(token,'waiting_verification','complete','Verified.',1,
                            installer_receipt=(sha256(payload).hexdigest(),len(payload)))
                ready=receiver.submit("Where's my installer?").result()
                self.assertIn('has a verified installer',ready)
                self.assertIn(str(path),ready)
                path.write_bytes(b'X' * len(payload))
                self.assertIn("can't verify the saved file",receiver.submit('Where is the installer?').result())
                self.assertEqual(len(db.list_work('demo','chat')),1)
            finally:
                receiver._chat_pool.shutdown()
                receiver._recall_pool.shutdown()
                other.close()
