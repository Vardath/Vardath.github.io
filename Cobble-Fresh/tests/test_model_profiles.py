import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from cobble.model_profiles import PROFILES, inventory, provisioned


class Profiles(unittest.TestCase):
    def test_plain_roles_share_weights_without_false_availability(self):
        with TemporaryDirectory() as name:
            root=Path(name)
            capabilities={r['profile']:r for r in inventory(root)}
            self.assertEqual(len(capabilities),4)
            self.assertEqual(set(capabilities['technical']['roles']),{'document_worker','planning','implementation'})
            self.assertTrue(capabilities['vision']['wired_in_slice'])
            self.assertFalse(capabilities['recall']['wired_in_slice'])
            self.assertTrue(all(not row['local_receipt_matches'] for row in capabilities.values()))
            p=PROFILES['technical']
            directory=root/'models'/p.directory
            directory.mkdir(parents=True)
            (directory/'source-receipt.json').write_text(json.dumps(dict(repo=p.repository,revision=p.revision)))
            (directory/'openvino_model.xml').touch()
            (directory/'openvino_model.bin').write_bytes(b'Incomplete')
            self.assertIsNone(provisioned(root,'technical'))
