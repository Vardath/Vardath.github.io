import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import ci_hosted_model_cache as cache
import download_model
from deepthort_local.triad_profiles import model_path


class CacheTests(unittest.TestCase):
    def test_budget_preserves_free_allocation(self):
        self.assertTrue(cache.can_save(cache.SIZE+1_000_000,3_942_015_303))
        self.assertFalse(cache.can_save(cache.SIZE+1_000_000,5_000_000_000))
        self.assertFalse(cache.can_save(0,0))
        self.assertFalse(cache.can_save(cache.SIZE+1_000_001,0))

    def test_restored_candidate_never_serves_as_a_receipt(self):
        with tempfile.TemporaryDirectory() as td:
            # Windows tempfile may use a short DOS alias for its parent;
            # production paths are resolved by require_hosted and cache_directory.
            root=Path(td).resolve(strict=True)/'installed'
            root.mkdir()
            folder=Path(td).resolve(strict=True)/cache.CACHE_FOLDER
            folder.mkdir()
            (folder/cache.WEIGHT).write_bytes(b'BAD')
            (folder/'native-smoke.json').write_text('not a receipt')
            with patch.object(cache,'cache_directory',return_value=folder),patch.object(cache,'SIZE',3):
                self.assertTrue(cache.restore(root))
                self.assertFalse(cache.restore(root))
            target=model_path(cache.ROLE,root)/cache.WEIGHT
            self.assertEqual(target.read_bytes(),b'BAD')
            self.assertFalse((target.parent/'native-smoke.json').exists())
            self.assertFalse((target.parent/'verified-install.json').exists())
            from ci_hosted_model_download import HostedTransferGate
            self.assertFalse(download_model.verify(target,{'size':3,'digest':hashlib.sha256(b'YES').hexdigest()},HostedTransferGate()))

    def test_cache_never_overwrites_existing_candidate(self):
        with tempfile.TemporaryDirectory() as td:
            folder=Path(td).resolve(strict=True)/cache.CACHE_FOLDER
            folder.mkdir()
            root=Path(td).resolve(strict=True)/'installed'
            root.mkdir()
            (folder/cache.WEIGHT).write_bytes(b'YES')
            target=model_path(cache.ROLE,root)/cache.WEIGHT
            target.parent.mkdir(parents=True)
            target.write_bytes(b'OLD')
            with patch.object(cache,'cache_directory',return_value=folder),patch.object(cache,'SIZE',3):
                self.assertFalse(cache.restore(root))
            self.assertEqual(target.read_bytes(),b'OLD')

    def test_invalid_cache_is_optional_and_host_scope_is_required(self):
        self.assertFalse(cache.optional(lambda _: (_ for _ in ()).throw(OSError()),Path('.')))
        with tempfile.TemporaryDirectory() as td, patch.dict('os.environ',{},clear=True):
            with self.assertRaises(RuntimeError):
                cache.cache_directory(Path(td))

    def test_unavailable_or_over_budget_cache_never_publishes(self):
        with tempfile.TemporaryDirectory() as td:
            folder=Path(td).resolve(strict=True)/cache.CACHE_FOLDER
            with patch.object(cache,'cache_directory',return_value=folder),patch.object(cache,'public_usage',return_value=8_999_999_999):
                self.assertFalse(cache.seed(Path(td)))
            self.assertFalse(folder.exists())
            self.assertFalse((folder.parent/(cache.CACHE_FOLDER+'.ready')).exists())
