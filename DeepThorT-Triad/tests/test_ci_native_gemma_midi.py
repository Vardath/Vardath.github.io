import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from ci_native_gemma_midi import hosted_paths


class HostedGemmaGuardTests(unittest.TestCase):
    def test_exact_build_in_disposable_host_only(self):
        with TemporaryDirectory() as temp, TemporaryDirectory() as exterior:
            work=Path(temp)
            build=work/'Build-receipt.json'
            proof=work/'Gemma-proof.json'
            build.write_text(json.dumps({'source_commit':'a'*40,'setup_sha256':'b'*64}),encoding='utf-8')
            env={'GITHUB_ACTIONS':'true','RUNNER_TEMP':temp,'GITHUB_SHA':'a'*40}
            record,b,p=hosted_paths(work,build,proof,env=env,platform='win32')
            self.assertEqual((record['source_commit'],b,p),('a'*40,build.resolve(),proof.resolve()))
            with self.assertRaises(RuntimeError):
                hosted_paths(work,build,proof,env=env,platform='linux')
            with self.assertRaises(ValueError):
                hosted_paths(exterior,build,proof,env=env,platform='win32')
            with self.assertRaises(ValueError):
                hosted_paths(work,build,Path(exterior)/'outside.json',env=env,platform='win32')
            with self.assertRaises(ValueError):
                hosted_paths(work,build,proof,env=dict(env,GITHUB_SHA='c'*40),platform='win32')
            proof.touch()
            with self.assertRaises(ValueError):
                hosted_paths(work,build,proof,env=env,platform='win32')
