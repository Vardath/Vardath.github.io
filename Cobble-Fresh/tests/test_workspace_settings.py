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
