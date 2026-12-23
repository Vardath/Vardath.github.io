import json
import tempfile
import unittest
from pathlib import Path

from ci_native_grid_game import (REQUEST,check_draft,verify_native_trace,verify_zip,route,engine_source,unpack_engine)
from deepthort_local import game_project_generation as game

BASE=dict(title='Echo Vault',width=7,height=5,cell_size=32,start=[0,0],goal=[6,4],
          walls=[[1,1],[2,2],[3,3],[4,2]],collectibles=[[2,1],[3,2],[4,3]])
BAD=dict(BASE,collectibles=[[1,1],[2,2],[3,3]])
def wrap(spec):return dict(spec=spec,output='echo-vault.zip')
def call(value):return dict(answer=json.dumps(value),generation={'budget_observed':True})

class NativeGridTests(unittest.TestCase):
    def test_direct_and_selected_alternative(self):
        self.assertEqual(verify_native_trace(wrap(BASE),[call(wrap(BASE))])['rejected_proposals'],0)
        opts=game.valid_layout_options(BAD,REQUEST)
        self.assertEqual(verify_native_trace(wrap(opts[1]),[call(wrap(BAD)),call(wrap(BAD)),call({'choice':2})])['rejected_proposals'],2)
        with self.assertRaises(ValueError):
            verify_native_trace(wrap(opts[1]),[call(wrap(BAD)),call(wrap(BAD)),call({'choice':1})])
        with self.assertRaises(ValueError):verify_native_trace(wrap(BASE),[call(wrap(BASE)),call(wrap(BASE))])
    def test_choice_schema_offers_only_actual_validated_layout_numbers(self):
        from deepthort_local.chat_action_router import typed_generation_schema
        choices=game.valid_layout_options(BAD,REQUEST)
        offered=[{'choice':i+1,'walls':v['walls'],'collectibles':v['collectibles']} for i,v in enumerate(choices)]
        def schema(options):
            prompt='COBBLE_TYPED_GRID_LAYOUT_CHOICE\nOPTIONS: '+json.dumps(options)+'\nUSER REQUEST: '+REQUEST
            return typed_generation_schema([{'role':'user','content':prompt}])
        self.assertEqual(json.loads(schema(offered))['properties']['choice']['enum'],[1,2,3,4])
        self.assertIsNone(schema([{'choice':0}]))
        self.assertIsNone(schema([{'choice':True}]))
        self.assertIsNone(schema([{'choice':1},{'choice':1}]))
        self.assertIsNone(schema([]))

    def test_archive_and_route(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'spec.json').write_text(json.dumps(BASE))
            plan,_=game.review(root,'spec.json','echo-vault.zip');r=game.execute(root,plan)
            raw,data=verify_zip(root,dict(draft=wrap(BASE),source_receipt=r))
            self.assertEqual(len(data),5)
            self.assertTrue(route(BASE))
            self.assertIn('scene._unhandled_input',engine_source(route(BASE)))
            with self.assertRaises(ValueError):engine_source(['KEY_UP; quit()'])
            (root/'echo-vault.zip').write_bytes(raw+b'bad')
            with self.assertRaises(ValueError):verify_zip(root,dict(draft=wrap(BASE),source_receipt=r))
    def test_unpinned_archive_never_extracted(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);archive=root/'bad.zip';archive.write_bytes(b'not pinned')
            with self.assertRaises(ValueError):unpack_engine(archive,root)
            self.assertFalse((root/'engine').exists())

if __name__=='__main__':unittest.main()
