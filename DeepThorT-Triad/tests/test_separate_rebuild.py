import tempfile
import unittest
from pathlib import Path
from deepthort_local.separate_rebuild import request,destination
from deepthort_local.github_self_workspace import linked

EXACT=r'examine the app code in d:\Cobble, identify areas for improvement and follow all potential workflows to see if you can improve them, make a new folder called d:\CobbleUpgraded and rebuild the app there with the upgrades and improvements and fixes'

class SeparateRebuildTests(unittest.TestCase):
    def test_explicit_request_preserves_both_paths(self):
        self.assertEqual(request(EXACT),(r'd:\Cobble',r'd:\CobbleUpgraded'))
        self.assertIsNone(request('Tell me how to '+EXACT))
        self.assertIsNone(request(EXACT.replace('CobbleUpgraded','Cobble')))
        self.assertIsNone(request(EXACT.replace('CobbleUpgraded',r'Elsewhere\Cobble')))
        self.assertIsNone(request(EXACT.replace('CobbleUpgraded','AUX')))

    def test_installed_trace_audit_next_use_and_remake_wording(self):
        brief=(r'examine d:\Cobble and the app it contains including all documentation. '
               'next identify any problems in the app, follow all workflows and find any errors, '
               r'next use d:\CobbleUpgraded and remake the app but better, it is an autonomous '
               'development app, it should be capable of making entire games and programs from a prompt '
               'input, upgrade the interface, I want a sleek modern look and a real dragon lattice border with colour change options')
        self.assertEqual(request(brief),(r'd:\Cobble',r'd:\CobbleUpgraded'))
        self.assertIsNone(request(brief.replace(r'd:\CobbleUpgraded',r'e:\CobbleUpgraded')))
        self.assertIsNone(request(brief.replace('and remake','and do not remake')))
        self.assertIsNone(request('Explain how to '+brief))

    def test_trace_accepts_existing_named_checkout_phrasing(self):
        brief=(r'examine d:\Cobble, read its documentation, learn its code and workflows, identify problems and blocks to work, '
               r'create a new folder called d:\CobbleUpgraded or use that one if it exists, rebuild the app from scratch in that folder but upgraded and working')
        self.assertEqual(request(brief),(r'd:\Cobble',r'd:\CobbleUpgraded'))

    def test_validated_sibling_is_unmodified_until_worker_creates_it(self):
        with tempfile.TemporaryDirectory() as folder:
            base=Path(folder)
            root=base/'Cobble'
            root.mkdir();(root/'protected.txt').write_text('do not modify')
            target=base/'CobbleUpgraded'
            self.assertEqual(destination(root,root,target,linked=linked),target)
            self.assertFalse(target.exists())
            target.mkdir()
            (target/'existing.txt').write_text('keep me')
            with self.assertRaisesRegex(ValueError,'new or empty'):
                destination(root,root,target,linked=linked)
            self.assertEqual((target/'existing.txt').read_text(),'keep me')
            with self.assertRaises(ValueError):destination(root,root,root/'nested',linked=linked)
