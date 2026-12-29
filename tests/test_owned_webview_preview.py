"""Output validation for the packaged offline browser, without a live browser."""
import unittest

from deepthort_local.owned_webview_preview import verify_result

RECEIPT = dict(source_commit=None, runtime_version='131.0.2903.86',
               observed_text='Preview length: 42 seconds', embedded_webview2=True,
               owned_offline_fixture=True, separate_profile=True,
               personal_tabs_used=False, from_cobble_chat=False,
               full_browser_feature_verified=False)


class OfflineWebViewReceiptTests(unittest.TestCase):
    def test_just_the_expected_diagnostic(self):
        self.assertEqual(verify_result(RECEIPT), RECEIPT['observed_text'])

    def test_reject_claims_beyond_host_diagnostic(self):
        for key, value in (('external_url', 'https://example.invalid'),
                           ('observed_text', 'Preview length: 24 seconds'),
                           ('embedded_webview2', 1), ('personal_tabs_used', True),
                           ('source_commit', 'a' * 40), ('from_cobble_chat', True),
                           ('runtime_version', 'mocked'),
                           ('full_browser_feature_verified', True)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                verify_result(dict(RECEIPT, **{key: value}))
        with self.assertRaises(ValueError):
            verify_result({})


class OfflineWebViewLifecycleTests(unittest.TestCase):
    """Track filesystem and child cleanup without simulating a passing Windows run."""

    def setUp(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from deepthort_local import triad_job
        from deepthort_local.owned_webview_payload import HOST, PREFIX

        self.job = triad_job
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.state = self.root / 'state'
        self.exe = self.root / PREFIX / (HOST + '.exe')
        self.exe.parent.mkdir(parents=True)
        self.exe.touch()

    def _exercise(self, *, cancel=False, leak=False):
        from contextlib import contextmanager
        import json
        from pathlib import Path
        from unittest.mock import patch
        from deepthort_local import owned_webview_preview as preview

        events = []

        class Child:
            def __call__(self):
                return cancel

            def member(self, pid):
                return pid == 101

            def code(self):
                return 0

        @contextmanager
        def child_server(command, cwd, output):
            self.assertEqual(command, [str(self.exe), '--owned-offline'])
            self.assertEqual(Path(cwd).parent, self.state)
            events.append('start')
            if leak:
                (Path(cwd) / 'cobble-webview-incomplete').mkdir()
            output.write_text(json.dumps(RECEIPT), encoding='utf-8')
            try:
                yield 101, Child()
            finally:
                if leak:
                    self.assertTrue((Path(cwd) / 'cobble-webview-incomplete').is_dir())
                events.append('closed')

        with patch.object(preview.sys, 'platform', 'win32'), patch.object(
                self.job, 'verify_root_cap') as cap, patch.object(
                    self.job, 'child_server', child_server):
            if cancel:
                with self.assertRaisesRegex(RuntimeError, 'cancelled'):
                    preview.render(self.root, self.state, lambda: cancel and bool(events))
            else:
                self.assertEqual(preview.render(self.root, self.state), RECEIPT['observed_text'])
        cap.assert_called_once_with(include_cpu=True)
        self.assertEqual(events, ['start', 'closed'])
        self.assertEqual(list(self.state.iterdir()), [])

    def test_cancellation_unwinds_child_and_temporary_state(self):
        self._exercise(cancel=True)

    def test_parent_removes_profile_only_after_child_context_closes(self):
        self._exercise(leak=True)

    def test_use_verified_output_and_clean_up_the_output_directory(self):
        self._exercise()

    def test_does_not_report_success_if_temporary_profile_cleanup_fails(self):
        from contextlib import contextmanager
        from unittest.mock import patch
        from deepthort_local import browser_devtools

        @contextmanager
        def retain_profile(*, prefix, dir):
            scratch = dir / (prefix + 'fixture')
            scratch.mkdir()
            yield str(scratch)

        with patch.object(browser_devtools, 'disposable_browser_directory', retain_profile):
            with self.assertRaisesRegex(RuntimeError, 'cleanup did not complete'):
                self._exercise(leak=True)
