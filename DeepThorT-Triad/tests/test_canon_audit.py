import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from deepthort_local import canon_audit as m
from deepthort_local.chat_action_router import resolve,prepare_typed

PASSAGE='The harbour bell rang under water.'
def ev(id,branch,y,kind,subject,prop,value):
    return dict(id=id,branch=branch,year=y,kind=kind,subject=subject,property=prop,value=value)
LEDGER={'schema':m.LEDGER,'branches':[{'id':'A','parent':None,'fork_year':None},
    {'id':'B','parent':'A','fork_year':500}],
    'events':[ev('A1','A',100,'fact','stone','installed','yes'),
    ev('A2','A',600,'fact','ledger','printed','yes'),
    ev('A3','A',600,'artifact','copy','passage',PASSAGE),
    ev('A4','A',601,'artifact','copy','origin','A'),
    ev('B1','B',600,'fact','ledger','printed','no'),
    ev('B2','B',700,'artifact','copy','passage',PASSAGE),
    ev('B3','B',700,'artifact','copy','origin','A'),
    ev('B4','B',701,'belief','curator','printed','yes'),
    ev('A5','A',400,'fact','first-body','soul','soul-tide'),
    ev('B5','B',701,'fact','later-body','soul','soul-tide')]}
DRAFTS={'novel.txt':'The ledger was never printed here. The stone endures. The later body carries soul-tide.',
        'quest.txt':'The curator believes it was printed. This copy came from A. '+PASSAGE}
def claim(src,quote,kind,subject,prop,value,branch='B',y=701):
    return dict(source=src,quote=quote,branch=branch,year=y,kind=kind,subject=subject,property=prop,value=value)
SPEC={'canon':'canon.json','drafts':list(DRAFTS),'claims':[
    claim('novel.txt','The ledger was never printed here.','fact','ledger','printed','no'),
    claim('novel.txt','The stone endures.','fact','stone','installed','yes'),
    claim('quest.txt','The curator believes it was printed.','belief','curator','printed','yes'),
    claim('quest.txt','This copy came from A.','artifact','copy','origin','A'),
    claim('quest.txt',PASSAGE,'artifact','copy','passage',PASSAGE),
    claim('novel.txt','The later body carries soul-tide.','fact','later-body','soul','soul-tide')]}
