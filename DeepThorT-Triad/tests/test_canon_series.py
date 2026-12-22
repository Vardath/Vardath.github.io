import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock
from deepthort_local import canon_series_plan as series,canon_chapter as chapter,canon_series_assemble as assembly
from deepthort_local.chat_action_router import resolve,prepare_typed
from ci_canon_series_evidence import fixture,request,PASSAGE
class CanonSeriesTests(unittest.TestCase):
    def test_staged_plan_chapter_and_reopened_assembly(self):
        raw,plan=fixture();pl=json.loads(plan);ledger=series.resolve(pl,raw)
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'chronicle.json').write_bytes(raw);(root/'plan-input.json').write_bytes(plan)
            reviewed,_=series.review(root,'plan-input.json','series-plan.json');series.execute(root,reviewed)
            exact_plan=(root/'series-plan.json').read_bytes()
            for c in pl['chapters']:
                events=ledger[c['id']]
                prose=('I recall my life. I speak. ' if c['id']=='origin-chapter' else '')+' '.join(e['value'] for e in events)+' '+' '.join('quiet memory' for _ in range(34))
                draft=dict(series_plan='series-plan.json',chapter_id=c['id'],paragraphs=[prose],claims=[dict(event=e['id'],quote=e['value'],value=e['value']) for e in events])
                (root/'draft-input.json').write_text(json.dumps(draft))
                reviewed,_=chapter.review(root,'draft-input.json',c['id']+'.json');chapter.execute(root,reviewed)
            a=dict(series_plan='series-plan.json',chapters=['origin-chapter.json','alternate-chapter.json'])
            (root/'assembly.json').write_text(json.dumps(a))
            reviewed,_=assembly.review(root,'assembly.json','volume.txt');proof=assembly.execute(root,reviewed)
            self.assertEqual(len(proof['sections']),2);self.assertEqual((root/'volume.txt').read_text().count(PASSAGE),2)
            self.assertEqual((root/'series-plan.json').read_bytes(),exact_plan);self.assertEqual((root/'chronicle.json').read_bytes(),raw)
            a['chapters'].reverse();(root/'assembly2.json').write_text(json.dumps(a))
            with self.assertRaises(ValueError):assembly.review(root,'assembly2.json','wrong.txt')
    def test_literal_required_and_stale_context(self):
        raw,plan=fixture();p=json.loads(plan);row=p['chapters'][0]
        events=series.resolve(p,raw)[row['id']]
        s=dict(series_plan='series-plan.json',chapter_id=row['id'],paragraphs=['I remember my home. I remember '+ ' '.join(e['value']+' ' for e in events)+' '.join(['memory']*80)],
               claims=[dict(event=e['id'],quote=e['value'],value=e['value']) for e in events])
        proof=chapter.verified(s,plan,raw);self.assertFalse(proof['literary_quality_verified'])
        bad=copy.deepcopy(s);bad['claims'][-1]['quote']='memory'
        with self.assertRaises(ValueError):chapter.verified(bad,plan,raw)
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'chronicle.json').write_bytes(raw);(root/'series-plan.json').write_bytes(plan)
            client=Mock();client.chat_as.side_effect=[json.dumps(dict(opening='I am Mera, a courier. My friend died. I remember my home, and I listen for the river.')),json.dumps(dict(after=[s['paragraphs'][0].replace(PASSAGE,'')]))]
            draft=prepare_typed(client,'chapter',resolve(request(row['id'])),request(row['id']),root,paths=['series-plan.json','chronicle.json'])
            self.assertIn('plan_sha256',draft['spec'])
            self.assertTrue(all(call.args[0]=='implementation' for call in client.chat_as.call_args_list))
            client.chat.assert_not_called()
            with self.assertRaisesRegex(ValueError,'changed after'):chapter.verified(draft['spec'],plan+b' ',raw)
    def test_opening_must_be_actual_named_viewpoint_prose(self):
        raw,plan=fixture();data=json.loads(plan);c=data['chapters'][0]
        context=dict(chapter=c,events=series.resolve(data,raw)[c['id']],plan_sha256='a'*64,ledger_sha256='b'*64)
        good='I am Mera, a courier. My friend died. I carry my grief toward the river, listening for footsteps.'
        self.assertEqual(chapter.checked_opening(dict(opening=good),context),good)
        for wrong in (good.replace('Mera','someone'),good.replace('courier','traveller'),
                      'I remember Mera, the courier who died. I held my book and I cried.',
                      'Mera the courier looked down into the river and listened to the water.'):
            with self.assertRaises(ValueError):chapter.checked_opening(dict(opening=wrong),context)
        continuation=dict(after=['I folded the page and leaned toward the water. '+ ' '.join(['memory']*55)])
        d=chapter.draft_from_answer(continuation,context,'series-plan.json',good)
        self.assertEqual(d['paragraphs'][0],good)
        self.assertEqual(d['paragraphs'][1],PASSAGE)
        provided=dict(after=[PASSAGE+' '+continuation['after'][0]])
        exact=chapter.draft_from_answer(provided,context,'series-plan.json',good)
        self.assertEqual(exact['paragraphs'],[good,provided['after'][0]])
        with self.assertRaisesRegex(ValueError,'instructions'):
            chapter.draft_from_answer(dict(after=['I read the approved text. '+continuation['after'][0]]),context,'series-plan.json',good)
        with self.assertRaisesRegex(ValueError,'invent'):
            chapter.draft_from_answer(dict(after=['I read "made up verse." '+continuation['after'][0]]),context,'series-plan.json',good)
        with self.assertRaises(ValueError):chapter.draft_from_answer(dict(after=[PASSAGE+' '+PASSAGE]),context,'series-plan.json',good)
        continuation['after'].append(good)
        with self.assertRaises(ValueError):chapter.draft_from_answer(continuation,context,'series-plan.json',good)
    def test_model_marker_inserts_existing_passage_only_once(self):
        raw,plan=fixture();data=json.loads(plan);c=data['chapters'][0]
        context=dict(chapter=c,events=series.resolve(data,raw)[c['id']],plan_sha256='a'*64,ledger_sha256='b'*64)
        p='I remember my name Mera. I was a courier. My friend died. [[PASSAGE:text-origin]] '+' '.join(['memory']*65)
        d=chapter.anchored_draft([p],context,'series-plan.json')
        self.assertEqual(d['paragraphs'][0].count(PASSAGE),1)
        self.assertNotIn('[[PASSAGE:',d['paragraphs'][0])
        with self.assertRaises(ValueError):chapter.anchored_draft([p+' [[PASSAGE:text-origin]]'],context,'series-plan.json')
if __name__=='__main__':unittest.main()
