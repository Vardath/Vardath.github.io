"""Consumer regression for the existing scoped Google request builder.

No credentials, remote request or new dispatch route. Intended to run once
the independent runtime fallback is merged and the redundant gate removed.
"""
import unittest
from unittest.mock import patch
from urllib.parse import urlencode
from deepthort_local.intelligence_google import expected_query,listing_path

class IndependentGoogleConsumerTests(unittest.TestCase):
    def setUp(self):
        self.spec={'folder_id':'root','limit':7}
        self.receipt={'method':'GET','uri':'https://www.googleapis.com/drive/v3/files?'+
                      urlencode({k:v[0] for k,v in expected_query(self.spec).items()})}
    def test_missing_aggregate_does_not_skip_existing_dispatch(self):
        with patch('deepthort_local.intelligence_plugins.installed',return_value=False), \
             patch('deepthort_local.intelligence_runtime.invoke',return_value=self.receipt) as invoke:
            path,kind=listing_path(self.spec)
            self.assertEqual(kind,'google_discovery_verified')
            self.assertEqual(path,'/files?'+self.receipt['uri'].split('?',1)[1])
            self.assertEqual(invoke.call_args.args,('--google-drive-list-plan',self.spec))
    def test_independent_failure_retains_exact_reviewed_reference(self):
        with patch('deepthort_local.intelligence_plugins.installed',return_value=False), \
             patch('deepthort_local.intelligence_runtime.invoke',side_effect=ValueError('missing scoped package')):
            path,kind=listing_path(self.spec)
            self.assertEqual(kind,'reviewed_reference_sdk_unavailable')
            self.assertEqual(path,'/files?'+self.receipt['uri'].split('?',1)[1])
    def test_wrong_native_request_does_not_replace_reviewed_scope(self):
        bad=dict(self.receipt,uri=self.receipt['uri']+'&key=unexpected')
        with patch('deepthort_local.intelligence_plugins.installed',return_value=False), \
             patch('deepthort_local.intelligence_runtime.invoke',return_value=bad):
            path,kind=listing_path(self.spec)
            self.assertEqual(kind,'reviewed_reference_sdk_unavailable')
            self.assertEqual(path,'/files?'+self.receipt['uri'].split('?',1)[1])
