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

    def test_browser_cleanup_retries_only_transient_sharing_locks(self):
        from unittest.mock import Mock
        from deepthort_local.browser_devtools import cleanup_browser_directory
        error=PermissionError('browser log still open')
        error.winerror=32
        directory=Mock()
        directory.cleanup.side_effect=[error,None]
        sleep=Mock()
        cleanup_browser_directory(directory,clock=Mock(side_effect=[0,0.1]),sleep=sleep)
        self.assertEqual(directory.cleanup.call_count,2)
        sleep.assert_called_once_with(.1)

    def test_browser_cleanup_never_suppresses_persistent_locks(self):
        from unittest.mock import Mock
        from deepthort_local.browser_devtools import cleanup_browser_directory
        error=PermissionError('browser profile still open')
        error.winerror=33
        directory=Mock()
        directory.cleanup.side_effect=error
        sleep=Mock()
        with self.assertRaises(PermissionError):
            cleanup_browser_directory(directory,clock=Mock(side_effect=[0,9.95,10]),sleep=sleep)
        self.assertEqual(directory.cleanup.call_count,2)
        self.assertEqual(sleep.call_count,1)

    def test_browser_cleanup_does_not_retry_unrelated_failures(self):
        from unittest.mock import Mock
        from deepthort_local.browser_devtools import cleanup_browser_directory
        error=PermissionError('access denied')
        error.winerror=5
        directory=Mock()
        directory.cleanup.side_effect=error
        sleep=Mock()
        with self.assertRaises(PermissionError):
            cleanup_browser_directory(directory,clock=lambda:0,sleep=sleep)
        directory.cleanup.assert_called_once_with()
        sleep.assert_not_called()

    def test_browser_directory_context_does_not_hide_failed_operation(self):
        from pathlib import Path
        from deepthort_local.browser_devtools import disposable_browser_directory
        with self.assertRaisesRegex(RuntimeError,'operation failed'):
            with disposable_browser_directory(prefix='triad-test-browser-') as directory:
                path=Path(directory)
                (path/'browser.log').write_text('fixture')
                raise RuntimeError('operation failed')
        self.assertFalse(path.exists())


    def test_ci_browser_admission_retries_once_after_cleanup(self):
        from ci_independent_runtime import ci_browser_target
        from unittest.mock import Mock
        events=[]
        @contextmanager
        def factory(root):
            events.append('start')
            try:
                if events.count('start')==1:raise ValueError('Browser resource bound exceeded')
                yield {'port':12345}
            finally:events.append('cleanup')
        delay=Mock(side_effect=lambda seconds:events.append('delay'))
        retry=Mock(side_effect=lambda:events.append('retry'))
        with ci_browser_target('.',factory,sleep=delay,report_retry=retry) as target:
            self.assertEqual(target,{'port':12345})
            events.append('replay')
        self.assertEqual(events,['start','cleanup','retry','delay','start','replay','cleanup'])
        delay.assert_called_once_with(3)
        retry.assert_called_once_with()

    def test_ci_browser_never_retries_replay_or_other_start_failure(self):
        from ci_independent_runtime import ci_browser_target
        from unittest.mock import Mock
        events=[]
        @contextmanager
        def factory(root):
            events.append('start')
            yield {}
        delay=Mock()
        with self.assertRaisesRegex(ValueError,'resource bound'):
            with ci_browser_target('.',factory,sleep=delay):
                raise ValueError('Browser resource bound exceeded')
        self.assertEqual(events,['start'])
        @contextmanager
        def absent(root):
            raise ValueError('Browser DevTools did not start')
            yield {}
        with self.assertRaisesRegex(ValueError,'did not start'):
            with ci_browser_target('.',absent,sleep=delay):pass
        delay.assert_not_called()

    def test_ci_browser_persistent_resource_failure_remains_failed(self):
        from ci_independent_runtime import ci_browser_target
        from unittest.mock import Mock
        events=[]
        @contextmanager
        def blocked(root):
            events.append('start')
            raise ValueError('Browser resource bound exceeded')
            yield {}
        delay=Mock()
        with self.assertRaisesRegex(ValueError,'resource bound'):
            with ci_browser_target('.',blocked,sleep=delay):self.fail('Unverified browser admitted')
        self.assertEqual(events,['start','start'])
        delay.assert_called_once_with(3)
