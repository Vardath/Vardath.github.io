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
