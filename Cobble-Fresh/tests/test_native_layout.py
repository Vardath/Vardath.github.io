from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cobble.native_source import native_entries, snapshot
from cobble.source_dispatch import source_kind


class NativeLayout(unittest.TestCase):
    def test_detect_nested_src_without_mixing_in_unrelated_root_sources(self):
        with TemporaryDirectory() as folder:
            root=Path(folder).resolve()
            for directory in ('src/numbers','include/numbers','snapshot'):
                (root/directory).mkdir(parents=True)
            for name in ('src/main.cpp','src/numbers/score.cpp','include/numbers/score.hpp','example.cpp'):
                (root/name).write_text('// fixture\n')
            self.assertEqual(source_kind(root),('C++',))
            inputs,hashes=snapshot(root,root/'snapshot','C++')
            self.assertEqual({p.relative_to(root/'snapshot').as_posix() for p in inputs},
                             {'src/main.cpp','src/numbers/score.cpp'})
            self.assertEqual(set(hashes),{'src/main.cpp','src/numbers/score.cpp','include/numbers/score.hpp'})
            (root/'main.cpp').touch()
            self.assertEqual(len(native_entries(root,'C++')),2)
            with self.assertRaisesRegex(ValueError,'exactly one'):
                snapshot(root,root/'snapshot','C++')

    def test_symlinked_include_does_not_import_external_files(self):
        with TemporaryDirectory() as folder:
            root=Path(folder).resolve()
            (root/'project').mkdir()
            (root/'outside').mkdir()
            (root/'outside'/'hidden.hpp').write_text('not part of the project')
            (root/'project'/'main.cpp').touch()
            try:
                (root/'project'/'include').symlink_to(root/'outside',target_is_directory=True)
            except (OSError,NotImplementedError):
                self.skipTest('Directory links unavailable')
            with self.assertRaisesRegex(ValueError,'ordinary folders'):
                snapshot(root/'project',root/'stage','C++')
            self.assertFalse((root/'stage'/'include'/'hidden.hpp').exists())
