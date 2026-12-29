import unittest
from types import SimpleNamespace
from importlib import metadata
from deepthort_local.intelligence_shared_runtime_identity import numpy_identity
from deepthort_local.triad_profiles import RUNTIME_VERSION

class SharedRuntimeIdentityTests(unittest.TestCase):
    def setUp(self):
        self.rows={'openvino-genai':SimpleNamespace(version=RUNTIME_VERSION,requires=['openvino==2026.4.1']),
                   'openvino':SimpleNamespace(version='2026.4.1',requires=['numpy>=1.26,<2.7','unrelated-package']),
                   'numpy':SimpleNamespace(version='2.4.6',requires=[])}
    def distribution(self,name):
        if name not in self.rows:raise metadata.PackageNotFoundError(name)
        return self.rows[name]
    def check(self,req='numpy>=2.0.2'):
        return numpy_identity(req,distribution=self.distribution)
    def test_runtime_provider_and_exact_observed_version(self):
        result=self.check()
        self.assertEqual(result['status'],'metadata_consistent')
        self.assertEqual(result['packages']['numpy']['version'],'2.4.6')
        self.assertFalse(result['wheel_hash_verified'])
        self.assertFalse(result['installed_files_verified'])
        self.assertNotIn('unrelated-package',result['packages'])
    def test_both_runtime_and_operation_constraints_required(self):
        self.assertEqual(self.check('numpy<2')['status'],'incompatible')
        self.rows['numpy'].version='2.8.0'
        self.assertEqual(self.check()['status'],'incompatible')
    def test_missing_or_changed_runtime(self):
        self.rows['openvino-genai'].version='0.0.1'
        self.assertEqual(self.check()['status'],'incompatible')
        self.rows['openvino-genai'].version=RUNTIME_VERSION
        del self.rows['numpy']
        self.assertEqual(self.check()['status'],'missing')
    def test_unproven_dependency_not_accepted(self):
        self.rows['openvino'].requires=['unrelated-package']
        self.assertEqual(self.check()['status'],'unproven_runtime_dependency')
    def test_no_other_unpinned_packages(self):
        with self.assertRaises(ValueError):self.check('scipy>=1')
    def test_exact_observed_version_changes_identity(self):
        before=self.check()
        self.rows['numpy'].version='2.4.5'
        after=self.check()
        self.assertEqual(after['status'],'metadata_consistent')
        self.assertNotEqual(before,after)
