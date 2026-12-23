"""Native image dispatch and exact binary encoding, no simulated inference claim."""
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import struct,zlib
from deepthort_local.native_image_generation import encode_rgb
from deepthort_local.media_tools import text_image_command
from deepthort_local import multimedia_profile,video_visuals
from deepthort_local.triad_profiles import runtime_path

class NativeImageRoute(unittest.TestCase):
    def test_exact_rgb_bytes_and_no_uniform_or_malformed_image(self):
        rgb=bytes((0,123,255,255,4,2))*(256*256//2)
        result=encode_rgb(rgb,256,256)
        self.assertEqual(struct.unpack('>II',result[16:24]),(256,256))
        pos=8;combined=b''
        while pos<len(result):
            n,kind=struct.unpack('>I4s',result[pos:pos+8]);data=result[pos+8:pos+8+n]
            if kind==b'IDAT':combined+=data
            pos+=n+12
        decoded=zlib.decompress(combined)
        self.assertEqual(b''.join(decoded[n+1:n+769] for n in range(0,len(decoded),769)),rgb)
        with self.assertRaises(ValueError):encode_rgb(bytes((2,4,6))*256*256,256,256)
        with self.assertRaises(ValueError):encode_rgb(rgb[:-1],256,256)
        with self.assertRaises(ValueError):encode_rgb(rgb,64,64)

    def test_pinned_install_preferred_and_missing_runtime_is_not_fallback(self):
        with TemporaryDirectory() as d:
            root=Path(d);legacy=root/'models'/'stable-diffusion-v1-5'
            legacy.mkdir(parents=True);(legacy/'model_index.json').write_text('{}')
            model=multimedia_profile.model_path(root);model.mkdir(parents=True)
            with patch.object(multimedia_profile,'installed',return_value=True):
                with self.assertRaisesRegex(RuntimeError,'Repair'):
                    text_image_command(root,'legacy','A lantern',root/'new.png',384,384,15)
                runtime=runtime_path(root);runtime.parent.mkdir(parents=True);runtime.touch()
                argv,source=text_image_command(root,'legacy','A lantern',root/'new.png',384,384,15)
                self.assertEqual(argv[:3],[str(runtime),'-I',str(root/'deepthort_local'/'native_image_generation.py')])
                self.assertEqual(source['model_revision'],multimedia_profile.REVISION)
                self.assertEqual(source['model_receipt'],model/'verified-install.json')
            with patch.object(multimedia_profile,'installed',return_value=False):
                argv,source=text_image_command(root,'legacy','A lantern',root/'new.png',384,384,15)
                self.assertEqual(argv[0],'legacy');self.assertNotIn('model_revision',source)

    def test_video_uses_same_command_and_binds_pinned_model_receipt(self):
        with TemporaryDirectory() as d:
            root=Path(d);runtime=runtime_path(root);runtime.parent.mkdir(parents=True);runtime.touch()
            model=multimedia_profile.model_path(root);model.mkdir(parents=True)
            (model/'model_index.json').write_text('{}');receipt=model/'verified-install.json';receipt.write_text('synthetic')
            raster=encode_rgb(bytes((1,25,255,255,2,40))*(384*384//2),384,384)
            def mock_supervised(command,folder,**kwargs):
                self.assertIn(str(root/'deepthort_local'/'native_image_generation.py'),command)
                self.assertIsNone(kwargs['memory_limit'])
                self.assertTrue(kwargs['wait_for_resources'])
                (folder/'generated.png').write_bytes(raster)
            with patch.object(multimedia_profile,'installed',return_value=True),patch.object(video_visuals,'ROOT',root),patch.object(video_visuals,'supervised',side_effect=mock_supervised):
                data,source=video_visuals.generate('A lantern',wait_for_resources=True)
                self.assertEqual(data,raster)
                self.assertEqual(source['model_receipt_sha256'],hashlib.sha256(receipt.read_bytes()).hexdigest())
                self.assertEqual(source['model_revision'],multimedia_profile.REVISION)
                self.assertNotIn('model_receipt',source)
