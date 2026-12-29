from dataclasses import replace
import unittest
from cobble.requirements_graph import GATES, next_ready, ordering, validate_graph

class RequirementsGraph(unittest.TestCase):
    def test_windows_depends_on_real_acceptance_not_optional_game_assets(self):
        gates=validate_graph()
        order=ordering()
        self.assertEqual(order[-1],'windows_release')
        self.assertIn('native_windows_gui_launch',gates['desktop_conversation'].required_evidence)
        self.assertEqual([g.name for g in next_ready()],['scope_and_reference'])
        self.assertEqual({g.name for g in next_ready(('scope_and_reference',))},
                         {'local_models','work_lifecycle'})
        self.assertNotIn('windows_release',{g.name for g in next_ready(('scope_and_reference',))})

    def test_fails_closed_on_missing_scope_or_cycle(self):
        with self.assertRaises(ValueError):
            validate_graph(GATES[:-1])
        with self.assertRaises(ValueError):
            validate_graph((replace(GATES[0],depends_on=('windows_release',)),*GATES[1:]))
