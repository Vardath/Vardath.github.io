from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from cobble.vision import image_source

class VisionScope(unittest.TestCase):
    def test_scopes_file_before_model_loading(self):
        with TemporaryDirectory() as path:
            project=Path(path)/'root'
            project.mkdir()
            (project/'test.png').write_bytes(b'test-in-decoder')
            name,data,formats=image_source(project,'test.png')
            self.assertEqual((name,data,formats),('test.png',b'test-in-decoder',{'PNG'}))
            with self.assertRaises(ValueError):
                image_source(project,'../test.png')
            with self.assertRaises(ValueError):
                image_source(project,'test.svg')
