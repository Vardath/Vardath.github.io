import hashlib
from html.parser import HTMLParser
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from deepthort_local.book_library import BookLibrary, intent, run_turn
from deepthort_local.book_translation import _fragments, _staging, _parse, target_language, translate


class Model:
    def __init__(self):
        self.cache = {}
        self.packets = []

    def completed_exchange(self, tag, prompt):
        return self.cache.get((tag, prompt))

    def chat(self, tag, prompt, **kwargs):
        if prompt.startswith('COBBLE_BOOK_TRANSLATION_NAMES\n'):
            result=json.dumps({'names':[]})
            self.cache[(tag,prompt)]=result
            return result
        source = json.loads(prompt.split('\nTRANSLATION INPUT:\n', 1)[1].split('\nCheck the required')[0])
        self.packets.append(source)
        # This synthetic coverage/escaping fixture must still supply one
        # target sentence for each explicit source sentence. It is not a
        # semantic translation acceptance fixture.
        import re
        sentences=max(1,len(re.findall(r'(?<!\d)\.(?=\s|$)',source['source'].rstrip())))
        uncertain='LAST_SIGN' in source['source']
        phrase='Traduction provisoire.' if uncertain else 'Bonjour <script>inert</script>.'
        reply=dict(status='uncertain' if uncertain else 'draft',draft=' '.join([phrase]*sentences),
                   note='Unknown name' if uncertain else '')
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

    def test_alternative_specialist_reviews_survive_reopening(self):
        from deepthort_local.client import LocalModelClient
        path = self.root / 'client.sqlite3'
        client = LocalModelClient(path, role='janus')
        tag = 'tr-book-1-specialist-sentence-v4-0-0'
        first = 'Review source sentence against specialist candidate A'
        second = 'Review source sentence against specialist candidate B'
        client.record_collaborative_exchange(tag, first, 'First reviewed candidate')
        client.record_collaborative_exchange(tag, second, 'Second reviewed candidate')
        # Ordinary planning still uses only its most recent exact exchange.
        self.assertIsNone(client.completed_exchange(tag, first))
        # Simulate cancellation and reopening the actual persisted client.
        resumed = LocalModelClient(path, role='janus')
        self.assertEqual(resumed.completed_translation_exchange(tag, first), 'First reviewed candidate')
        self.assertEqual(resumed.completed_translation_exchange(tag, second), 'Second reviewed candidate')
        self.assertIsNone(resumed.completed_translation_exchange(tag, first + ' changed'))
        self.assertIsNone(resumed.completed_translation_exchange(tag+'-different', first))
        with resumed._connect() as db:
            db.execute('INSERT INTO messages(session_id,role,content) VALUES(?,?,?)',
                       (tag,'user','Unfinished third review'))
        self.assertIsNone(resumed.completed_translation_exchange(tag, 'Unfinished third review'))
        self.assertEqual(resumed.completed_translation_exchange(tag, first), 'First reviewed candidate')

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
        # Read exact report bytes, not universal-newline-converted text.
        # This catches Windows text-mode newline injection into indexed spans.
        from ci_book_translation_evidence import ReportReader
        reader = ReportReader()
        reader.feed(files[0].read_bytes().decode('utf-8'))
        reader.close()
        self.assertEqual([row['pre'][0] for row in reader.rows], expected)

        self.assertTrue(all(p['target'] == 'French' for p in model.packets))
        self.assertEqual(source_bytes, self.book.read_bytes())
        self.assertEqual(self.library.books('different-chat'), [])

    def test_sentence_boundaries_preserve_all_source_chars_and_schema(self):
        from deepthort_local.book_translation import TRANSLATION_PREFIX
        from deepthort_local.chat_action_router import typed_generation_schema
        body=('First complete sentence. '*12)+'A second sentence must not be broken in the middle. '*5
        rows=list(_fragments(body))
        self.assertEqual(''.join(part for _,_,part in rows),body)
        self.assertTrue(all(len(part)<=420 for _,_,part in rows))
        self.assertTrue(all(part.rstrip().endswith('.') for _,_,part in rows[:-1]))
        self.assertTrue(all(start==rows[i-1][1] for i,(start,_,_) in enumerate(rows) if i))
        schema=json.loads(typed_generation_schema([{'role':'user','content':TRANSLATION_PREFIX+'owned fixture'}]))
        self.assertEqual(set(schema['required']),{'status','draft','note'})
        self.assertEqual(set(schema['properties']['status']['enum']),{'draft','uncertain','untranslated'})
        with self.assertRaises(ValueError):_parse('{"status":"draft","status":"uncertain","draft":"bonjour","note":""}')
    def test_model_selected_names_are_exact_and_semantic_loss_retries(self):
        from deepthort_local.book_translation import _translate_fragment,NAME_PREFIX
        from deepthort_local.chat_action_router import typed_generation_schema
        source='Tala non apre la porta. La chiave è blu.'
        class NameAware:
            def __init__(self): self.calls=[];self.cache={}
            def completed_exchange(self,tag,prompt):return self.cache.get((tag,prompt))
            def chat(self,tag,prompt,**kw):
                self.calls.append((tag,prompt,kw))
                if prompt.startswith(NAME_PREFIX):
                    schema=json.loads(typed_generation_schema([{'role':'user','content':prompt}]))
                    if schema['properties']['indices']['items']['enum']!=[1]:raise AssertionError(schema)
                    reply='{"names":["Tala"]}'
                else:
                    if ('["Tala"]' not in prompt and 'proper name, not a word to translate: Tala.' not in prompt):raise AssertionError('Name not passed to translator')
                    if kw['triad_role']=='receptionist':
                        reply=json.dumps(dict(status='draft',draft='Tala n’ouvre pas la porte. La clé est bleue.',note='Tala = proper person : Tala'))
                        self.cache[tag,prompt]=reply
                        return reply
                    reply=json.dumps(dict(status='draft',draft=('La porte ne s’ouvre pas. La clé est bleue.'
                        if tag.endswith('-0') else 'Tala n’ouvre pas la porte. La clé est bleue.'),note=''))
                self.cache[tag,prompt]=reply
                return reply
        client=NameAware()
        got=_translate_fragment(client,'owned','French','line 1',source,lambda:False,pairs=())
        self.assertEqual(got[:2],('draft','Tala n’ouvre pas la porte. La clé est bleue.'))
        self.assertIn('Tala = proper person',got[2])
        self.assertEqual(len(client.calls),4)
        self.assertEqual([c[2]['triad_role'] for c in client.calls],['janus','janus','janus','receptionist'])
        self.assertEqual(_translate_fragment(client,'owned','French','line 1',source,lambda:False,pairs=()),got)
        self.assertEqual(len(client.calls),4)

    def test_proper_name_guard_fails_closed_and_invalid_selection_marks_uncertain(self):
        from deepthort_local.book_translation import _translate_fragment,_check_names,NAME_PREFIX
        source='Neris has four green lamps.'
        with self.assertRaisesRegex(ValueError,'proper name'):
            _check_names(source,'Neris Neris possède quatre lampes vertes.',['Neris'])
        with self.assertRaisesRegex(ValueError,'proper name'):
            _check_names(source,'Néris possède quatre lampes vertes.',['Neris'])
        class Bad:
            def __init__(self,selection):self.selection=selection
            def chat(self,tag,prompt,**kwargs):
                if prompt.startswith(NAME_PREFIX):return json.dumps({'names':self.selection})
                return '{"status":"draft","draft":"Il a quatre lampes vertes.","note":""}'
        result=_translate_fragment(Bad(['Neris']),'owned','French','line 1',source,lambda:False,pairs=())
        self.assertEqual(result[0],'untranslated')
        result=_translate_fragment(Bad(['unowned name']),'owned','French','line 1',source,lambda:False,pairs=())
        self.assertEqual(result[0],'uncertain')
        self.assertIn('Proper-name selection could not be verified',result[2])

    def test_false_capitalized_name_requires_independent_source_grammar_evidence(self):
        from deepthort_local.book_translation import _translate_fragment,NAME_PREFIX
        source='Lleva dos cajas.'
        correct='Bring two boxes.'
        wrong='Lleva two boxes.'
        class Client:
            def __init__(self,reason):self.reason=reason;self.calls=[]
            def chat(self,tag,prompt,**kw):
                self.calls.append(kw['triad_role'])
                if prompt.startswith(NAME_PREFIX):return '{"names":["Lleva"]}'
                if kw['triad_role']=='receptionist':
                    return json.dumps({'status':'draft','draft':correct,'note':self.reason})
                return json.dumps({'status':'draft','draft':wrong if tag.endswith('-1') else correct,'note':''})
        for reason,expected in [('Lleva = ordinary imperative : Bring',correct),('Lleva is not an ordinary noun.',wrong),('Lleva = ordinary verb : Deliver',wrong),('Correct translation.',wrong)]:
            with self.subTest(reason=reason):
                client=Client(reason)
                got=_translate_fragment(client,'test','English','line',source,lambda:False,pairs=())
                self.assertEqual(got[:2],('draft' if expected==correct else 'uncertain',expected))
                self.assertEqual(client.calls,['janus','janus','janus','receptionist'])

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

    def test_source_gap_preserves_marker_and_reviews_readable_spans(self):
        from unittest.mock import patch
        from deepthort_local.book_translation import _translate_fragment
        source='Le feu brûle. [illegible] La lampe reste près de la porte.'
        calls=[]
        replies={'Le feu brûle.':'The fire is burning.',
                 'La lampe reste près de la porte.':'The lamp stays by the door.'}
        def specialist(client,session,language,span,cancelled,**kw):
            calls.append((span,kw['source_context']))
            return ('draft',replies[span],'Reviewed locally.')
        with patch('deepthort_local.book_translation._specialist_receipt',side_effect=specialist):
            status,draft,note=_translate_fragment(object(),'gap','English','page 1',source,lambda:False,pairs=())
        self.assertEqual(status,'uncertain')
        self.assertEqual(draft,'The fire is burning. [illegible] The lamp stays by the door.')
        self.assertEqual(calls,[(span,source) for span in replies])
        self.assertIn('not reconstructed',note)

    def test_gap_adjacent_separator_survives_model_omission(self):
        from unittest.mock import patch
        from deepthort_local.book_translation import _translate_fragment
        source='La note dit : [illegible]. Le vent souffle.'
        seen=[]
        def specialist(client,session,language,span,cancelled,**kw):
            seen.append(span)
            return ('draft',{'La note dit :':'The note says','Le vent souffle.':'The wind blows.'}[span],'Reviewed locally.')
        with patch('deepthort_local.book_translation._specialist_receipt',side_effect=specialist):
            status,draft,note=_translate_fragment(object(),'gap','English','p1',source,lambda:False,pairs=())
        self.assertEqual((status,draft),('uncertain','The note says: [illegible]. The wind blows.'))
        self.assertEqual(seen,['La note dit :','Le vent souffle.'])

    def test_gap_readable_failure_is_visible_and_no_fabricated_reading(self):
        from unittest.mock import patch
        from deepthort_local.book_translation import _translate_fragment
        source='Premier mot [GAP] dernier mot ⟦?⟧.'
        def specialist(client,session,language,span,cancelled,**kw):
            return ('uncertain','[unreadable]','Unresolved.')
        with patch('deepthort_local.book_translation._specialist_receipt',side_effect=specialist):
            # A malformed local specialist can return a new gap; it must
            # never silently replace the owner's original gap token.
            with patch('deepthort_local.book_translation._multilingual_receipt',return_value=None):
                with patch('deepthort_local.book_translation._neural_receipt',return_value=None):
                    status,draft,note=_translate_fragment(object(),'gap','English','page 1',source,lambda:False,pairs=())
        self.assertEqual(status,'uncertain')
        self.assertIn('[GAP]',draft)
        self.assertIn('⟦?⟧',draft)
        self.assertNotIn('[unreadable]',draft)
        self.assertIn('untranslated readable span',draft)
        self.assertIn('unexpected gap marker',note)

    def test_gap_only_does_not_invoke_a_model(self):
        from unittest.mock import patch
        from deepthort_local.book_translation import _translate_fragment
        with patch('deepthort_local.book_translation._specialist_receipt') as specialist:
            status,draft,note=_translate_fragment(object(),'gap','English','page 1','[illegible] ⟦?⟧',lambda:False,pairs=())
        specialist.assert_not_called()
        self.assertEqual((status,draft),('uncertain','[illegible] ⟦?⟧'))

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

    def test_killed_writer_recovers_only_matching_staging_file(self):
        key, other = 'a' * 24, 'b' * 24
        code = ("import sys, time; from pathlib import Path\n"
                "from deepthort_local.book_translation import _staging\n"
                "with _staging(Path(sys.argv[1]), sys.argv[2]) as (_, stage):\n"
                "    stage.write_text('abandoned')\n"
                "    (Path(sys.argv[1]) / 'ready').touch()\n"
                "    time.sleep(60)\n")
        child = subprocess.Popen([sys.executable, '-c', code, str(self.root), key])
        try:
            import time
            limit = time.monotonic() + 8
            while not (self.root / 'ready').exists() and child.poll() is None and time.monotonic() < limit:
                time.sleep(.02)
            self.assertTrue((self.root / 'ready').exists())
            root = self.root / 'book-translation-drafts'
            previous = {'.translation-v2-' + other + '.tmp': 'unrelated',
                        '.draft-legacy.tmp': 'legacy', 'book-translation-prior.html': 'finished'}
            for name, content in previous.items():
                (root / name).write_text(content)
            with self.assertRaisesRegex(RuntimeError, 'already running'):
                with _staging(self.root, key):
                    self.fail('competing writer entered')
            old_stage = root / ('.translation-v2-' + key + '.tmp')
            self.assertEqual(old_stage.read_text(), 'abandoned')
        finally:
            if child.poll() is None:
                child.kill()
            child.wait(timeout=8)
        with _staging(self.root, key) as (_, stage):
            self.assertEqual(stage, old_stage)
            self.assertFalse(stage.exists())
            stage.write_text('retry')
        self.assertFalse(old_stage.exists())
        self.assertEqual({name: (root / name).read_text() for name in previous}, previous)

    def test_rejects_linked_staging_instead_of_following_it(self):
        key = 'a' * 24
        root = self.root / 'book-translation-drafts'
        root.mkdir()
        target = self.root / 'outside.txt'
        target.write_text('do not change')
        stage = root / ('.translation-v2-' + key + '.tmp')
        try:
            stage.symlink_to(target)
        except (NotImplementedError, OSError):
            self.skipTest('Symlink creation unavailable')
        with self.assertRaisesRegex(ValueError, 'Unsafe translation staging'):
            with _staging(self.root, key):
                self.fail('unsafe staging accepted')
        self.assertEqual(target.read_text(), 'do not change')
        self.assertTrue(stage.is_symlink())

    def test_fragments_are_lossless(self):
        original = 'First line\n' + 'word ' * 200 + '字' * 700 + '\nLast line.'
        fragments = list(_fragments(original))
        self.assertEqual(''.join(text for _, _, text in fragments), original)
        self.assertTrue(all(text == original[start:end] for start, end, text in fragments))

