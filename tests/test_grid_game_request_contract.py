"""Grid requests retain explicit constraints and independently verify model output."""
import json
import tempfile
import unittest
from unittest.mock import Mock
from deepthort_local import game_project_generation as game
from deepthort_local.chat_action_router import prepare_typed,resolve

REQUEST=('Generate grid game named Echo Vault. Use a 7 by 5 grid, cell size 32, starting cell [0,0], '
         'goal at [6,4], exactly four walls and three distinct collectibles away from the start and goal. '
         'All collectibles and the goal must be reachable. Save editable Godot 4 project in echo-vault.zip.')
SPEC=dict(title='Echo Vault',width=7,height=5,cell_size=32,start=[0,0],goal=[6,4],
          walls=[[1,1],[2,2],[3,3],[4,2]],collectibles=[[2,1],[3,2],[4,3]])

class ContractTests(unittest.TestCase):
    def test_explicit_dimensions_counts_and_positions(self):
        self.assertEqual(game.request_constraints(REQUEST),dict(width=7,height=5,cell_size=32,start=[0,0],
            goal=[6,4],walls_count=4,collectibles_count=3))
        self.assertEqual(game.checked_request(SPEC,REQUEST),SPEC)
        with self.assertRaisesRegex(ValueError,'walls_count'):
            game.checked_request(dict(SPEC,walls=SPEC['walls'][:3]),REQUEST)
        with self.assertRaisesRegex(ValueError,'distinct'):
            game.checked_request(dict(SPEC,collectibles=[[1,1],[3,2],[4,3]]),REQUEST)
    def test_ambiguous_count_not_silently_selected(self):
        self.assertNotIn('walls_count',game.request_constraints('three walls or four walls'))
    def test_model_repair_receives_actual_failure(self):
        proposed=dict(SPEC,walls=SPEC['walls'][:3])
        client=Mock()
        client.chat.side_effect=[json.dumps(dict(spec=proposed,output='echo-vault.zip')),json.dumps(dict(spec=SPEC,output='echo-vault.zip'))]
        with tempfile.TemporaryDirectory() as project:
            result=prepare_typed(client,'grid',resolve(REQUEST),REQUEST,project)
        self.assertEqual(result['spec'],SPEC)
        self.assertEqual(client.chat.call_count,2)
        self.assertIn('walls_count = 4',client.chat.call_args.args[1])
    def test_model_selects_validated_layout_after_repeated_bad_spec(self):
        proposed=dict(SPEC,walls=SPEC['walls'][:3])
        client=Mock(); response=json.dumps(dict(spec=proposed,output='echo-vault.zip'))
        client.chat.side_effect=[response,response,json.dumps({'choice':2})]
        with tempfile.TemporaryDirectory() as project:
            result=prepare_typed(client,'grid',resolve(REQUEST),REQUEST,project)
        self.assertEqual(result['spec'],game.valid_layout_options(proposed,REQUEST)[1])
        self.assertEqual(client.chat.call_count,3)
    def test_bad_second_result_fails_closed(self):
        proposed=dict(SPEC,walls=SPEC['walls'][:3])
        client=Mock()
        client.chat.side_effect=[json.dumps(dict(spec=proposed,output='echo-vault.zip'))]*2+[json.dumps({'choice':99})]
        with tempfile.TemporaryDirectory() as project:
            with self.assertRaisesRegex(ValueError,'did not select'):
                prepare_typed(client,'grid',resolve(REQUEST),REQUEST,project)
        self.assertEqual(client.chat.call_count,3)

if __name__=='__main__':unittest.main()
