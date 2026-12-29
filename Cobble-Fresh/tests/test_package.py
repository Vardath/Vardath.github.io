from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import hashlib
import json
import os
import subprocess
import sys

class Package(TestCase):
    def test_assembled_archives_have_identical_bytes_and_readable_source_identity(self):
        with TemporaryDirectory() as temp:
            directory=Path(temp)
            out1,out2=(directory/x for x in ('first.pyz','second.pyz'))
            script=Path(__file__).resolve().parents[1]/'installer'/'package_app.py'
            commit='7'*40
            env=dict(os.environ,GITHUB_SHA=commit)
            for choice in (out1,out2):
                subprocess.run([sys.executable,script,choice],check=True,env=env,timeout=10)
            self.assertEqual(hashlib.sha256(out1.read_bytes()).hexdigest(),hashlib.sha256(out2.read_bytes()).hexdigest())
            reply=subprocess.check_output([sys.executable,out1,'--build-info'],text=True,timeout=10)
            info=json.loads(reply)
            self.assertEqual(info['source_commit'],commit)
            self.assertEqual(len(info['app_source_sha256']),64)
            self.assertGreater(info['runtime_source_files'],0)
