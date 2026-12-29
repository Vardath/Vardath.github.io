import unittest
from ci_cobble_render_fixture import EXPECTED, MARKER, fixture, verify_rendered_document


class OfflineRenderFixtureTests(unittest.TestCase):
    def test_source_and_wrong_result_are_not_evidence(self):
        source = fixture('syntheticNonce01234567890')
        self.assertNotIn(EXPECTED, source)
        for payload in (source, source.replace('data-rendered="no"', 'data-rendered="yes"'),
                        '<script>document.write("' + EXPECTED + '")</script>'):
            with self.subTest(payload=payload[:90]), self.assertRaises(ValueError):
                verify_rendered_document(payload)

    def test_expected_heading_is_exact_unique_and_complete(self):
        output = f'<h1 id="{MARKER}" data-rendered="yes">{EXPECTED}</h1>'
        self.assertEqual(verify_rendered_document(output), EXPECTED)
        for invalid in (output * 2, output.removesuffix('</h1>'), output.replace('42', '24')):
            with self.assertRaises(ValueError):
                verify_rendered_document(invalid)

    def test_nonce_cannot_inject_document_content(self):
        with self.assertRaises(ValueError):
            fixture('x' * 30 + '">')


class HostedBrowserLaunchTests(__import__('unittest').TestCase):
    def test_exact_offline_page_and_no_debugging_endpoint(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from ci_cobble_owned_edge import fixture_command,hosted_output
        with TemporaryDirectory() as tmp:
            base=Path(tmp).resolve()
            env={'RUNNER_TEMP':str(base),'GITHUB_ACTIONS':'true'}
            evidence=base/'Cobble-owned-Edge-proof.json'
            self.assertEqual(hosted_output(evidence,env,'win32'),evidence)
            chat=base/'Cobble-chat-Edge-proof.json'
            self.assertEqual(hosted_output(chat,env,'win32',chat=True),chat)
            with self.assertRaises(ValueError):
                hosted_output(evidence,env,'win32',chat=True)
            chat.touch()
            with self.assertRaises(ValueError):
                hosted_output(chat,env,'win32',chat=True)
            for denied,platform in ((evidence,'linux'),(base/'unexpected.json','win32')):
                with self.assertRaises(ValueError):hosted_output(denied,env,platform)
            page=base/'owned-fixture.html'
            args=fixture_command('msedge.exe',base/'fresh-profile',page)
            self.assertEqual(args[-2:],['--dump-dom',page.as_uri()])
            self.assertIn('--user-data-dir='+str(base/'fresh-profile'),args)
            self.assertTrue(any(a.startswith('--proxy-server=http://127.0.0.1:') for a in args))
            self.assertFalse(any(a.startswith('--remote-debugging-') for a in args))


class BrowserChatIntentTests(__import__('unittest').TestCase):
    def test_exact_offline_diagnostic_never_takes_a_url_or_compound_request(self):
        from deepthort_local.owned_browser_preview import intent
        self.assertEqual(intent('Test the background browser.'),'test')
        self.assertEqual(intent('Test the built-in browser.'),'test_embedded')
        self.assertEqual(intent('Cancel the built-in browser test'),'cancel')
        self.assertEqual(intent('Cancel the background browser test'),'cancel')
        for prompt in ('Test the background browser and go to example.org',
                       'Test the built-in browser https://example.org',
                       'Test the background browser https://example.org',
                       'What is a background browser?'):
            self.assertIsNone(intent(prompt))
