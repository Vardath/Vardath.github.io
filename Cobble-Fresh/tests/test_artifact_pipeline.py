from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from cobble.artifact_pipeline import CommandCase, build_reviewed_c

class ArtifactPipeline(unittest.TestCase):
    def test_refuses_untested_or_changed_source_before_compiling(self):
        with TemporaryDirectory() as path:
            root=Path(path)
            contents=b'int main(void){return 0;}\n'
            (root/'main.c').write_bytes(contents)
            expected={'main.c':sha256(contents).hexdigest()}
            with self.assertRaises(ValueError):
                build_reviewed_c(root,('main.c',),'app',(),provenance=expected)
            (root/'main.c').write_bytes(b'int main(void){return 1;}\n')
            with self.assertRaises(ValueError):
                build_reviewed_c(root,('main.c',),'app',(CommandCase((),''),),provenance=expected)
            self.assertFalse((root/'app').exists())

    @unittest.skipUnless(Path('/usr/bin/gcc').is_file(),'native test runner needs GCC')
    def test_compiles_reopens_and_late_failure_is_not_a_receipt(self):
        with TemporaryDirectory() as path:
            root=Path(path)
            contents=b'int main(void){return 0;}\n'
            (root/'main.c').write_bytes(contents)
            expected={'main.c':sha256(contents).hexdigest()}
            result=build_reviewed_c(root,('main.c',),'app',(CommandCase((),''),),provenance=expected)
            self.assertEqual(result.checked_cases,1)
            self.assertEqual(result.sha256,sha256(result.binary.read_bytes()).hexdigest())
            with self.assertRaises(RuntimeError):
                build_reviewed_c(root,('main.c',),'failed-app',(CommandCase((),'missing'),),provenance=expected)

    def test_native_and_cross_platform_labeling_remain_distinct(self):
        from cobble.artifact_pipeline import executable_observation,native_binary_name
        self.assertEqual(native_binary_name('calculator',platform='win32'),'calculator.exe')
        self.assertEqual(native_binary_name('calculator',platform='linux'),'calculator')
        self.assertIn('native Windows',executable_observation(2,platform='win32'))
        self.assertIn('not verified',executable_observation(2,'windows-cross','linux'))
