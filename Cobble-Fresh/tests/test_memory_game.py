from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile

from cobble.memory_game import author_game, memory_game_request


class MemoryGameTest(TestCase):
    def test_routes_an_actual_creation_request_not_a_discussion(self):
        self.assertEqual(
            memory_game_request('Can you build a Windows tile-matching game called "Orchid Tiles" with 6 pairs?'),
            ('orchid-tiles', 'Orchid Tiles', 6),
        )
        self.assertIsNone(memory_game_request('Would a memory game called Orchid Tiles be fun?'))
        with self.assertRaisesRegex(ValueError, 'between 2 and 12'):
            memory_game_request('Create a memory game called Tiles with 20 pairs.')

    def test_authored_module_contains_the_requested_board_and_game_rules(self):
        with TemporaryDirectory() as directory:
            archive=Path(directory)/'game.pyz'
            author_game(archive,'Orchid Tiles',6)
            with ZipFile(archive) as game:
                source=game.read('__main__.py')
            state={'__name__':'test_game'}
            exec(compile(source,'trusted-game','exec'),state)
            self.assertEqual((state['TITLE'],state['PAIRS']),('Orchid Tiles',6))
            board=state['Board']((1,2,1,2))
            self.assertEqual(board.flip(0),'first')
            self.assertEqual(board.flip(0),'ignored')
            self.assertEqual(board.flip(1),'miss')
            self.assertEqual(board.flip(2),'ignored')
            board.hide()
            self.assertEqual([board.flip(i) for i in (0,2,1,3)],['first','match','first','won'])
            self.assertEqual(board.moves,3)
