import copy,json,tempfile,unittest
from pathlib import Path
from ci_canon_quest_evidence import ledger_fixture,BOOK,verify_quest,route,REQUEST
from tests.test_canon_quest import fixture
from deepthort_local import canon_quest as quest
class QuestEvidenceTests(unittest.TestCase):
    def test_exact_native_provenance_and_choice_replay(self):
        raw,s=fixture();self.assertEqual(raw,ledger_fixture())
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder);(p/'chronicle.json').write_bytes(raw);(p/'excerpt.txt').write_bytes(BOOK)
            bad=copy.deepcopy(s);bad['origin_map']['walls']=[[1,1],bad['origin_map']['artifact_cell'],[3,3]]
            choices=quest.layout_options(bad,REQUEST);spec=choices[1]
            draft=dict(spec=spec,output='quest.zip')
            calls=[{'answer':json.dumps(dict(spec=bad,output='quest.zip')),'generation':{'budget_observed':True}}]*2+[{'answer':json.dumps({'choice':2}),'generation':{'budget_observed':True}}]
            (p/'spec.json').write_text(json.dumps(spec));plan,_=quest.review(p,'spec.json','quest.zip');receipt=quest.execute(p,plan)
            blob=(p/'quest.zip').read_bytes();_,m=verify_quest(blob,draft,calls,raw,BOOK,receipt)
            self.assertTrue(route(m['origin_map'],m['origin_map']['start'],m['origin_map']['artifact_cell']))
            with self.assertRaises(ValueError):verify_quest(blob,draft,calls,raw,BOOK+b'x',receipt)
            wrong=copy.deepcopy(calls);wrong[-1]['answer']=json.dumps({'choice':1})
            with self.assertRaises(ValueError):verify_quest(blob,draft,wrong,raw,BOOK,receipt)
if __name__=='__main__':unittest.main()
