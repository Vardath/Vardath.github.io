from collections import Counter
import io
import json
from pathlib import Path
from queue import Queue
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch
from zipfile import ZipFile

from deepthort_local.book_library import BookLibrary, _parse, analyse, intent, run_turn
from deepthort_local.book_formats import extracted_rows


class Model:
    def __init__(self):
        self.answered={};self.calls=[];self.read=Counter()
    def completed_exchange(self,session,prompt):
        return self.answered.get((session,prompt))
    def chat(self,session,prompt,**kwargs):
        self.calls.append(session)
        evidence=json.loads(prompt.split('\nEVIDENCE JSON:\n',1)[1].split('\nCheck JSON')[0])
        source=[]
        for item in evidence:
            if 'id' in item:
                source.append(item['id']);self.read[item['id']]+=1
            else:source.extend(item['sources'])
        response=json.dumps({'finding':'The books describe copper, silver and gold compasses.',
                             'sources':list(dict.fromkeys(source))[:8]})
        self.answered[(session,prompt)]=response
        return response


class Books(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.db=self.root/'book-library.sqlite3'
        self.first=self.root/'Volume 1.md';self.second=self.root/'Volume 2.txt'
        self.first.write_text('# First encounter\nThe captain finds a copper compass.\n'+
                              'A tale unfolds over the garden.\n'*120+'In the ending the compass flashes silver.',encoding='utf-8')
        self.second.write_text('The second expedition begins.\n'*160+
                               'The captain finds that the compass turns gold.',encoding='utf-8')

    def test_mixed_image_and_epub_question_uses_original_attachment_reader(self):
        question='What is the identifying phrase in the supplied note and what do the two pictures depict? Include the identifying PDF and EPUB phrases.'
        paths=['Image.png','Note.txt','Excerpt.pdf','Second.png','Chapter.epub']
        self.assertFalse(intent(question,paths))
        from deepthort_local.chat_capabilities import attachment_advice
        self.assertTrue(attachment_advice(question))
        # Real multi-book requests and single EPUB requests retain indexing.
        self.assertTrue(intent('Compare the attached books',['a.epub','b.pdf']))
        self.assertTrue(intent('What is this chapter about?',['a.epub']))
        self.assertFalse(intent('Compare these attached files',['a.epub','b.py']))

    def test_generic_literary_chat_is_not_indexed_book_work(self):
        self.assertFalse(intent('What is the difference between a poem and a novel?',[]))
        self.assertFalse(intent('What is a chapter?',[]))
        self.assertTrue(intent('What is the difference between the books?',[]))
        self.assertTrue(intent('What is a character in my novel?',[]))
        self.assertTrue(intent('What is the difference between a poem and a novel?',['a.epub']))

    def test_complete_corpus_and_persistent_cited_followup(self):
        model=Model()
        text=run_turn(self.db,model,'series','Compare the attached books',list(map(str,[self.first,self.second])),
                      lambda:False,lambda _:None)
        library=BookLibrary(self.db)
        passages=[item for batch in library.batches('series') for item in batch]
        self.assertGreater(len(passages),3)
        self.assertEqual(set(model.read),{r['id'] for r in passages})
        self.assertTrue(all(count==1 for count in model.read.values()))
        self.assertIn('Reviewed all',text)
        self.assertIn('Volume 1.md',text);self.assertIn('Volume 2.txt',text)
        prior=len(model.calls)
        self.assertEqual(analyse(library,model,'series','Compare the attached books'),text)
        self.assertEqual(len(model.calls),prior)
        result=analyse(library,Model(),'series','What colour was the compass in the books?')
        self.assertIn('matching passages',result)
        self.assertIn('Volume 1.md',result);self.assertIn('Volume 2.txt',result)
        self.assertIn('line ',result)
        self.assertFalse(library.search('another-chat','compass'))
    def test_changed_book_replaces_old_fts_rows(self):
        library=BookLibrary(self.db);library.ingest('series',self.first)
        self.assertTrue(library.search('series','compass'))
        self.assertFalse(library.ingest('series',self.first))
        self.first.write_text('The new edition only mentions artichokes.',encoding='utf-8')
        self.assertTrue(library.ingest('series',self.first))
        self.assertFalse(library.search('series','compass'))
        self.assertTrue(library.search('series','artichokes'))
    def test_whole_book_read_allows_revision_then_refuses_stale_answer(self):
        library=BookLibrary(self.db)
        library.ingest('series',self.first)
        library.ingest('series',self.second)
        original=self.first.read_bytes()
        revised='The new edition has a glass compass.'
        updates=[]
        class RevisingModel(Model):
            def chat(model,session,prompt,**kwargs):
                if not updates:
                    self.first.write_text(revised,encoding='utf-8')
                    updates.append(library.ingest('series',self.first))
                return super().chat(session,prompt,**kwargs)
        client=RevisingModel()
        with self.assertRaisesRegex(ValueError,'index changed'):
            analyse(library,client,'series','Compare the attached books')
        self.assertEqual(updates,[True])
        self.assertNotEqual(self.first.read_bytes(),original)
        self.assertEqual(library.search('series','glass compass')[0]['body'],revised)
        self.assertIn(revised,analyse(library,client,'series','Compare the attached books'))

    def test_whole_book_rejects_revision_restored_with_same_digest(self):
        library=BookLibrary(self.db)
        library.ingest('series',self.first)
        original=self.first.read_bytes()
        original_books=library.books('series')
        responses=[]
        class RestoringModel:
            def chat(model,session,prompt,**kwargs):
                if not responses:
                    self.first.write_text('Interim edition.',encoding='utf-8')
                    self.assertTrue(library.ingest('series',self.first))
                    self.first.write_bytes(original)
                    self.assertTrue(library.ingest('series',self.first))
                responses.append(session)
                return '{"finding":"No supported finding.","sources":[]}'
        with self.assertRaisesRegex(ValueError,'index changed'):
            analyse(library,RestoringModel(),'series','Summarize the whole book')
        end=library.books('series')
        self.assertEqual(end[0]['digest'],original_books[0]['digest'])
        self.assertNotEqual(end[0]['revision'],original_books[0]['revision'])

    def test_refusal_and_cancellation_do_not_commit_book(self):
        library=BookLibrary(self.db)
        with self.assertRaises(InterruptedError):library.ingest('series',self.first,lambda:True)
        self.assertEqual(library.books('series'),[])
        with self.assertRaises(ValueError):_parse('{"finding":"Invented","sources":[123]}',{2})
        with self.assertRaises(ValueError):_parse('{"finding":"Invented [123]","sources":[2]}',{2})
        with self.assertRaises(ValueError):_parse('{"finding":"Invented","sources":[]}',{2})
    def test_book_epub_uses_spine_order_and_never_links(self):
        def archive(href):
            buf=io.BytesIO()
            with ZipFile(buf,'w') as z:
                z.writestr('META-INF/container.xml','<container><rootfile full-path="OEBPS/content.opf"/></container>')
                z.writestr('OEBPS/content.opf','<package><manifest><item id="two" media-type="application/xhtml+xml"'
                    ' href="'+href+'"/><item id="one" media-type="application/xhtml+xml" href="one.xhtml"/></manifest>'
                    '<spine><itemref idref="one"/><itemref idref="two"/></spine></package>')
                z.writestr('OEBPS/one.xhtml','<h1>Arrival</h1><script>hidden payload</script><p>Evidence one.</p>')
                z.writestr('OEBPS/two.xhtml','<h1>Departure</h1><p>Evidence two.</p>')
            return buf.getvalue()
        path=self.root/'Series.epub';path.write_bytes(archive('two.xhtml'))
        from deepthort_local.media_tools import validate_attachment
        self.assertEqual(validate_attachment(path),path.resolve())
        rows=list(extracted_rows(path.read_bytes(),'.epub'))
        self.assertEqual([v for _,v in rows],['Arrival','Evidence one.','Departure','Evidence two.'])
        with self.assertRaises(ValueError):
            list(extracted_rows(archive('https://example.invalid/two.xhtml'),'.epub'))
    def test_chat_entry_does_not_dispatch_generic_operations(self):
        from desktop_app import DeepThorTDesktop as UI
        from deepthort_local.conversation_workflow import ConversationStore
        from deepthort_local.job_queue import JobStore
        from deepthort_local.project_queue import QueuePolicy
        store=ConversationStore(self.root/'conversations.sqlite3')
        jobs=JobStore(self.root/'jobs.sqlite3')
        queue=QueuePolicy(self.root/'queue.sqlite3')
        state=self.root
        prompt='Compare these books and explain how the compass changes'
        model=Model()
        app=SimpleNamespace(input=Mock(),attachments=[str(self.first),str(self.second)],imported_spec_source=None,
            conversations=store,jobs=jobs,project_queue=queue,current_chat='reading',_project_key=lambda:'(general)',
            _queue_view=queue.snapshot,_storage_ready=lambda _:True,events=Queue(),node_ready=True,node_loading=False,
            installing=False,active_conversation=None,active_job=None,planner_client=model,
            _clear_imported_specification=lambda:None,_reload_chat=Mock(),_render_reply_notice=Mock(),
            _log=Mock(),status=Mock(),_is_local_diagnostic_request=Mock(side_effect=AssertionError('not diagnostics')))
        app.input.get.return_value=prompt
        class Thread:
            def __init__(self,target,**_):self.target=target
            def start(self):self.target()
        with (patch('desktop_app.STATE',state),patch('desktop_app.threading.Thread',Thread),
              patch('deepthort_local.chat_action_router.resolve',side_effect=AssertionError('not generic tools')),
              patch.object(UI,'_route_windows_binary',side_effect=AssertionError('not a build'))):
            UI._queue_input(app,'chat')
            request=store.next_pending()
            self.assertEqual(request['prompt'],prompt)
            UI._execute_conversation(app,request)
        replies=[event for event in list(app.events.queue) if event[0]=='conversation_reply']
        self.assertEqual(len(replies),1)
        self.assertIn('Volume 2.txt',replies[0][2])
        self.assertTrue(all(event[0] in ('conversation_stage','conversation_reply') for event in app.events.queue))
        self.assertFalse(intent(r'build this app in D:\8Space with a book editor',[str(self.first)]))
        self.assertFalse(intent('How is the project going?',[]))
    def test_book_pdf_exceeds_original_page_limit_and_cites_last_page(self):
        from test_pdf_knowledge_v61 import pdf_fixture
        raw=pdf_fixture(*['Opening page']*129,'Final page has a silver compass')
        results=list(extracted_rows(raw,'.pdf'))
        self.assertEqual(results[-1],('page 130, line 1','Final page has a silver compass'))
