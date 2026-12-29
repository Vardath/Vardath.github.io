import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from full_acceptance import assess,file_sha,SCENARIOS


class FullGate(unittest.TestCase):
    def test_missing_or_wrong_build_cannot_be_ready(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            artifact=root/'setup.exe'
            artifact.write_bytes(b'not a release, synthetic gate fixture only')
            evidence=root/'evidence'
            evidence.mkdir()
            digest=file_sha(artifact)
            for scenario in SCENARIOS:
                data={'scenario':scenario,'actor':'trusted_scenario_harness','system':'windows-native',
                      'success':True,'installer_sha256':digest,'source_commit':'a'*40,'brief_sha256':'b'*64,
                      'observations':['synthetic observation for guard test only']}
                (evidence/(scenario+'.json')).write_text(json.dumps(data))
            self.assertTrue(assess(artifact,'b'*64,'a'*40,evidence)['full_commissioning_ready'])
            (evidence/'A.json').unlink()
            report=assess(artifact,'b'*64,'a'*40,evidence)
            self.assertFalse(report['full_commissioning_ready'])
            self.assertEqual(report['verified_count'],14)
            artifact.write_bytes(b'different build')
            self.assertEqual(assess(artifact,'b'*64,'a'*40,evidence)['verified_count'],0)
