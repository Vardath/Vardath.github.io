import copy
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
                      'Mera the courier looked down into the river and listened to the water.',
                      good.replace('My friend died','My friend’s soul had died'),good.replace('My friend died','My friend had not died')):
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
    def test_native_opening_and_after_require_structured_prose(self):
        from deepthort_local.chat_action_router import typed_generation_schema
        for prefix,key in [('COBBLE_TYPED_CANON_CHAPTER_OPENING','opening'),('COBBLE_TYPED_CANON_CHAPTER_AFTER','after')]:
            schema=json.loads(typed_generation_schema([{'role':'user','content':prefix+'\nWrite this scene'}]))
            self.assertEqual(schema['required'],[key])
            self.assertFalse(schema['additionalProperties'])
            self.assertEqual(schema['properties'][key]['type'],'string' if key=='opening' else 'array')
            self.assertIsNone(typed_generation_schema([{'role':'user','content':'Discuss '+prefix}]))
    def test_near_duplicate_quote_punctuation_does_not_pass_generated_chapter(self):
        raw,plan=fixture();data=json.loads(plan);c=data['chapters'][0]
        context=dict(chapter=c,events=series.resolve(data,raw)[c['id']],plan_sha256='a'*64,ledger_sha256='b'*64)
        opening='I was Mera, a courier. My friend died. I carried the book to the river and opened it.'
        # Exact defect reproduced from an actual native chapter receipt:
        # source ends in a period, continuation repeats it with comma.
        repeated='I looked down. '+PASSAGE.rstrip('.')+', and I paused. '+' '.join(['new action']*30)
        with self.assertRaisesRegex(ValueError,'punctuation-altered'):
            chapter.draft_from_answer(dict(after=[repeated]),context,'series-plan.json',opening)
        good='I traced a forgotten name in the margin and closed the book. '+' '.join(['new action']*30)
        draft=chapter.draft_from_answer(dict(after=[good]),context,'series-plan.json',opening)
        self.assertEqual(draft['paragraphs'].count(PASSAGE),1)
        self.assertIn('forgotten name',draft['paragraphs'][-1])

    def test_continuation_cannot_copy_a_partial_opening_sentence_block(self):
        raw,plan=fixture();data=json.loads(plan);c=data['chapters'][1]
        context=dict(chapter=c,events=series.resolve(data,raw)[c['id']],plan_sha256='a'*64,ledger_sha256='b'*64)
        block='As she opened her worn book, the scent of old paper and ink filled the air, reminding her of the countless hours she had spent learning music.'
        opening='Mera, the musician, lowered her instrument. '+block+' The room was still.'
        after=block+' She turned toward the river, and the sound of the water made her lift the instrument again. '+' '.join(['memory']*45)
        with self.assertRaisesRegex(ValueError,'copy a long sentence block'):
            chapter.draft_from_answer(dict(after=[after]),context,'series-plan.json',opening)
        usable='She moved to the window, played a different melody and listened to the notes fade into the sound of the river. '+' '.join(['memory']*45)
        draft=chapter.draft_from_answer(dict(after=[usable]),context,'series-plan.json',opening)
        self.assertEqual(draft['paragraphs'][0],opening)
        self.assertEqual(draft['paragraphs'][-1],usable)
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'chronicle.json').write_bytes(raw);(root/'series-plan.json').write_bytes(plan)
            client=Mock();client.chat_as.side_effect=[json.dumps(dict(opening=opening)),json.dumps(dict(after=[after])),json.dumps(dict(after=[usable]))]
            req=request(c['id']);result=prepare_typed(client,'repair-copy',resolve(req),req,root,paths=['series-plan.json','chronicle.json'])
            self.assertEqual(result['spec']['paragraphs'][-1],usable)
            repaired=client.chat_as.call_args.args[2]
            self.assertNotIn(opening,repaired)
            self.assertIn('accepted beginning remains unchanged',repaired)
    def test_second_copy_failure_retries_without_replaying_accepted_text(self):
        raw,plan=fixture();data=json.loads(plan);c=data['chapters'][0]
        opening='I was Mera, a courier, and my friend died. I held her body, her soul gone, and closed her eyes. Then, I opened her book, hoping for comfort in her words.'
        repeated=opening+' '+PASSAGE+' I kept reading.'
        altered='I closed my eyes. '+PASSAGE.rstrip('.')+', and I paused. '+' '.join(['new action']*30)
        good='I pressed a finger against the name in the margin and shut the book. The river was cold as I stepped down toward its bank. I knelt, brushed the wet stones with my hands, and left the book where my friend had once waited for me.'
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'chronicle.json').write_bytes(raw);(root/'series-plan.json').write_bytes(plan)
            client=Mock();client.chat_as.side_effect=[json.dumps(dict(opening=opening)),json.dumps(dict(after=[repeated])),json.dumps(dict(after=[altered])),json.dumps(dict(after=[good]))]
            req=request(c['id']);result=prepare_typed(client,'repair-copy',resolve(req),req,root,paths=['series-plan.json','chronicle.json'])
            self.assertEqual(result['spec']['paragraphs'],[opening,PASSAGE,good])
            self.assertEqual(client.chat_as.call_count,4)
            repaired=client.chat_as.call_args.args[2]
            self.assertNotIn(opening,repaired);self.assertNotIn(PASSAGE,repaired)
            self.assertIn('SOURCE IMAGERY',repaired)
            client.chat_as.side_effect=[json.dumps(dict(opening=opening)),json.dumps(dict(after=[repeated])),json.dumps(dict(after=[altered])),json.dumps(dict(after=[altered]))]
            with self.assertRaises(ValueError):
                prepare_typed(client,'reject-copy',resolve(req),req,root,paths=['series-plan.json','chronicle.json'])

    def test_native_quotation_failure_requires_author_revision_not_host_edit(self):
        raw,plan=fixture();data=json.loads(plan);c=data['chapters'][0]
        opening='I was Mera, a courier, and my friend died. I held her body, her soul gone, and closed her eyes. Then, I opened her book, hoping for comfort in her words.'
        repeated=opening+' '+PASSAGE+' I kept reading.'
        altered='I closed my eyes. '+PASSAGE.rstrip('.')+', and I paused. '+' '.join(['new action']*30)
        rejected="I stopped at a local library. Inside, the shelves remembered the names of those who had passed. I opened one. 'In times of great sorrow, seek comfort in the stories of others,' it read."
        revised='I pressed a finger against the name in the margin and shut the book. The river was cold as I stepped down toward its bank. I knelt, brushed the wet stones with my hands, and left the book where my friend had once waited for me.'
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'chronicle.json').write_bytes(raw);(root/'series-plan.json').write_bytes(plan)
            client=Mock()
            answers=[json.dumps(dict(opening=opening)),json.dumps(dict(after=[repeated])),json.dumps(dict(after=[altered])),json.dumps(dict(after=[rejected]))]
            client.chat_as.side_effect=answers+[json.dumps(dict(after=[revised]))]
            req=request(c['id']);result=prepare_typed(client,'repair-quote',resolve(req),req,root,paths=['series-plan.json','chronicle.json'])
            self.assertEqual(client.chat_as.call_count,5)
            self.assertEqual(result['spec']['paragraphs'],[opening,PASSAGE,revised])
            repair=client.chat_as.call_args.args[2]
            self.assertIn('indirect narrative',repair)
            self.assertIn('prior draft was rejected for an invented quotation',repair)
            self.assertNotIn(rejected,repair)
            self.assertNotIn(opening,repair);self.assertNotIn(PASSAGE,repair)
            client.chat_as.side_effect=answers+[json.dumps(dict(after=[rejected]))]
            with self.assertRaisesRegex(ValueError,'invent or quote additional text'):
                prepare_typed(client,'reject-quote',resolve(req),req,root,paths=['series-plan.json','chronicle.json'])

    def test_large_master_canon_retrieves_exact_relevant_branch_date_sources(self):
        raw,plan=fixture();master=json.loads(raw)
        for i in range(220):
            master['events'].append(dict(id='noise-'+str(i),branch='origin',year=100 if i%2 else 650,
                kind='fact',subject='widget-'+str(i),property='size',value='Unrelated industrial equipment dimension '+str(i)))
        raw=json.dumps(master).encode();spec=json.loads(plan);spec['canon']='master.json'
        req='Create canon series plan from master.json, branch origin year 650 and branch divergent year 150, following Mera the courier and musician, friend died, and glass river passage. Save series-plan.json.'
        context=series.planning_context(raw,req)
        self.assertTrue(context['scope']['source_subset_only'])
        self.assertEqual(context['scope']['requested_eras'],[dict(branch='origin',year=650),dict(branch='divergent',year=150)])
        self.assertGreater(context['scope']['master_event_count'],220)
        self.assertLessEqual(len(context['records']),32)
        self.assertFalse(any(r['id'].startswith('noise-') for r in context['records']))
        result=series.validate_planning_view(spec,raw,context)
        self.assertEqual(set(result),{'origin-chapter','alternate-chapter'})
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'master.json').write_bytes(raw)
            compact=dict(title=spec['title'],output='series-plan.json',chapters=[
                dict({k:v for k,v in c.items() if k!='facts'},event_ids=[r['id'] for r in result[c['id']]])
                for c in spec['chapters']])
            client=Mock();client.chat.side_effect=['{"truncated":',json.dumps(compact)]
            prepared=prepare_typed(client,'large-plan',resolve(req),req,root,paths=['master.json'])
            self.assertEqual(client.chat.call_count,2)
            from deepthort_local.chat_action_router import typed_generation_schema
            grammar=json.loads(typed_generation_schema([{'role':'user','content':client.chat.call_args.args[1]}]))
            chapter_grammars=grammar['properties']['chapters']['items']['anyOf']
            self.assertEqual(len(chapter_grammars),2)
            for row,era in zip(chapter_grammars,context['scope']['era_event_ids'],strict=True):
                self.assertEqual(row['properties']['event_ids']['items']['enum'],era['event_ids'])
                self.assertFalse(row['additionalProperties'])
            self.assertEqual(prepared['spec'],spec)
            (root/'series-spec.json').write_text(json.dumps(prepared['spec']))
            reviewed,_=series.review(root,'series-spec.json','series-plan.json');receipt=series.execute(root,reviewed)
            self.assertEqual(receipt['chapters'],2)
            wrong=copy.deepcopy(compact);wrong['chapters'][0]['event_ids']=['noise-0'];wrong['output']='wrong.json'
            client.chat.side_effect=None;client.chat.return_value=json.dumps(wrong)
            with self.assertRaisesRegex(ValueError,'outside the retrieved planning view'):
                prepare_typed(client,'wrong',resolve(req),req,root,paths=['master.json'])
            self.assertFalse((root/'wrong.json').exists())
            missing_passage=copy.deepcopy(spec)
            missing_passage['chapters'][0]['directive']='Mera reads the glass river passage.'
            missing_passage['chapters'][0]['facts']=[f for f in missing_passage['chapters'][0]['facts'] if f['kind']!='artifact']
            with self.assertRaisesRegex(ValueError,'omitted its exact effective event text-origin'):
                series.validate_planning_view(missing_passage,raw,context)
            omitted=copy.deepcopy(spec);omitted['chapters']=omitted['chapters'][:1]
            with self.assertRaisesRegex(ValueError,'omitted an explicitly requested era'):
                series.validate_planning_view(omitted,raw,context)
            scoped_req='Create canon series plan from master.json. First branch origin year 650, Mera courier whose friend died, first person. Second branch divergent year 150, Mera musician, third person. Glass river passage.'
            scoped_context=series.planning_context(raw,scoped_req)
            self.assertEqual([e['requested_viewpoint'] for e in scoped_context['scope']['era_event_ids']],['first person','third person'])
            wrong_view=copy.deepcopy(spec);wrong_view['chapters'][1]['viewpoint']='first person'
            with self.assertRaisesRegex(ValueError,'explicitly requested third person'):
                series.validate_planning_view(wrong_view,raw,scoped_context)
            self.assertEqual((root/'master.json').read_bytes(),raw)
    def test_large_master_native_evidence_rejects_wrong_branch_and_viewpoint(self):
        from ci_canon_series_evidence import large_plan_fixture,verify_large_plan
        raw=large_plan_fixture();_,plan=fixture();spec=json.loads(plan);spec['canon']='master.json'
        resolved=series.resolve(spec,raw)
        candidate=dict(spec=spec,output='series-plan.json')
        native=dict(title=spec['title'],output=candidate['output'],chapters=[
            dict({k:v for k,v in c.items() if k!='facts'},event_ids=[r['id'] for r in resolved[c['id']]]) for c in spec['chapters']])
        for c,n in zip(spec['chapters'],native['chapters'],strict=True):
            c['viewpoint']=n['viewpoint']='first person' if c['branch']=='origin' else 'third person'
        calls=[dict(answer=json.dumps(native),generation={'budget_observed':True})]
        self.assertTrue(verify_large_plan(raw,candidate,calls)['exact_passages'])
        native['chapters'][1]['event_ids'][2]='text-origin';calls[0]['answer']=json.dumps(native)
        with self.assertRaisesRegex(ValueError,'Model-selected passage'):
            verify_large_plan(raw,candidate,calls)
        native['chapters'][1]['event_ids'][2]='text-alt'
        candidate['spec']['chapters'][1]['viewpoint']='first person'
        with self.assertRaisesRegex(ValueError,'perspective not preserved'):
            verify_large_plan(raw,candidate,calls)
    def test_model_marker_inserts_existing_passage_only_once(self):
        raw,plan=fixture();data=json.loads(plan);c=data['chapters'][0]
        context=dict(chapter=c,events=series.resolve(data,raw)[c['id']],plan_sha256='a'*64,ledger_sha256='b'*64)
        p='I remember my name Mera. I was a courier. My friend died. [[PASSAGE:text-origin]] '+' '.join(['memory']*65)
        d=chapter.anchored_draft([p],context,'series-plan.json')
        self.assertEqual(d['paragraphs'][0].count(PASSAGE),1)
        self.assertNotIn('[[PASSAGE:',d['paragraphs'][0])
        with self.assertRaises(ValueError):chapter.anchored_draft([p+' [[PASSAGE:text-origin]]'],context,'series-plan.json')
if __name__=='__main__':unittest.main()
