from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from cobble.state import State
from cobble.document_index import DocumentIndex


class DocumentIndexTest(unittest.TestCase):
    def test_indexes_whole_document_reopens_and_cites_matching_passage(self):
        with TemporaryDirectory() as directory:
            root=Path(directory)
            project=root/'project'
            project.mkdir()
            store=State(root/'state.sqlite')
            book=project/'manual.md'
            book.write_text('# Opening\nIntroductory notes\n'+'Neutral background. '*400+'\n'
                            '# Installer\nPreserve the unique brass-settings file between releases.')
            index=DocumentIndex(store,str(project),'one',project)
            receipt=index.index('manual.md')
            self.assertGreater(receipt['passages'],3)
            self.assertFalse(index.index('manual.md')['updated'])
            reopened=DocumentIndex(State(store.filename),str(project),'one',project)
            found=reopened.search('brass settings')
            self.assertTrue(found)
            self.assertEqual(found[0]['heading'],'Installer')
            self.assertEqual(found[0]['sha256'],receipt['sha256'])
            self.assertEqual(DocumentIndex(store,str(project),'other',project).search('brass settings'),())
            book.write_text('# Replaced\nNeed new storage.')
            self.assertTrue(reopened.index('manual.md')['updated'])
            self.assertEqual(reopened.search('brass settings'),())
            with self.assertRaises(ValueError):
                reopened.index('../outside.md')
            with self.assertRaises(ValueError):
                reopened.index('manual.bin')

    def test_ordinary_chat_grounded_in_requested_file_only(self):
        from cobble.reception import Reception
        with TemporaryDirectory() as directory:
            root=Path(directory)
            state=State(root/'state.sqlite')
            index=DocumentIndex(state,'one','main',root)
            (root/'limits.md').write_text('# Windows limits\nAggregate CPU is forty percent.\n')
            (root/'other.md').write_text('# Windows limits\nAggregate CPU is seventy percent.\n')
            index.index('other.md')
            class Model:
                def answer(self,frames,question,memories=(),documents=()):
                    assert documents and all(row['name']=='limits.md' for row in documents)
                    assert 'counted against' in question
                    return 'limits.md, Windows limits: '+documents[0]['body'].strip()
            front=Reception(state,'one','main',Model(),documents=index)
            try:
                prompt='Read limits.md and what aggregate CPU is counted against Windows limits?'
                result=front.submit(prompt).result(timeout=2)
                self.assertIn('forty percent',result)
                self.assertNotIn('seventy',result)
                self.assertEqual(front.store.history('one','main')[-1]['request'],prompt)
                self.assertEqual(len(front.store.list_work('one','main')),0)
            finally:
                front.close()


    def test_compare_names_all_sources_while_file_index_does_not_block_status(self):
        from threading import Event
        from cobble.reception import Reception
        with TemporaryDirectory() as folder:
            root=Path(folder)
            state=State(root/'state.sqlite')
            (root/'volume one.md').write_text('# Transport\nTransport is the Aster ferry.',encoding='utf-8')
            (root/'volume two.md').write_text('# Travel\nTransport is the Cedar tram.',encoding='utf-8')
            (root/'omitted.md').write_text('# Travel\nTransport is the hidden beacon.',encoding='utf-8')
            (root/'unrelated.md').write_text('# Agriculture\nOnly crops appear.',encoding='utf-8')
            entered,release=Event(),Event()
            class SlowIndex(DocumentIndex):
                def index(self,relative,*args,**kwargs):
                    if relative=='volume one.md':
                        entered.set()
                        if not release.wait(5):
                            raise RuntimeError('Fixture lost the index barrier')
                    return super().index(relative,*args,**kwargs)
            index=SlowIndex(state,'one','main',root)
            index.index('omitted.md')
            record=state.register_work('one','main','Fixture status job',1)
            lease=state.claim_work(record)
            state.progress(record,'running','running','Checking saved input.',0,lease=lease)
            class Model:
                def answer(self,frames,question,documents=()):
                    assert not frames
                    assert [r['name'] for r in documents]==['volume one.md','volume two.md']
                    assert 'only their supplied passages' in question
                    return 'The first volume uses the Aster ferry; the second uses the Cedar tram.'
            front=Reception(state,'one','main',Model(),documents=index)
            try:
                request='Compare local books "volume one.md" and "volume two.md": Which transport is listed?'
                reading=front.submit(request)
                self.assertTrue(entered.wait(2))
                status=front.submit('What is happening with job #1?').result(timeout=2)
                self.assertIn('Checking saved input',status)
                self.assertFalse(reading.done())
                release.set()
                answer=reading.result(timeout=2)
                self.assertIn('Aster ferry',answer)
                self.assertIn('Cedar tram',answer)
                self.assertIn('volume one.md / Transport',answer)
                self.assertIn('volume two.md / Travel',answer)
                self.assertNotIn('omitted.md',answer)
                missing=front.submit(request.replace('volume two.md','unrelated.md')).result(timeout=2)
                self.assertIn('no supporting passages in unrelated.md',missing)
                duplicate=front.submit(request.replace('volume two.md','./volume one.md')).result(timeout=2)
                self.assertIn('same local document',duplicate)
                unscoped=front.submit(request.replace('volume two.md','../secret.md')).result(timeout=2)
                self.assertIn('inside the current project',unscoped)
                self.assertEqual(len(state.list_work('one','main')),1)
            finally:
                release.set()
                front.close()

    def test_ordered_scan_pins_index_revision_and_visits_every_passage(self):
        from cobble.document_index import DocumentChanged
        with TemporaryDirectory() as name:
            root=Path(name)
            book=root/'manual.md'
            book.write_text(''.join(f'## Part {n}\nWord count evidence for number {n}.\n' for n in range(1,68)))
            state=State(root/'state.sqlite')
            index=DocumentIndex(state,'project','chat',root)
            known=index.index(book.name)
            digest,count=known['sha256'],known['passages']
            scanned=tuple(row for offset in range(0,count,11)
                          for row in index.ordered_passages(book.name,digest,expected_count=count,after=offset,limit=11))
            self.assertEqual(tuple(row['part'] for row in scanned),tuple(range(1,68)))
            self.assertEqual(tuple(row['heading'] for row in scanned),tuple(f'Part {n}' for n in range(1,68)))
            self.assertEqual(index.ordered_passages(book.name,digest,expected_count=count,after=count),())
            with state.db() as db:
                db.execute('DELETE FROM document_passages WHERE part=?',(count,))
            with self.assertRaisesRegex(DocumentChanged,'incomplete passage'):
                index.ordered_passages(book.name,digest,expected_count=count,after=count-1)
            book.write_text('# Changed\nWord count evidence replaced.')
            with self.assertRaisesRegex(DocumentChanged,'changed'):
                index.assert_revision(book.name,digest)
            self.assertNotEqual(index.index(book.name)['sha256'],digest)
            with self.assertRaisesRegex(DocumentChanged,'reindexed'):
                index.search('evidence',name=book.name,expected_sha256=digest)
            with self.assertRaisesRegex(DocumentChanged,'reindexed'):
                index.ordered_passages(book.name,digest,expected_count=count)

    def test_changed_book_cannot_publish_model_response_from_older_passages(self):
        from cobble.reception import Reception
        with TemporaryDirectory() as name:
            root=Path(name)
            first=root/'first.md'
            first.write_text('# Shipping\nShipping code originally amber.')
            second=root/'second.md'
            second.write_text('# Shipping\nShipping code is azure.')
            state=State(root/'state.sqlite')
            index=DocumentIndex(state,'project','chat',root)

            class Model:
                def answer(self,*args,documents,**kwargs):
                    assert any('amber' in d['body'] for d in documents)
                    first.write_text('# Shipping\nShipping code is ochre.')
                    return 'The old answer says amber.'

            front=Reception(state,'project','chat',Model(),documents=index)
            try:
                ask='Compare books "first.md" and "second.md": What shipping code is used?'
                msg=front.submit(ask).result(timeout=2)
                self.assertIn('first.md changed while I was reading it',msg)
                self.assertNotIn('amber',msg)
                self.assertNotIn('Passages consulted',msg)
                first.write_text('# Shipping\nShipping code originally amber again.')
                msg=front.submit('Read first.md and give the shipping code.').result(timeout=2)
                self.assertIn('first.md changed while I was reading it',msg)
                self.assertNotIn('amber',msg)
                self.assertEqual(len(state.list_work('project','chat')),0)
            finally:
                front.close()
