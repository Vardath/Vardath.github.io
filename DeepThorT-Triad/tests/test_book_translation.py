import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from deepthort_local.book_library import BookLibrary, intent, run_turn
from deepthort_local.book_translation import _fragments, _parse, target_language, translate


class Model:
    def __init__(self):
        self.cache = {}
        self.packets = []

    def completed_exchange(self, tag, prompt):
        return self.cache.get((tag, prompt))

    def chat(self, tag, prompt, **kwargs):
        source = json.loads(prompt.split('\nTRANSLATION INPUT:\n', 1)[1].split('\nCheck the required')[0])
        self.packets.append(source)
        reply = (dict(status='uncertain', draft='Traduction provisoire', note='Unknown name')
                 if 'LAST_SIGN' in source['source'] else
                 dict(status='draft', draft='Bonjour <script>inert</script>', note=''))
        result = json.dumps(reply)
        self.cache[(tag, prompt)] = result
        return result


class Translation(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = self.root / 'books.sqlite3'
        self.book = self.root / 'First.txt'
        self.book.write_text('Premier chapitre.\n' + 'A sentence by the river.\n' * 150
                             + 'LAST_SIGN <img src="https://example.invalid/private">', encoding='utf-8')
        self.prompt = 'Can you please translate this book into French?'
        self.library = BookLibrary(self.db)

    def test_exact_coverage_and_inert_side_by_side_report(self):
        model = Model()
        source_bytes = self.book.read_bytes()
        self.assertTrue(intent(self.prompt, [str(self.book)]))
        report = run_turn(self.db, model, 'work', self.prompt, [str(self.book)],
                          lambda: False, lambda _: None)
        self.assertIn('uncertain: 1; untranslated: 0', report)
        files = list((self.root / 'book-translation-drafts').glob('*'))
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0].suffix, '.html')
        html = files[0].read_text(encoding='utf-8')
        self.assertIn(hashlib.sha256(source_bytes).hexdigest(), html)
        self.assertIn('LAST_SIGN &lt;img', html)
        self.assertIn('Bonjour &lt;script&gt;inert&lt;/script&gt;', html)
        tags = []
        class Reader(HTMLParser):
            def handle_starttag(self, tag, attrs):
                tags.append(tag)
        Reader().feed(html)
        self.assertNotIn('script', tags)
        self.assertNotIn('img', tags)
        expected = [part for batch in self.library.batches('work') for row in batch
                    for _, _, part in _fragments(row['body'])]
        self.assertEqual([p['source'] for p in model.packets], expected)
        self.assertTrue(all(p['target'] == 'French' for p in model.packets))
        self.assertEqual(source_bytes, self.book.read_bytes())
        self.assertEqual(self.library.books('different-chat'), [])

    def test_cancel_and_resume_reuses_identical_finished_passes(self):
        model = Model()
        self.library.ingest('work', self.book)
        with self.assertRaises(InterruptedError):
            translate(self.library, model, 'work', 'French',
                      lambda: len(model.packets) >= 2, lambda _: None)
        completed = list(model.packets)
        self.assertEqual(len(completed), 2)
        self.assertEqual(list((self.root / 'book-translation-drafts').glob('*')), [])
        recovered = translate(self.library, model, 'work', 'French', lambda: False, lambda _: None)
        self.assertIn('untranslated: 0', recovered)
        self.assertEqual(sum(p == completed[0] for p in model.packets), 1)
        self.assertIn('LAST_SIGN', model.packets[-1]['source'])

    def test_revision_prevents_export(self):
        self.library.ingest('work', self.book)
        model = Model()
        def stage(_):
            if model.packets:
                self.book.write_text('New edition.', encoding='utf-8')
                self.library.ingest('work', self.book)
        with self.assertRaisesRegex(ValueError, 'index changed'):
            translate(self.library, model, 'work', 'French', lambda: False, stage)
        self.assertEqual(list((self.root / 'book-translation-drafts').glob('*')), [])

    def test_invalid_output_marks_untranslated_and_target_is_explicit(self):
        class Broken:
            def chat(self, *args, **kwargs):
                return 'Done.'
        self.book.write_text('A short section.', encoding='utf-8')
        self.library.ingest('work', self.book)
        report = translate(self.library, Broken(), 'work', 'French', lambda: False, lambda _: None)
        self.assertIn('untranslated: 1', report)
        self.assertIn('no fragments translated', report)
        with self.assertRaises(ValueError):
            target_language('Translate this book')
        with self.assertRaises(ValueError):
            target_language('Translate this book into French and upload it')
        with self.assertRaises(ValueError):
            target_language('Translate this book into French, then send it to German')
        with self.assertRaises(ValueError):
            _parse('{"status":"uncertain","draft":"Traduction","note":""}')
        self.assertFalse(intent('Translate Hello into French', []))

    def test_attachment_limits_scope_to_named_edition(self):
        other = self.root / 'Second.md'
        other.write_text('SENTINEL FROM UNSELECTED EDITION', encoding='utf-8')
        self.library.ingest('work', other)
        model = Model()
        run_turn(self.db, model, 'work', self.prompt, [str(self.book)], lambda: False, lambda _: None)
        self.assertFalse(any('UNSELECTED' in p['source'] for p in model.packets))
        with self.assertRaisesRegex(ValueError, 'Attach the book'):
            run_turn(self.db, model, 'work', self.prompt, [], lambda: False, lambda _: None)

    def test_ordinary_desktop_chat_dispatches_translation_not_analysis(self):
        from queue import Queue
        from types import SimpleNamespace
        from unittest.mock import Mock, patch
        from desktop_app import DeepThorTDesktop as UI
        from deepthort_local.conversation_workflow import ConversationStore
        from deepthort_local.job_queue import JobStore
        from deepthort_local.project_queue import QueuePolicy
        store=ConversationStore(self.root/'conversations.sqlite3')
        jobs=JobStore(self.root/'jobs.sqlite3')
        queue=QueuePolicy(self.root/'queue.sqlite3')
        model=Model()
        app=SimpleNamespace(input=Mock(),attachments=[str(self.book)],imported_spec_source=None,
            conversations=store,jobs=jobs,project_queue=queue,current_chat='reading',_project_key=lambda:'(general)',
            _queue_view=queue.snapshot,_storage_ready=lambda _:True,events=Queue(),node_ready=True,node_loading=False,
            installing=False,active_conversation=None,active_job=None,planner_client=model,
            _clear_imported_specification=lambda:None,_reload_chat=Mock(),_render_reply_notice=Mock(),
            _log=Mock(),status=Mock(),_is_local_diagnostic_request=Mock(side_effect=AssertionError('not diagnostics')))
        app.input.get.return_value=self.prompt
        class Thread:
            def __init__(self,target,**_): self.target=target
            def start(self): self.target()
        with (patch('desktop_app.STATE',self.root),patch('desktop_app.threading.Thread',Thread),
              patch('deepthort_local.book_library.analyse',side_effect=AssertionError('not analysis')),
              patch('deepthort_local.chat_action_router.resolve',side_effect=AssertionError('not generic tools'))):
            UI._queue_input(app,'chat')
            request=store.next_pending()
            self.assertEqual(request['prompt'], self.prompt)
            UI._execute_conversation(app,request)
        replies=[ev[2] for ev in app.events.queue if ev[0]=='conversation_reply']
        self.assertEqual(len(replies), 1)
        self.assertIn('Local translation draft (French)', replies[0])

    def test_fragments_are_lossless(self):
        original = 'First line\n' + 'word ' * 200 + '字' * 700 + '\nLast line.'
        fragments = list(_fragments(original))
        self.assertEqual(''.join(text for _, _, text in fragments), original)
        self.assertTrue(all(text == original[start:end] for start, end, text in fragments))
