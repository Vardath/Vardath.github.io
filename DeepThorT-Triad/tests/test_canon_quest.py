import copy,io,json,tempfile,unittest,zipfile
from pathlib import Path
from unittest.mock import Mock
from deepthort_local import canon_quest as quest
from deepthort_local.chat_action_router import resolve,prepare_typed
PASSAGE='The glass river remembered a name the city had forgotten.'
BOOK=('Chapter two. The traveller crossed the bridge. '+PASSAGE+' At sunrise the bells rang.').encode()
REQUEST=('Build branch-aware canon quest from chronicle.json and excerpt.txt. Origin branch origin year 650; target branch divergent year 150. '
         'Artifact id copy-1; publication subject local-edition. 5 by 5 maps each, 2 walls each. Save quest.zip.')
def fixture():
    def event(id,branch,year,kind,subject,prop,value):
        return dict(id=id,branch=branch,year=year,kind=kind,subject=subject,property=prop,value=value)
    data=dict(schema='cobble-branch-ledger-v1',branches=[dict(id='origin',parent=None,fork_year=None),dict(id='divergent',parent='origin',fork_year=100)],
       events=[event('pub-origin','origin',600,'fact','local-edition','publication','published'),
          event('pub-alt','divergent',150,'fact','local-edition','publication','unwritten'),
          event('source-origin','origin',600,'artifact','copy-1','origin','origin'),
          event('text-origin','origin',600,'artifact','copy-1','passage',PASSAGE),
          event('source-alt','divergent',150,'artifact','copy-1','origin','origin'),
          event('text-alt','divergent',150,'artifact','copy-1','passage',PASSAGE),
          event('other-origin','origin',100,'fact','archive','color','blue'),
          event('other-target','divergent',150,'fact','archive','color','green')])
    spec=dict(canon='chronicle.json',manuscript='excerpt.txt',title='Glass River',origin_branch='origin',origin_year=650,target_branch='divergent',target_year=150,
        artifact='copy-1',publication_subject='local-edition',origin_map=dict(width=5,height=5,start=[0,0],goal=[4,4],walls=[[1,1],[2,2]],artifact_cell=[2,0]),
        target_map=dict(width=5,height=5,start=[0,0],goal=[4,4],walls=[[1,2],[3,3]]))
    return json.dumps(data).encode(),spec
class QuestTests(unittest.TestCase):
    def test_exact_passage_and_branch_status(self):
        raw,s=fixture();payload,e=quest.generate(s,raw,BOOK)
        self.assertEqual(e['passage'],PASSAGE)
        self.assertEqual(e['records']['origin']['publication']['value'],'published')
        self.assertEqual(e['records']['target']['publication']['value'],'unwritten')
        self.assertEqual(e['records']['target']['artifact_origin']['value'],'origin')
        with zipfile.ZipFile(io.BytesIO(payload)) as z:self.assertEqual(set(z.namelist()),{'project.godot','quest.tscn','quest.gd','quest.json'})
        with self.assertRaises(ValueError):quest.generate(s,raw,b'rewritten passage')
        changed=json.loads(raw);changed['events'][1]['value']='published'
        with self.assertRaises(ValueError):quest.generate(s,json.dumps(changed).encode(),BOOK)
    def test_guard_and_model_route(self):
        raw,s=fixture();client=Mock();client.chat.return_value=json.dumps(dict(spec=s,output='quest.zip'))
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder);(p/'chronicle.json').write_bytes(raw);(p/'excerpt.txt').write_bytes(BOOK)
            draft=prepare_typed(client,'quest',resolve(REQUEST),REQUEST,p,paths=['chronicle.json','excerpt.txt'])
            self.assertEqual(draft['spec'],s)
            (p/'spec.json').write_text(json.dumps(s));plan,_=quest.review(p,'spec.json','quest.zip')
            (p/'excerpt.txt').write_bytes(BOOK+b'changed')
            with self.assertRaises(ValueError):quest.execute(p,plan)
            self.assertFalse((p/'quest.zip').exists())
        altered=dict(s,origin_year=651)
        with self.assertRaises(ValueError):quest.checked_request(altered,REQUEST)
    def test_repeated_invalid_native_layout_uses_explicit_valid_choice(self):
        raw,s=fixture();bad=copy.deepcopy(s);bad['origin_map']['walls']=[[1,1],bad['origin_map']['artifact_cell'],[3,3]]
        client=Mock();response=json.dumps(dict(spec=bad,output='quest.zip'))
        client.chat.side_effect=[response,response,json.dumps({'choice':2})]
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'chronicle.json').write_bytes(raw);(p/'excerpt.txt').write_bytes(BOOK)
            draft=prepare_typed(client,'quest',resolve(REQUEST),REQUEST,p,paths=['chronicle.json','excerpt.txt'])
            self.assertEqual(draft['spec'],quest.layout_options(bad,REQUEST)[1])
            self.assertEqual(client.chat.call_count,3)
            self.assertIn('COBBLE_TYPED_QUEST_LAYOUT_CHOICE',client.chat.call_args.args[1])
    def test_invalid_reachability_and_artifact_identity(self):
        raw,s=fixture();b=copy.deepcopy(s);b['origin_map']['walls']=[[1,0],[0,1]]
        with self.assertRaises(ValueError):quest.generate(b,raw,BOOK)
        b=json.loads(raw);b['events'][5]['value']='different'
        with self.assertRaises(ValueError):quest.generate(s,json.dumps(b).encode(),BOOK)
if __name__=='__main__':unittest.main()
