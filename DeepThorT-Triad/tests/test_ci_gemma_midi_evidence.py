from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from ci_gemma_midi_evidence import BRIEF, EXPECTED, REVISION, SCOPE, verify
from deepthort_local.creative_core import midi


class GemmaArtifactOracleTests(unittest.TestCase):
    def test_python_production_encoder_matches_independent_bytes(self):
        self.assertEqual(midi({'bpm':100,'notes':[[n,480] for n in [60,62,64,65]]}),EXPECTED)

    def test_fails_for_changed_bytes_even_if_reported_hash_matches(self):
        raw=bytearray(EXPECTED)
        raw[-7]-=1
        with TemporaryDirectory() as folder:
            p=Path(folder)/'score.mid'
            p.write_bytes(raw)
            receipt=self.receipt(raw)
            with self.assertRaisesRegex(ValueError,'independently checked'):
                verify(folder,receipt)

    def test_native_attestation_mandatory_and_no_whole_release_claim(self):
        with TemporaryDirectory() as folder:
            (Path(folder)/'score.mid').write_bytes(EXPECTED)
            receipt=self.receipt(EXPECTED)
            self.assertFalse(verify(folder,receipt)['whole_release_verified'])
            with self.assertRaisesRegex(ValueError,'task identity'):
                verify(folder,dict(receipt,native_inference_verified=False))
            with self.assertRaisesRegex(ValueError,'task identity'):
                verify(folder,dict(receipt,pid=True))

    @staticmethod
    def receipt(data):
        return {'revision':REVISION,'assigned_role':'multimedia','artifact':'score.mid','kind':'midi',
                'scope':SCOPE,'status':'artifact_created','pid':23,'native_inference_verified':True,
                'project_publication_authorized':False,'brief_sha256':sha256(BRIEF.encode()).hexdigest(),
                'sha256':sha256(data).hexdigest(),'notes':4,'bpm':100}
