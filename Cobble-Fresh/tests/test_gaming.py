from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from cobble.gaming import configured_games, gaming_for, wanted_game_mode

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


    def test_automatic_game_mode_uses_owner_paths_and_handles_unavailable_observation(self):
        allowed=(r'C:\Games\Meter\meter.exe',)
        seen=[]
        def active(keys):
            seen.append(keys)
            return True
        self.assertTrue(wanted_game_mode(False,allowed,False,active))
        self.assertEqual(seen,[{r'c:\games\meter\meter.exe'}])
        self.assertTrue(wanted_game_mode(False,allowed,True,lambda _:None))
        self.assertFalse(wanted_game_mode(False,allowed,False,lambda _:None))
        self.assertFalse(wanted_game_mode(False,allowed,True,lambda _:False))
        self.assertTrue(wanted_game_mode(True,(),False,lambda _:self.fail('manual mode must not inspect windows')))
        self.assertFalse(wanted_game_mode(False,(),True,lambda _:self.fail('no configured game must not inspect windows')))
