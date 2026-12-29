from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from cobble.project_inventory import detect_workspace,explain_inventory

class ProjectInventory(TestCase):
    def test_manifest_and_tool_are_reported_separately_from_build(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'project.godot').write_text('fixture')
            (root/'hello.csproj').touch()
            (root/'not-a-manifest.txt').write_text('Private synthetic data we do not inspect')
            rows=detect_workspace(root,lookup=lambda tool: '/fixture/dotnet' if tool=='dotnet' else None)
            self.assertEqual([(r.kind,r.discoverable) for r in rows],[('.NET',True),('Godot',False)])
            self.assertIn('haven’t run a build',explain_inventory(root))
