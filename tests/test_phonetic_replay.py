from hashlib import sha256
import os,sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from deepthort_local.phonetic_replay import _canonical_result, _stage, replay


class Replay(TestCase):
    def test_windows_writers_can_only_change_uniform_line_endings(self):
        raw=b'{\n  "score": 7,\n  "literal": "\\r\\n"\n}'
        windows=raw.replace(b'\n',b'\r\n')
        self.assertEqual(_canonical_result(raw),raw)
        self.assertNotEqual(sha256(windows).digest(),sha256(raw).digest())
        self.assertEqual(sha256(_canonical_result(windows)).digest(),sha256(raw).digest())
        self.assertNotEqual(_canonical_result(windows.replace(b'7',b'8')),raw)
        for invalid in (raw.replace(b'\n',b'\r\n',1),raw.replace(b'\n',b'\r',1)):
            with self.assertRaises(ValueError):
                _canonical_result(invalid)

    def test_refuses_changed_script_before_any_execution(self):
        with TemporaryDirectory() as tmp:
            # Windows TEMP may use an 8.3 alias. The fixture must pass the
            # production canonical, ordinary path guard before testing hashes.
            root=Path(tmp).resolve()
            (root/'tools').mkdir()
            (root/'tools'/'test_original_language_origin_hypothesis.py').write_text(
                'raise RuntimeError("do not execute")',encoding='utf-8')
            # This isolated source-integrity fixture is run by uncapped
            # preflight. Substitute the runtime lookup only, never execution
            # or the actual source validation. Installed native replay still
            # requires the existing Windows Job Object.
            with (patch('deepthort_local.phonetic_replay._python',return_value=sys.executable) as runtime,
                  patch('deepthort_local.phonetic_replay.subprocess.Popen') as runner):
                with self.assertRaisesRegex(ValueError,'reviewed website version'):
                    replay(root)
                runtime.assert_called_once()
                runner.assert_not_called()

    def test_native_windows_runtime_refuses_missing_cap_before_any_execution(self):
        if os.name!='nt':self.skipTest('Requires Windows native Job Object policy')
        from deepthort_local.phonetic_replay import _python
        with patch('deepthort_local.triad_job.verify_root_cap',side_effect=RuntimeError('missing cap')) as guard:
            with self.assertRaisesRegex(RuntimeError,'missing cap'):_python()
            guard.assert_called_once_with(include_cpu=True)

    def test_cancellation_is_checked_before_staging(self):
        with patch('deepthort_local.phonetic_replay._stage') as stage:
            with self.assertRaises(InterruptedError):
                replay('unused',cancelled=lambda:True)
            stage.assert_not_called()

    def test_reviewed_bytes_are_copied_exactly_not_executed_at_source(self):
        with TemporaryDirectory() as source, TemporaryDirectory() as scratch:
            source=Path(source).resolve();scratch=Path(scratch).resolve()
            path=source/'tools'/'example.py'
            path.parent.mkdir()
            raw=b'# Synthetic reviewed script\n'
            path.write_bytes(raw)
            with patch.dict('deepthort_local.phonetic_replay.INPUTS',
                            {'tools/example.py':(100,sha256(raw).hexdigest())},clear=True):
                self.assertEqual(_stage(source,scratch),{'tools/example.py':sha256(raw).hexdigest()})
            self.assertEqual((Path(scratch)/'tools/example.py').read_bytes(),raw)
            self.assertEqual(path.read_bytes(),raw)


