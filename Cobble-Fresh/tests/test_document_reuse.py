from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from cobble.document_index import DocumentIndex
from cobble.state import State


class DocumentReuse(TestCase):
    def test_a_reopened_book_reuses_verified_passages_until_its_bytes_change(self):
        with TemporaryDirectory() as scratch:
            root=Path(scratch)
            source=root/'book.md'
            source.write_text('# First chapter\nThe lighthouse lamp is ochre.',encoding='utf-8')
            state=State(root/'state.sqlite')
            index=DocumentIndex(state,'book-project','main',root)
            first=index.index('book.md')
            reopened=DocumentIndex(State(root/'state.sqlite'),'book-project','main',root)
            with patch('cobble.document_index.extract',side_effect=AssertionError('Unexpected repeat extraction')):
                second=reopened.index('book.md')
            self.assertTrue(first['updated'])
            self.assertFalse(second['updated'])
            self.assertEqual(second['sha256'],first['sha256'])
            self.assertEqual(second['passages'],first['passages'])
            source.write_text('# First chapter\nThe lighthouse lamp is purple.',encoding='utf-8')
            updated=reopened.index('book.md')
            self.assertTrue(updated['updated'])
            self.assertNotEqual(updated['sha256'],first['sha256'])
            self.assertEqual(reopened.search('ochre'),())
            self.assertIn('purple',reopened.search('purple')[0]['body'])
