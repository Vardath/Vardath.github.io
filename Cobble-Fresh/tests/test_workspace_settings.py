from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from cobble.workspace_settings import effective,read_settings,save_selected

class WorkspaceSettings(unittest.TestCase):
    def test_persistent_choice_and_private_override(self):
        with TemporaryDirectory() as folder:
            root=Path(folder)
            home=root/'preferences'
            chosen=root/'workspace';chosen.mkdir()
            isolated=root/'other';isolated.mkdir()
            self.assertIsNone(effective(home)['workspace'])
            save_selected(home,'workspace',chosen)
            self.assertEqual(effective(home)['workspace'],chosen)
            self.assertEqual(effective(home,workspace=isolated)['workspace'],isolated)
            self.assertEqual(read_settings(home)['workspace'],str(chosen))
            with self.assertRaises(ValueError):
                save_selected(home,'compiler',chosen)
            save_selected(home,'workspace',None)
            self.assertIsNone(effective(home)['workspace'])

    def test_fresh_installer_selects_its_workspace_and_compiler_without_overriding_the_owner(self):
        with TemporaryDirectory() as folder:
            root=Path(folder)
            install=root/'fresh'
            install.mkdir()
            for name in ('Cobble.pyz','Launch-Cobble.cmd'):
                (install/name).touch()
            tool=install/'toolchain'/'zig.exe'
            tool.parent.mkdir()
            tool.touch()
            makensis=tool.parent/'nsis'/'makensis.exe'
            makensis.parent.mkdir()
            makensis.touch()
            preferences=install/'data'
            default=effective(preferences,installed_root=install)
            self.assertEqual(default['compiler'],tool)
            self.assertEqual(default['nsis'],makensis)
            custom=tool.parent/'makensis.exe'
            custom.touch()
            self.assertEqual(effective(preferences,installed_root=install,nsis=custom)['nsis'],custom)
            self.assertEqual(default['workspace'],install/'workspace')
            self.assertTrue(default['workspace'].is_dir())
            existing=root/'existing-project'
            existing.mkdir()
            save_selected(preferences,'workspace',existing)
            self.assertEqual(effective(preferences,installed_root=install)['workspace'],existing)
            renamed=root/'other-folder'
            renamed.mkdir()
            self.assertEqual(effective(preferences,workspace=renamed,installed_root=install)['workspace'],renamed)
