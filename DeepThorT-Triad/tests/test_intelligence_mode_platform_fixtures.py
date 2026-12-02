import unittest
from contextlib import contextmanager
from unittest.mock import patch
from deepthort_local import intelligence_mode_platform_fixtures as fixtures

@contextmanager
def windows():
    yield {'pid':1,'top':10,'chain':[{'handle':11,'parent':10,'control_id':101},{'handle':12,'parent':11,'control_id':102}]}

@contextmanager
def browser(root):
    yield {'port':12345,'path':'/fixture','rows':fixtures.ROWS}

class PlatformProfileTests(unittest.TestCase):
    def test_dispatch(self):
        with patch.object(fixtures,'controls') as controls,patch.object(fixtures,'browser') as browser:
            for mode in fixtures.PROFILES:
                self.assertEqual(fixtures.run_fixture(mode),{'mode':mode,'status':'passed','fixture_only':True})
            controls.assert_called_once_with();browser.assert_called_once_with()
            with self.assertRaises(ValueError):fixtures.run_fixture('--unknown')
    def test_wrong_control_rejected(self):
        with patch.object(fixtures,'windows_target',windows),patch('deepthort_local.intelligence_windows_controls.solve',return_value={'matches':True}):
            with self.assertRaisesRegex(RuntimeError,'disagrees'):fixtures.controls()
    def test_control_positive_and_negative(self):
        with patch.object(fixtures,'windows_target',windows),patch('deepthort_local.intelligence_windows_controls.solve',side_effect=[{'matches':True},{'matches':False}]) as solve:
            fixtures.controls()
            self.assertEqual(solve.call_count,2)
            self.assertEqual(solve.call_args.kwargs['chain'][-1]['control_id'],103)
    def test_browser_receipt(self):
        result={'backend':'playwright','controls_filled':2,'dom_values_verified':True,'native_browser_input_used':True,
                'accessible_labels_verified':True,'submitted':False,'live_website_filled':False,'external_site_tested':False,
                'version':dict.fromkeys(('protocolVersion','product','revision','jsVersion'),'test')}
        self.assertTrue(fixtures.browser_result(result,2))
        for key in ('submitted','live_website_filled','external_site_tested'):
            self.assertFalse(fixtures.browser_result(dict(result,**{key:True}),2))
        self.assertFalse(fixtures.browser_result(dict(result,controls_filled=True),1))
        with patch.object(fixtures,'browser_target',browser),patch('deepthort_local.intelligence_browser_replay.solve',return_value=dict(result,submitted=True)):
            with self.assertRaisesRegex(RuntimeError,'disagrees'):fixtures.browser()
    def test_missing_browser_not_success(self):
        with patch('deepthort_local.browser_devtools.runtime',side_effect=ValueError('missing')):
            with self.assertRaisesRegex(RuntimeError,'Installed Chrome or Edge'):
                with fixtures.browser_target('.'):pass
