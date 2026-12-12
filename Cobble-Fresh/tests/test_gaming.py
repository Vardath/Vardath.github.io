from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from cobble.gaming import configured_games, gaming_for

class Gaming(TestCase):
    def test_foreground_rule_matches_exact_owner_selected_executable(self):
        chosen=(r'C:\\Games\\Example\\example.exe',)
        self.assertTrue(gaming_for(False,r'c:/games/example/EXAMPLE.EXE',chosen))
        self.assertFalse(gaming_for(False,r'C:\\Other\\example.exe',chosen))
        self.assertFalse(gaming_for(False,None,chosen))
        self.assertTrue(gaming_for(True,None,()))

    def test_invalid_config_never_triggers_automatic_mode(self):
        with TemporaryDirectory() as directory:
            root=Path(directory)
            self.assertEqual(configured_games(root),())
            (root/'gaming-programs.json').write_text('["relative.exe"]')
            with self.assertRaises(ValueError):
                configured_games(root)

    def test_selected_game_can_have_its_own_bundled_window_process(self):
        with TemporaryDirectory() as directory:
            home=Path(directory)
            launcher=home/'game.exe'
            launcher.touch()
            runtime=home/'runtime'/'python.exe'
            runtime.parent.mkdir()
            runtime.touch()
            self.assertFalse(gaming_for(False,str(runtime),(str(launcher),)))
            (home/'application.pyz').touch()
            self.assertTrue(gaming_for(False,str(runtime),(str(launcher),)))
            self.assertFalse(gaming_for(False,r'C:\Python\python.exe',(str(launcher),)))
