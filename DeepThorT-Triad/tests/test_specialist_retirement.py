"""A title cited in a brief must not turn an app build into a game extraction."""
import tempfile
import unittest
from pathlib import Path

from deepthort_local.agent_plan import project_kind
from deepthort_local.chat_action_router import actions, resolve
from deepthort_local.engine_environment import inspect_engine_environment


class SpecialistRetirementTests(unittest.TestCase):
    def test_title_in_app_brief_does_not_enable_extraction(self):
        request = (
            r'Build a general-purpose Windows desktop app in D:\NewApp using D:\OldApp as reference.'
            '\nUsers may write software in many languages and make games or X4 mods.'
            '\nImplement background jobs and a responsive chat interface.'
        )
        self.assertEqual(project_kind(request), 'general')
        registry = str(actions()).casefold()
        for marker in ('x4', 'materialize_native_draft', 'export_draft_mesh'):
            self.assertNotIn(marker, registry)
        self.assertIsNone(resolve('Extract X4 references'))

    def test_generic_xml_does_not_trigger_game_tools(self):
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            file = project / 'content.xml'
            file.write_text('<report/>', encoding='utf-8')
            report = inspect_engine_environment(project, tools={})
            self.assertNotIn('x4', str(report).casefold())
            self.assertEqual(file.read_text(encoding='utf-8'), '<report/>')