class ChatReplay(TestCase):
    def test_intent_does_not_treat_questions_paths_or_negation_as_work(self):
        from deepthort_local.phonetic_replay import intent
        self.assertEqual(intent('Can you please run the Vardath website phonetics benchmark?'),'run')
        self.assertEqual(intent('Cancel the Vardath website phonetics test.'),'cancel')
        for text in ('How do I run the Vardath website phonetics benchmark?',
                     'Do not run the Vardath website phonetics test',
                     'Run the Vardath website phonetics test from D:/scripts',
                     'Run the Vardath website phonetics test and publish results'):
            self.assertIsNone(intent(text),text)

    def test_send_routes_fixed_fixture_away_from_model_and_persists_result(self):
        from functools import partial
        from queue import Queue
        from types import SimpleNamespace
        from unittest.mock import Mock
        import desktop_app
        from deepthort_local.conversation_workflow import ConversationStore
        from deepthort_local.phonetic_replay import BASELINE
        UI=desktop_app.DeepThorTDesktop
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            saved=ConversationStore(root/'turns.sqlite3')
            prompt='Run the Vardath website phonetics test'
            app=SimpleNamespace(current_chat='request',_project_key=lambda:str(root),
                  conversations=saved,input=Mock(),_quitting=False,_reload_chat=Mock(),events=Queue(),
                  imported_spec_source=None,attachments=[],status=Mock())
            app._direct_chat_notice=partial(UI._direct_chat_notice,app)
            app._clear_imported_specification=Mock()
            app.after=Mock();app._handle_events=Mock()
            def replay(directory, *, stage,cancelled):
                self.assertEqual(directory,str(root))
                self.assertFalse(cancelled())
                stage('Verified fixture stage')
                return dict(shards=20,entries=12000,profiles=348,held_out_families=143,result_sha256=BASELINE,matches_published_bytes=True)
            with (patch.object(UI,'_restart_chat_control',return_value=False),
                  patch('deepthort_local.phonetic_replay.replay',side_effect=replay) as run):
                UI._queue_input(app,'chat',prompt_override=prompt)
                app._background_phonetic_task[1].join(3)
                self.assertFalse(app._background_phonetic_task[1].is_alive())
                run.assert_called_once()
            # Production Tk pumps bounded event bursts; Windows SQLite can
            # consume the 35 ms budget on the first stage event. Exercise
            # subsequent normal pump cycles, not a forced synchronous drain.
            from time import monotonic,sleep
            app._reload_chat.side_effect=lambda:sleep(.05)  # force at least two real pump cycles
            deadline=monotonic()+3
            while monotonic()<deadline:
                UI._handle_events(app)
                row=saved.get(app._background_phonetic_task[0])
                if row['state']=='responded':break
                sleep(.01)
            self.assertEqual((row['prompt'],row['state']),(prompt,'responded'))
            self.assertIn(BASELINE,row['response'])
            self.assertIn('not language ancestry',row['response'])

    def test_cancel_uses_original_chat_and_discards_late_success(self):
        from functools import partial
        from queue import Queue
        from threading import Event
        from types import SimpleNamespace
        from unittest.mock import Mock
        import desktop_app
        from deepthort_local.conversation_workflow import ConversationStore
        UI=desktop_app.DeepThorTDesktop
        with TemporaryDirectory() as tmp:
            saved=ConversationStore(Path(tmp)/'cancel.sqlite3')
            app=SimpleNamespace(current_chat='original',_project_key=lambda:tmp,conversations=saved,
                input=Mock(),_quitting=False,_reload_chat=Mock(),events=Queue(),after=Mock(),
                _handle_events=Mock(),_clear_imported_specification=Mock(),
                imported_spec_source=None,attachments=[],status=Mock())
            app._direct_chat_notice=partial(UI._direct_chat_notice,app)
            entered,finish,saw_cancel=Event(),Event(),Event()
            def replay(directory,*,stage,cancelled):
                entered.set()
                if not finish.wait(5):raise RuntimeError('test wait expired')
                if cancelled():saw_cancel.set()
                return dict(shards=20,entries=12000,profiles=348,held_out_families=143,result_sha256='never')
            with (patch.object(UI,'_restart_chat_control',return_value=False),
                  patch('deepthort_local.phonetic_replay.replay',side_effect=replay)):
                UI._queue_input(app,'chat',prompt_override='Run Vardath website phonetics test')
                ident,work=app._background_phonetic_task
                self.assertTrue(entered.wait(2))
                app.current_chat='other'
                UI._queue_input(app,'chat',prompt_override='Cancel Vardath website phonetics test')
                self.assertEqual(saved.get(ident)['state'],'running')
                app.current_chat='original'
                UI._queue_input(app,'chat',prompt_override='Cancel Vardath website phonetics test')
                finish.set()
                work.join(2)
                self.assertTrue(saw_cancel.is_set())
            UI._handle_events(app)
            self.assertEqual(saved.get(ident)['state'],'cancelled')
            self.assertFalse(saved.get(ident).get('response'))


class ReviewedResultBasisTests(TestCase):
    def test_exact_published_and_platform_digest_are_distinct(self):
        from deepthort_local.phonetic_replay import BASELINE, WINDOWS_31216_BASELINE, result_basis
        self.assertEqual(result_basis(BASELINE,platform='linux',python_version=(3,12,16)),'published')
        self.assertEqual(result_basis(WINDOWS_31216_BASELINE,platform='win32',python_version=(3,12,16)),
                         'windows-3.12.16')
        for digest,platform,version in (
            (WINDOWS_31216_BASELINE,'linux',(3,12,16)),
            (WINDOWS_31216_BASELINE,'win32',(3,12,15)),
            (WINDOWS_31216_BASELINE[:-1]+'0','win32',(3,12,16)),
        ):
            with self.assertRaisesRegex(ValueError,'reviewed benchmark checksum'):
                result_basis(digest,platform=platform,python_version=version)
