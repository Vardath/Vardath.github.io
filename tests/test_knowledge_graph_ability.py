import copy
import json
import tempfile
import unittest
from pathlib import Path
from deepthort_local.knowledge_graph import build,review,execute

RAW=b'Granite implements source code.\nJANUS coordinates Granite.\n'
def loc(line,quote):return {'line':line,'start':0,'quote':quote}
SPEC={'document':'source.txt','nodes':[
    {'id':'granite','label':'Granite','kind':'worker','evidence':loc(1,'Granite implements source code.')},
    {'id':'janus','label':'JANUS','kind':'worker','evidence':loc(2,'JANUS coordinates Granite.')}],
    'edges':[{'from':'janus','to':'granite','predicate':'coordinates','evidence':loc(2,'JANUS coordinates Granite.')}]}
class GraphTests(unittest.TestCase):
    def test_graph_and_adjacency(self):
        g=build(SPEC,RAW)
        self.assertEqual(g['adjacency']['janus']['outgoing'],['e1'])
        self.assertEqual(g['adjacency']['granite']['incoming'],['e1'])
        self.assertEqual(g['edges'][0]['status'],'reviewed_assertion_not_verified')
        self.assertFalse(g['claims_verified']);self.assertFalse(g['authority'])
    def test_external_relationship_path_retains_source_edge_evidence(self):
        from unittest.mock import patch
        s=copy.deepcopy(SPEC);s['relationship_query']={'source':'janus','target':'granite'}
        found={'status':'path_found','path':['janus','granite'],'reachable':['granite'],'acyclic':True,'evidence_scope':'supplied_edges_only'}
        with patch('deepthort_local.intelligence_runtime.invoke',return_value=found) as run:
            result=build(s,RAW)['relationship_analysis']
            self.assertEqual(result['path_edge_ids'],[['e1']])
            self.assertTrue(result['independent_structure_checked'])
            self.assertFalse(result['claims_verified'])
            run.assert_called_once_with('--relationships',{'nodes':['granite','janus'],'edges':[['janus','granite']],'source':'janus','target':'granite'})
        with patch('deepthort_local.intelligence_runtime.invoke',return_value=dict(found,path=['janus','granite','janus','granite'])):
            with self.assertRaisesRegex(ValueError,'unobserved edge'):build(s,RAW)
        for invalid in (dict(found,reachable=[]),dict(found,acyclic=False),
                        dict(found,path=None,status='no_path')):
            with patch('deepthort_local.intelligence_runtime.invoke',return_value=invalid):
                with self.assertRaises(ValueError):build(s,RAW)
    def test_conditional_semantics_retains_exact_predicate_and_premises(self):
        from unittest.mock import patch
        raw=b'A contains B.\nB contains C.\nC coordinates D.\n'
        s={'document':'source.txt','nodes':[
            {'id':i.lower(),'label':i,'kind':'entity','evidence':loc(line,quote)}
            for i,line,quote in [('A',1,'A contains B.'),('B',1,'A contains B.'),('C',2,'B contains C.'),('D',3,'C coordinates D.')]],
            'edges':[{'from':a,'to':b,'predicate':predicate,'evidence':loc(line,quote)}
              for a,b,predicate,line,quote in [('a','b','contains',1,'A contains B.'),('b','c','contains',2,'B contains C.'),('c','d','coordinates',3,'C coordinates D.')]],
            'semantic_query':{'source':'a','target':'c','predicate':'contains','assume_transitive':True}}
        with patch('deepthort_local.intelligence_runtime.invoke',return_value={'entailed':True}) as run:
            result=build(s,raw)['semantic_analysis']
            self.assertEqual(result['premise_edge_ids'],['e1','e2'])
            self.assertEqual(result['status'],'conditionally_entailed')
            self.assertFalse(result['claims_verified'])
            self.assertFalse(result['authority'])
            self.assertEqual(run.call_args.args[1]['edges'],[{'id':'e1','from':'a','to':'b'},{'id':'e2','from':'b','to':'c'}])
        s['semantic_query']['target']='d'
        with patch('deepthort_local.intelligence_runtime.invoke',return_value={'entailed':False}):
            self.assertEqual(build(s,raw)['semantic_analysis']['status'],'not_entailed')
        with patch('deepthort_local.intelligence_runtime.invoke',return_value={'entailed':True}):
            with self.assertRaisesRegex(ValueError,'independent premise'):build(s,raw)
        s['semantic_query']['assume_transitive']=False
        with self.assertRaises(ValueError):build(s,raw)

    def test_explicit_constraints_preserve_assertions_and_independently_check(self):
        from unittest.mock import patch
        s=copy.deepcopy(SPEC)
        s['constraint_query']=[{'id':'r1','source':'janus','predicate':'coordinates','target_kind':'artifact',
                                'min_count':1,'max_count':1}]
        wanted={'conforms':False,'violations':[{'rule_id':'r1','constraint':'target_kind'}]}
        with patch('deepthort_local.intelligence_runtime.invoke',return_value=wanted) as run:
            graph=build(s,RAW)
            result=graph['constraint_analysis']
            self.assertEqual(result['violations'],wanted['violations'])
            self.assertEqual(result['premise_receipts'],[{'rule_id':'r1','source_node_id':'janus',
                'observed_edge_ids':['e1'],'observed_target_count':1,
                'observed_targets':[{'node_id':'granite','kind':'worker'}],
                'target_kind_mismatch_ids':['granite'],'violations':['target_kind']}])
            self.assertFalse(result['claims_verified']);self.assertFalse(result['authority'])
            self.assertEqual(graph['edges'][0]['status'],'reviewed_assertion_not_verified')
            self.assertEqual(run.call_args.args[0],'--graph-constraints')
            self.assertEqual(run.call_args.args[1]['edges'],[{'id':'e1','from':'janus','to':'granite','predicate':'coordinates'}])
        with patch('deepthort_local.intelligence_runtime.invoke',return_value={'conforms':True,'violations':[]}):
            with self.assertRaisesRegex(ValueError,'independent constraint'):build(s,RAW)
        s['constraint_query'][0]['max_count']=0
        with self.assertRaises(ValueError):build(s,RAW)

    def test_bad_evidence_and_dangling_edge(self):
        for field,value in [('line',1),('start',1),('quote','Invented')]:
            s=copy.deepcopy(SPEC);s['edges'][0]['evidence'][field]=value
            with self.assertRaises(ValueError):build(s,RAW)
        s=copy.deepcopy(SPEC);s['edges'][0]['to']='missing'
        with self.assertRaises(ValueError):build(s,RAW)
        s=copy.deepcopy(SPEC);s['edges'].append(s['edges'][0])
        with self.assertRaises(ValueError):build(s,RAW)
    def test_review_publication_and_stale_source(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);(root/'source.txt').write_bytes(RAW)
            (root/'spec.json').write_text(json.dumps(SPEC),encoding='utf-8')
            plan,preview=review(root,'spec.json','graph.json')
            result=execute(root,plan)
            self.assertEqual(result['edges'],1)
            self.assertEqual(json.loads((root/'graph.json').read_text()),preview)
            plan,_=review(root,'spec.json','later.json')
            (root/'source.txt').write_bytes(RAW+b'Changed.')
            with self.assertRaises(ValueError):execute(root,plan)
            self.assertFalse((root/'later.json').exists())
    def test_independent_structure_handles_cycle_shortest_path_and_missing_path(self):
        from deepthort_local.graph_reasoning import checked_relationships
        nodes=['a','b','c','d']
        edges=[('a','b'),('b','a'),('b','c'),('a','c')]
        found={'status':'path_found','path':['a','c'],'reachable':['b','c'],
               'acyclic':False,'evidence_scope':'supplied_edges_only'}
        self.assertEqual(checked_relationships(nodes,edges,'a','c',found),found)
        with self.assertRaisesRegex(ValueError,'shortest path'):
            checked_relationships(nodes,edges,'a','c',dict(found,path=['a','b','c']))
        missing=dict(found,status='no_path',path=None)
        self.assertEqual(checked_relationships(nodes,edges,'a','d',missing),missing)
        with self.assertRaises(ValueError):
            checked_relationships(nodes,edges,'a','d',dict(missing,reachable=['b']))

    def test_missing_assertions_preserve_empty_premise_receipt(self):
        from unittest.mock import patch
        s=copy.deepcopy(SPEC)
        s['constraint_query']=[{'id':'r1','source':'granite','predicate':'coordinates',
                                'target_kind':None,'min_count':1,'max_count':None}]
        with patch('deepthort_local.intelligence_runtime.invoke',return_value={
            'conforms':False,'violations':[{'rule_id':'r1','constraint':'min_count'}]}):
            receipt=build(s,RAW)['constraint_analysis']['premise_receipts'][0]
            self.assertEqual(receipt['observed_edge_ids'],[])
            self.assertEqual(receipt['observed_target_count'],0)
            self.assertEqual(receipt['violations'],['min_count'])

if __name__=='__main__':unittest.main()