RAW=json.dumps(LEDGER).encode()
class CanonAuditTests(unittest.TestCase):
    def test_same_soul_artifact_belief_fact_distinction_and_ancestral_state(self):
        r=m.audit(SPEC,RAW,DRAFTS)
        self.assertEqual(r['consistent_count'],6);self.assertEqual(r['issues'],0)
        self.assertEqual(r['results'][1]['event'],'A1')
        self.assertFalse(r['unreported_claims_verified'])
    def test_wrong_era_and_inherited_future(self):
        s=copy.deepcopy(SPEC);s['claims'][0]['value']='yes'
        self.assertEqual(m.audit(s,RAW,DRAFTS)['results'][0]['status'],'contradiction')
        s['claims'][0]['year']=550
        self.assertEqual(m.audit(s,RAW,DRAFTS)['results'][0]['status'],'unknown')
        s['claims'][0]['year']=499
        with self.assertRaises(ValueError):m.audit(s,RAW,DRAFTS)
    def test_wrong_source_or_paraphrased_passage(self):
        s=copy.deepcopy(SPEC);s['claims'][4]['quote']='The curator believes it was printed.'
        self.assertEqual(m.audit(s,RAW,DRAFTS)['results'][4]['status'],'not_verbatim')
        s['claims'][4]['quote']='not present'
        self.assertEqual(m.audit(s,RAW,DRAFTS)['results'][4]['status'],'uncited')
    def test_invalid_branch_and_duplicate_state(self):
        a=copy.deepcopy(LEDGER);a['branches'][1]['parent']='B'
        with self.assertRaises(ValueError):m.ledger(json.dumps(a).encode())
        a=copy.deepcopy(LEDGER);a['events'].append(dict(a['events'][0],id='A6',value='no'))
        with self.assertRaises(ValueError):m.ledger(json.dumps(a).encode())
    def test_exact_source_hashes_and_reviewed_output(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve()
            (root/'canon.json').write_bytes(RAW);(root/'spec.json').write_text(json.dumps(SPEC))
            for n,t in DRAFTS.items():(root/n).write_text(t)
            plan,_=m.review(str(root),'spec.json','out.json')
            self.assertEqual(len(plan['guards']),4)
            self.assertEqual(m.execute(root,plan)['issues'],0)
            self.assertEqual((root/'canon.json').read_bytes(),RAW)
            (root/'out.json').unlink()
            (root/'quest.txt').write_text('changed after review')
            with self.assertRaises(ValueError):m.execute(root,plan)
    def test_model_receives_source_text_and_cannot_switch_files(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve();(root/'canon.json').write_bytes(RAW)
            for n,t in DRAFTS.items():(root/n).write_text(t)
            row=resolve('audit story canon');client=Mock();client.chat.return_value=json.dumps({'spec':SPEC,'output':'audit.json'})
            got=prepare_typed(client,'session',row,'audit story canon using canon.json novel.txt quest.txt',root,['canon.json',*DRAFTS])
            self.assertEqual(got['spec'],SPEC)
            self.assertIn(PASSAGE,client.chat.call_args.args[1])
            s=copy.deepcopy(SPEC);s['drafts']=['novel.txt'];s['claims']=s['claims'][:1]
            client.chat.return_value=json.dumps({'spec':s,'output':'audit.json'})
            with self.assertRaises(ValueError):prepare_typed(client,'session',row,'audit story canon using canon.json novel.txt quest.txt',root,['canon.json',*DRAFTS])

    def test_carried_copy_cannot_rewrite_original_text_or_origin(self):
        a=copy.deepcopy(LEDGER)
        next(e for e in a['events'] if e['id']=='B2')['value']='A new passage.'
        with self.assertRaisesRegex(ValueError,'unambiguous'):m.ledger(json.dumps(a).encode())
        a=copy.deepcopy(LEDGER)
        next(e for e in a['events'] if e['id']=='B3')['value']='B'
        with self.assertRaisesRegex(ValueError,'unambiguous'):m.ledger(json.dumps(a).encode())
        a=copy.deepcopy(LEDGER)
        a['events']=[e for e in a['events'] if e['id'] not in ('A3','A4')]
        with self.assertRaisesRegex(ValueError,'original branch'):m.ledger(json.dumps(a).encode())

    def test_actual_scene_artifact_is_audited_without_manual_export_or_claim_metadata(self):
        from deepthort_local import scene_options
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve()
            (root/'canon.json').write_bytes(RAW)
            (root/'scene-context.json').write_text(json.dumps({'facts':{'printed':'no'}}))
            options=[
                dict(angle='Return',voice='Plain',viewpoint='Keeper',prose='The ledger was never printed here.',facts={'printed':'no'}),
                dict(angle='Leave',voice='Dreamlike',viewpoint='Keeper',prose='The ledger was printed here.',facts={'printed':'no'})]
            (root/'proposal.json').write_text(json.dumps({'canon':'scene-context.json','options':options}))
            scene_plan,_=scene_options.review(root,'proposal.json','scene.json')
            scene_options.execute(root,scene_plan)
            source=(root/'scene.json').read_bytes()
            spec={'canon':'canon.json','drafts':['scene.json'],'claims':[
                claim('scene.json::option-1',options[0]['prose'],'fact','ledger','printed','no'),
                claim('scene.json::option-2',options[1]['prose'],'fact','ledger','printed','yes')]}
            row=resolve('audit story canon');client=Mock()
            client.chat.return_value=json.dumps({'spec':spec,'output':'audit.json'})
            result=prepare_typed(client,'session',row,'audit story canon using canon.json scene.json',root,['canon.json','scene.json'])
            self.assertEqual(result['spec'],spec)
            prompt=client.chat.call_args.args[1]
            self.assertIn('scene.json::option-1',prompt)
            self.assertIn(options[1]['prose'],prompt)
            self.assertNotIn('Dreamlike',prompt)
            (root/'audit-spec.json').write_text(json.dumps(spec))
            plan,preview=m.review(root,'audit-spec.json','audit.json')
            self.assertEqual([r['status'] for r in preview['reviewed_report']['results']],['consistent','contradiction'])
            self.assertEqual(m.execute(root,plan)['issues'],1)
            report=json.loads((root/'audit.json').read_text())
            self.assertEqual(report['draft_sha256']['scene.json'],__import__('hashlib').sha256(source).hexdigest())
            self.assertEqual((root/'scene.json').read_bytes(),source)
            self.assertEqual((root/'canon.json').read_bytes(),RAW)
            (root/'audit.json').unlink()
            (root/'scene.json').write_bytes(source+b' ')
            with self.assertRaises(ValueError):m.execute(root,plan)
