import unittest
from types import SimpleNamespace
from importlib.metadata import PackageNotFoundError
from deepthort_local.intelligence_mode_identity import scoped_identity

def pin(name,version,marker=''):
    return name+'=='+version+marker+' --hash=sha256:'+'a'*64+'\n'

class ScopedIdentityTests(unittest.TestCase):
    def setUp(self):
        self.lock=pin('sqlite-vec','0.1.9')+pin('other','1.0')+pin('helper','2.0',' ; python_version >= "3.11"')
        self.packages={'sqlite-vec':SimpleNamespace(version='0.1.9',requires=['helper>=2; python_version >= "3.11"']),
                       'helper':SimpleNamespace(version='2.0',requires=[])}
    def dist(self,name):
        if name not in self.packages:raise PackageNotFoundError(name)
        return self.packages[name]
    def identity(self,source=None,minor='3.11'):
        return scoped_identity('--vector-search',self.lock if source is None else source,
                               distribution=self.dist,environment={'python_version':minor})
    def test_unrelated_missing_dependency_does_not_change_identity(self):
        first=self.identity()
        self.assertEqual(first['status'],'metadata_consistent')
        self.assertEqual(set(first['packages']),{'sqlite-vec','helper'})
        self.assertEqual(first,self.identity(self.lock+pin('another','7.0')))
        self.assertNotIn('ready',first)
    def test_relevant_change_invalidates_identity(self):
        self.packages['helper'].version='2.1'
        self.assertEqual(self.identity()['status'],'inconsistent')
        del self.packages['helper']
        self.assertEqual(self.identity()['issues'][0]['status'],'missing')
        self.assertEqual(self.identity(minor='3.10')['status'],'metadata_consistent')
    def test_pin_and_hash_changes_are_not_silently_accepted(self):
        first=self.identity()['identity_sha256']
        self.assertNotEqual(first,self.identity(self.lock.replace('a'*64,'b'*64))['identity_sha256'])
        self.assertEqual(self.identity(self.lock+pin('sqlite-vec','0.1.9'))['status'],'inconsistent')
        self.assertEqual(self.identity(self.lock.replace('a'*64,'broken'))['status'],'inconsistent')
    def test_unknown_mode(self):
        with self.assertRaises(ValueError):
            scoped_identity('--unknown',self.lock,distribution=self.dist)
