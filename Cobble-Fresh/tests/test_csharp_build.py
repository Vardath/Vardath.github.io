from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from cobble.csharp_build import REQUEST,collect_cs

class CSharpBuild(TestCase):
    def test_only_source_is_copied_no_project_hooks_or_unrelated_data(self):
        with TemporaryDirectory() as folder:
            root=Path(folder)
            src=root/'source'; src.mkdir()
            stage=root/'stage'; stage.mkdir()
            (src/'Program.cs').write_text('System.Console.WriteLine("fixture");')
            (src/'Injected.csproj').write_text('<Target Name="Other" BeforeTargets="Build" />')
            (src/'Directory.Build.targets').write_text('must not be read')
            (src/'other-data.txt').write_text('unrelated')
            self.assertEqual(collect_cs(src,stage),1)
            self.assertEqual(tuple(p.name for p in stage.iterdir()),('Program.cs',))
            self.assertIsNotNone(REQUEST.fullmatch('Build this C# application as example.exe.'))
