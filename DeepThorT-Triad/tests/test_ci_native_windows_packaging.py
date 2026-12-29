"""Probe contracts; model choice and actual .exe output are Windows-only."""
import copy,json,tempfile,unittest
from pathlib import Path
from ci_native_windows_packaging import CASES,questions,checked_decisions
from deepthort_local.triad_profiles import ALL_PROFILES

class PackagingFixtureTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.work=Path(self.tmp.name)
        self.expected=questions(self.work)
        self.native={'role':'janus','revision':ALL_PROFILES['janus'][2],'pid':123,'rows':[]}
        for row in self.expected:
            answer={'kind':'chat','source':None,'output':None} if row['kind']=='question' else {'kind':'build','source':0,'output':0}
            self.native['rows'].append(dict(row,answer=json.dumps(answer),generation={'budget_observed':True}))
    def test_exact_existing_routes_and_question(self):
        self.assertEqual(list(checked_decisions(self.native,self.expected)),list(CASES)+['question'])
        for name,row in CASES.items():
            self.assertEqual(set(x.name for x in (self.work/name).iterdir()),set(row['files']))
            self.assertIn(row['entry'],self.expected[list(CASES).index(name)]['packet'])
    def test_native_build_intent_constrains_only_offered_indices(self):
        from deepthort_local.chat_action_router import typed_generation_schema
        schema=json.loads(typed_generation_schema([{'role':'user','content':self.expected[0]['packet']}]))
        build,chat=schema['anyOf']
        self.assertEqual(build['properties']['source']['enum'],[None,0])
        self.assertEqual(build['properties']['output']['enum'],[None,0])
        self.assertEqual(chat['properties']['kind']['enum'],['chat'])
        self.assertEqual(chat['properties']['source']['type'],'null')
        schema=json.loads(typed_generation_schema([{'role':'user','content':self.expected[-1]['packet']}]))
        self.assertEqual(schema['anyOf'][0]['properties']['source']['enum'],[None])
    def test_bad_native_classification_not_silently_corrected(self):
        for field,value in [('answer','{"kind":"build","source":0,"output":1}'),('packet','another prompt'),('generation',{'budget_observed':False})]:
            n=copy.deepcopy(self.native);n['rows'][0][field]=value
            with self.assertRaises(ValueError):checked_decisions(n,self.expected)
        n=copy.deepcopy(self.native);n['rows'][-1]['answer']='{"kind":"build","source":null,"output":null}'
        with self.assertRaises(ValueError):checked_decisions(n,self.expected)
if __name__=='__main__':unittest.main()
