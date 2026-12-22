"""Continuation must preserve earlier order and use precisely the first setup."""
import unittest
from pathlib import Path
from ci_secondary_provision import ROLES

class ContinuationTests(unittest.TestCase):
    def test_continuation_is_ordered_and_hashed(self):
        workflow=Path(__file__).resolve().parents[2]/'.github/workflows/cobble-original-setup.yml'
        main,continuation=workflow.read_text().split('  continue-installed-capability-tests:\n')
        self.assertIn('needs: clean-setup-and-boot',continuation)
        self.assertNotIn('if: always()',continuation)
        self.assertEqual(main.count('name: Cobble-original-test-only-exact-setup-handoff'),1)
        self.assertEqual(continuation.count('name: Cobble-original-test-only-exact-setup-handoff'),1)
        self.assertIn('Cobble-Setup.exe',main)
        self.assertIn('retention-days: 1',main)
        self.assertIn('Get-FileHash -LiteralPath $setup -Algorithm SHA256',continuation)
        self.assertIn('Provision exact continuation roles under the existing resource caps',continuation)
        self.assertEqual(ROLES,('janus','implementation','sentinel'))
        previous=0
        for marker in ('Verify contrasting scene drafts','Independently audit the actual scene drafts',
                     'Install and exercise original desktop document','Verify installed native creative instrument',
                     'Verify installed native unfamiliar tool','Verify installed native planner creates playable Godot grid',
                     'Verify installed native instrument design','Verify installed native acoustic bank'):
            current=continuation.index(marker)
            self.assertGreater(current,previous)
            previous=current
if __name__=='__main__':unittest.main()
