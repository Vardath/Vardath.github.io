import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from deepthort_local import canon_ledger as l,canon_scene_context as c,scene_options
from deepthort_local.chat_action_router import resolve,prepare_typed
from tests.test_canon_audit import LEDGER,RAW,PASSAGE,ev

CREATE={'base':None,'add_branches':LEDGER['branches'],'add_events':LEDGER['events'],'retrospective':False}
EXTEND={'base':'canon.json','add_branches':[{'id':'C','parent':'B','fork_year':900}],
        'add_events':[ev('C1','C',900,'fact','ledger','printed','yes')],'retrospective':False}
SELECT={'canon':'canon.json','branch':'B','year':701,'select':[
    {'key':'printed','kind':'fact','subject':'ledger','property':'printed'},
    {'key':'curator-belief','kind':'belief','subject':'curator','property':'printed'},
    {'key':'shared-passage','kind':'artifact','subject':'copy','property':'passage'},
    {'key':'landmark','kind':'fact','subject':'stone','property':'installed'}]}
class CanonLedgerTests(unittest.TestCase):
    def test_create_and_extend_are_new_snapshots(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve()
            (root/'create.json').write_text(json.dumps(CREATE))
            plan,_=l.review(root,'create.json','canon.json')
            l.execute(root,plan);before=(root/'canon.json').read_bytes()
            (root/'extend.json').write_text(json.dumps(EXTEND))
            plan,_=l.review(root,'extend.json','next.json')
            l.execute(root,plan)
            self.assertEqual((root/'canon.json').read_bytes(),before)
            old=json.loads(before);new=json.loads((root/'next.json').read_text())
            self.assertEqual(new['events'][:-1],old['events'])
            self.assertEqual(new['branches'][:-1],old['branches'])
            self.assertEqual(c.project(dict(SELECT,branch='C',year=900),(root/'next.json').read_bytes())[0]['facts']['printed'],'yes')
            self.assertEqual(c.project(SELECT,before)[0]['facts']['printed'],'no')
    def test_preserves_artifact_provenance_and_cannot_rewrite_existing_event(self):
        wrong=copy.deepcopy(EXTEND)
        wrong['add_events']=[ev('B1','C',900,'fact','ledger','printed','yes')]
        with self.assertRaises(ValueError):l.merge(wrong,RAW)
        wrong['add_events']=[ev('C2','C',900,'artifact','copy','passage','Altered')]
        with self.assertRaisesRegex(ValueError,'unambiguous'):l.merge(wrong,RAW)
    def test_retroactive_event_requires_explicit_review(self):
        revised=dict(EXTEND,add_branches=[],add_events=[ev('A6','A',200,'fact','stone','installed','no')])
        with self.assertRaisesRegex(ValueError,'Retroactive'):l.merge(revised,RAW)
        revised['retrospective']=True
        output,ids=l.merge(revised,RAW)
        self.assertEqual(ids,['A6'])
        self.assertEqual(c.project(SELECT,output)[0]['facts']['landmark'],'no')
    def test_exact_projection_matches_existing_scene_draft_tool(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve();(root/'canon.json').write_bytes(RAW)
            (root/'select.json').write_text(json.dumps(SELECT))
            plan,_=c.review(root,'select.json','facts.json')
            receipt=c.execute(root,plan)
            self.assertEqual(receipt['event_ids']['landmark'],'A1')
            facts=json.loads((root/'facts.json').read_text())['facts']
            self.assertEqual(facts['printed'],'no');self.assertEqual(facts['curator-belief'],'yes')
            self.assertEqual(facts['shared-passage'],PASSAGE)
            s={'canon':'facts.json','options':[
              {'angle':'Return the copy','voice':'Sparse','viewpoint':'Keeper','prose':'He carried the copy home.','facts':{'printed':'no','shared-passage':PASSAGE}},
              {'angle':'Hide the copy','voice':'Flowing','viewpoint':'Keeper','prose':'The words would outlive the ink, but not here.','facts':{'curator-belief':'yes','landmark':'yes'}}]}
            (root/'scene.json').write_text(json.dumps(s));p,_=scene_options.review(root,'scene.json','draft.json')
            self.assertFalse(scene_options.execute(root,p)['canon_changed'])
            self.assertEqual((root/'canon.json').read_bytes(),RAW)
    def test_unknown_event_not_invented(self):
        s=dict(SELECT,year=550)
        with self.assertRaisesRegex(ValueError,'unknown'):c.project(s,RAW)
    def test_changed_base_blocks_publication(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve();(root/'canon.json').write_bytes(RAW);(root/'extend.json').write_text(json.dumps(EXTEND))
            plan,_=l.review(root,'extend.json','next.json')
            (root/'canon.json').write_bytes(RAW+b' ')
            with self.assertRaises(ValueError):l.execute(root,plan)
    def test_chat_binding_for_create_extend_and_project(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve();(root/'canon.json').write_bytes(RAW)
            client=Mock()
            for ask,s,out in [('create canon ledger',CREATE,'created.json'),('extend canon ledger using canon.json',EXTEND,'next.json'),('prepare scene canon for canon.json',SELECT,'facts.json')]:
                client.chat.return_value=json.dumps({'spec':s,'output':out})
                row=resolve(ask);self.assertIsNotNone(row)
                self.assertEqual(prepare_typed(client,'s',row,ask,root,['canon.json'])['spec'],s)
            client.chat.return_value=json.dumps({'spec':dict(EXTEND,base=None),'output':'b.json'})
            with self.assertRaisesRegex(ValueError,'selected base'):
                prepare_typed(client,'s',resolve('extend canon ledger'),'extend canon ledger using canon.json',root,['canon.json'])
