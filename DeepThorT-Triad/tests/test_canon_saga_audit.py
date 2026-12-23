import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock
from deepthort_local import canon_saga_audit as saga,canon_series_plan as series,canon_chapter as chapter
from deepthort_local import canon_series_assemble as assembly,canon_ledger as ledger_edit
from deepthort_local import approved_canon_plan as approved
from deepthort_local.action_guards import verify_guards
from deepthort_local.janus_engine import JanusStore
from deepthort_local.chat_action_router import resolve,prepare_typed,typed_generation_schema
from ci_canon_series_evidence import fixture

class SagaAuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve();self.project=self.root/'project';self.project.mkdir()
        self.raw,self.plan=fixture();self.write('chronicle.json',self.raw)
        self.p=json.loads(self.plan)
    def write(self,name,raw):
        if not isinstance(raw,bytes):raw=json.dumps(raw).encode('utf8')
        (self.project/name).write_bytes(raw)
        return raw
    def volume(self,number,which,*,draft=False):
        spec=copy.deepcopy(self.p);spec['title']=f'Fictional volume {number}'
        row=copy.deepcopy(spec['chapters'][which]);row['id']=f'ch-{number}'
        spec['chapters']=[row]
        plan=f'v{number}-plan.json';plan_raw=self.write(plan,spec)
        volume={'id':f'v{number}','plan':plan,'drafts':[],'manuscript':None}
        if draft:
            events=series.resolve(spec,self.raw)[row['id']]
            prose=('I remember my life. I speak. ' if which==0 else 'Mera remembered the river. ')+' '.join(e['value'] for e in events)+' '+' '.join('quiet memory' for _ in range(65))
            inp={'series_plan':plan,'chapter_id':row['id'],'paragraphs':[prose],
                 'claims':[dict(event=e['id'],quote=e['value'],value=e['value']) for e in events]}
            self.write(f'ch-{number}-input.json',inp)
            reviewed,_=chapter.review(self.project,f'ch-{number}-input.json',f'ch-{number}.json')
            chapter.execute(self.project,reviewed)
            volume['drafts']=[f'ch-{number}.json']
            self.write(f'assemble-{number}.json',{'series_plan':plan,'chapters':volume['drafts']})
            reviewed,_=assembly.review(self.project,f'assemble-{number}.json',f'v{number}.txt')
            assembly.execute(self.project,reviewed)
            volume['manuscript']=f'v{number}.txt'
        return volume
    def spec(self,volumes,*,master='chronicle.json',links=(),complete=False):
        return {'canon':master,'title':'Synthetic series of lives','volumes':volumes,'links':list(links),'require_complete':complete}
    def execute(self,s,name='audit.json'):
        self.write('audit-input.json',s)
        reviewed,_=saga.review(self.project,'audit-input.json',name)
        receipt=saga.execute(self.project,reviewed)
        return receipt,json.loads((self.project/name).read_text('utf8'))
    def test_twenty_two_volume_plan_not_misreported_as_completed_books(self):
        volumes=[self.volume(i,i%2) for i in range(1,23)]
        r,p=self.execute(self.spec(volumes,complete=True))
        self.assertEqual((r['planned_volumes'],r['planned_units'],r['drafted_units']),(22,22,0))
        self.assertFalse(r['completion_requirement_met']);self.assertFalse(r['source_bound_complete'])
        self.assertTrue(all(v['status']=='planned' for v in p['volumes']))
        self.assertFalse(p['published']);self.assertFalse(p['literary_quality_verified'])
    def test_cross_volume_canon_extension_then_retrospective_conflict(self):
        a=self.volume(1,0,draft=True);b=self.volume(2,1,draft=True)
        link=dict(id='book-echo',kind='shared-artifact',**{'from':dict(volume='v1',chapter='ch-1',event='text-origin'),
            'to':dict(volume='v2',chapter='ch-2',event='text-alt')},note='Carried immutable passage in a different era.')
        foreshadow=dict(id='reveal',kind='foreshadow',**{'from':dict(volume='v1',chapter='ch-1',event='soul-origin'),
            'to':dict(volume='v2',chapter='ch-2',event='soul-origin')},note='Reader meets identity again in a different world chronology.')
        originals={p.name:p.read_bytes() for p in self.project.iterdir() if p.is_file()}
        future=dict(id='future-body',branch='origin',year=800,kind='fact',subject='traveller',property='body',value='medic')
        master,_=ledger_edit.merge(dict(base='chronicle.json',add_branches=[],add_events=[future],retrospective=False),self.raw)
        self.write('master.json',master)
        r,p=self.execute(self.spec([a,b],master='master.json',links=[link,foreshadow],complete=True),'audit-future.json')
        self.assertTrue(r['source_bound_complete']);self.assertEqual(r['assembled_compatible_volumes'],2)
        self.assertTrue(all(row['current_compatible'] for row in p['links']))
        self.assertEqual([v['chapters'][0]['year'] for v in p['volumes']],[650,150])
        self.assertTrue(all((self.project/n).read_bytes()==raw for n,raw in originals.items()))
        change=dict(id='soul-change',branch='origin',year=500,kind='fact',subject='traveller',property='soul',value='Nera')
        changed,_=ledger_edit.merge(dict(base='master.json',add_branches=[],add_events=[change],retrospective=True),master)
        self.write('master2.json',changed)
        r,p=self.execute(self.spec([a,b],master='master2.json',links=[link,foreshadow],complete=True),'audit-changed.json')
        self.assertFalse(r['source_bound_complete']);self.assertEqual(r['assembled_compatible_volumes'],1)
        self.assertEqual([v['status'] for v in p['volumes']],['stale','assembled'])
        self.assertFalse(p['links'][1]['current_compatible'])
        self.assertTrue(all((self.project/n).read_bytes()==raw for n,raw in originals.items()))
    def test_changed_manuscript_or_link_does_not_establish_false_compatibility(self):
        a=self.volume(1,0,draft=True);b=self.volume(2,1,draft=True)
        (self.project/a['manuscript']).write_text('Not the approved manuscript')
        with self.assertRaisesRegex(ValueError,'does not reopen'):
            self.execute(self.spec([a,b],complete=True))
        self.assertFalse((self.project/'audit.json').exists())
        a['manuscript']=None
        link=dict(id='wrong',kind='shared-artifact',**{'from':dict(volume='v1',chapter='ch-1',event='body-origin'),
            'to':dict(volume='v2',chapter='ch-2',event='body-alt')},note='Attempted false shared artifact.')
        with self.assertRaisesRegex(ValueError,'Shared artifact'):
            self.execute(self.spec([a,b],links=[link]))
    def test_reviewed_large_plan_queues_with_bounded_argv_and_guards(self):
        volumes=[self.volume(i,i%2) for i in range(1,23)]
        self.write('audit-input.json',self.spec(volumes))
        plan,_=saga.review(self.project,'audit-input.json','audit.json')
        self.assertGreater(len(plan['guards']),10)
        app=self.root/'app';state=app/'state';state.mkdir(parents=True);(app/'deepthort_local').mkdir()
        for f in ('approved_canon_plan.py','canon_saga_audit.py'):(app/'deepthort_local'/f).write_text('# owned fixture')
        argv,guards,file=approved.seal_action(app,state,self.project,'canon_saga_audit',plan,state/'exclusions.json')
        self.assertLessEqual(len(guards),10);self.assertTrue(all(len(x)<4096 for x in argv))
        store=JanusStore(state/'janus.sqlite3')
        ident=store.add_approved_action(argv=argv,cwd=self.project,label='Owned saga audit',kind='tool',user_approved=True,input_guards=guards)
        self.assertGreater(ident,0);verify_guards(guards)
        before=(self.project/'v12-plan.json').read_bytes()
        (self.project/'v12-plan.json').write_bytes(before+b' ')
        with self.assertRaises(ValueError):approved.dispatch(self.project,file,guards[2]['expected'],app_root=app)
        self.assertFalse((self.project/'audit.json').exists())
        (self.project/'v12-plan.json').write_bytes(before)
        result=approved.dispatch(self.project,file,guards[2]['expected'],app_root=app)
        self.assertEqual(result['planned_volumes'],22)
        file.write_bytes(file.read_bytes()+b' ')
        with self.assertRaises(ValueError):verify_guards(guards)
        with self.assertRaises(ValueError):approved.dispatch(self.project,file,guards[2]['expected'],app_root=app)
    def test_carry_forward_original_prose_only_if_effective_scene_is_unchanged(self):
        from deepthort_local import canon_chapter_rebase as rebase
        v=self.volume(1,0,draft=True)
        original=(self.project/'ch-1.json').read_bytes()
        future=dict(id='future-body',branch='origin',year=800,kind='fact',subject='traveller',property='body',value='medic')
        master,_=ledger_edit.merge(dict(base='chronicle.json',add_branches=[],add_events=[future],retrospective=False),self.raw)
        self.write('master.json',master)
        new=json.loads((self.project/v['plan']).read_bytes());new['canon']='master.json'
        self.write('new-plan.json',new)
        spec={'old_plan':v['plan'],'old_draft':'ch-1.json','new_plan':'new-plan.json','chapter_id':'ch-1'}
        self.write('rebase-input.json',spec);plan,_=rebase.review(self.project,'rebase-input.json','ch-1-rebased.json')
        receipt=rebase.execute(self.project,plan)
        self.assertTrue(receipt['prose_unchanged'])
        a=json.loads(original);b=json.loads((self.project/'ch-1-rebased.json').read_bytes())
        self.assertEqual(a['paragraphs'],b['paragraphs']);self.assertEqual(a['claims'],b['claims'])
        self.assertNotEqual(a['ledger_sha256'],b['ledger_sha256'])
        self.assertEqual((self.project/'ch-1.json').read_bytes(),original)
        self.write('new-assembly.json',{'series_plan':'new-plan.json','chapters':['ch-1-rebased.json']})
        revised,_=assembly.review(self.project,'new-assembly.json','new-volume.txt');assembly.execute(self.project,revised)
        self.assertEqual((self.project/'new-volume.txt').read_bytes(),(self.project/v['manuscript']).read_bytes())
        new['chapters'][0]['voice']='different voice';self.write('new-plan.json',new)
        with self.assertRaisesRegex(ValueError,'Chapter contract changed'):
            rebase.review(self.project,'rebase-input.json','wrong.json')
        new['chapters'][0]['voice']=a['chapter']['voice']
        changed,_=ledger_edit.merge(dict(base='master.json',add_branches=[],add_events=[dict(
            id='late-soul',branch='origin',year=500,kind='fact',subject='traveller',property='soul',value='Nera')],retrospective=True),master)
        self.write('changed-master.json',changed);new['canon']='changed-master.json';self.write('new-plan.json',new)
        with self.assertRaisesRegex(ValueError,'Effective chapter canon changed'):
            rebase.review(self.project,'rebase-input.json','wrong.json')
        self.assertEqual((self.project/'ch-1.json').read_bytes(),original)
    def test_existing_large_volume_assembly_uses_approved_file_envelope(self):
        pl=copy.deepcopy(self.p);pl['chapters']=[]
        for i in range(12):
            c=copy.deepcopy(self.p['chapters'][i%2]);c['id']=f'unit-{i}';pl['chapters'].append(c)
        raw=self.write('large-plan.json',pl)
        paths=[]
        for c in pl['chapters']:
            events=series.resolve(pl,self.raw)[c['id']]
            prose=('I recall my life. I speak. ' if c['viewpoint'].startswith('first') else 'Mera looked toward the river. ')+' '.join(e['value'] for e in events)+' '+' '.join('quiet memory' for _ in range(65))
            spec={'series_plan':'large-plan.json','chapter_id':c['id'],'paragraphs':[prose],
                  'claims':[dict(event=e['id'],quote=e['value'],value=e['value']) for e in events]}
            path=c['id']+'.json';self.write(path,chapter.verified(spec,raw,self.raw));paths.append(path)
        self.write('large-assembly.json',{'series_plan':'large-plan.json','chapters':paths})
        plan,_=assembly.review(self.project,'large-assembly.json','large-volume.txt')
        self.assertGreater(len(plan['guards']),10)
        app=self.root/'app';state=app/'state';state.mkdir(parents=True);(app/'deepthort_local').mkdir()
        for f in ('approved_canon_plan.py','canon_series_assemble.py'):(app/'deepthort_local'/f).write_text('# owned fixture')
        argv,guards,file=approved.seal_action(app,state,self.project,'canon_series_assemble',plan,state/'exclusions.json')
        self.assertTrue(all(len(x)<4096 for x in argv))
        store=JanusStore(state/'janus.sqlite3')
        with self.assertRaises(ValueError):
            store.add_approved_action(argv=['python','old'],cwd=self.project,label='Too many raw guards',kind='tool',user_approved=True,input_guards=plan['guards'])
        self.assertGreater(store.add_approved_action(argv=argv,cwd=self.project,label='Exact large assembly',kind='tool',user_approved=True,input_guards=guards),0)
        verify_guards(guards)
        result=approved.dispatch(self.project,file,guards[2]['expected'],app_root=app)
        self.assertEqual(len(result['sections']),12)
        self.assertTrue(result['declared_claims_verified'])
    def test_model_operated_saga_action_binds_exact_reader_order(self):
        a=self.volume(1,0);b=self.volume(2,1)
        request='Audit canon saga using chronicle.json, v1-plan.json and v2-plan.json. Save saga.json.'
        row=resolve(request);self.assertEqual(row['id'],'tool.canon_saga_audit')
        client=Mock();client.chat_as.return_value=json.dumps({'spec':self.spec([a,b]),'output':'saga.json'})
        paths=['v2-plan.json','chronicle.json','v1-plan.json']
        result=prepare_typed(client,'saga',row,request,self.project,paths=paths)
        self.assertEqual(result['spec']['volumes'],[a,b])
        call=client.chat_as.call_args
        self.assertEqual(call.args[0],'implementation')
        self.assertIsNotNone(typed_generation_schema([{'role':'user','content':call.args[2]}]))
        client.chat_as.return_value=json.dumps({'spec':self.spec([b,a]),'output':'saga.json'})
        with self.assertRaisesRegex(ValueError,'changed explicitly named saga inputs'):
            prepare_typed(client,'saga2',row,request,self.project,paths=paths)
        client.chat_as.side_effect=[
            json.dumps({'spec':self.spec([a]),'output':'saga.json'}),
            json.dumps({'spec':self.spec([a,b]),'output':'saga.json'})]
        result=prepare_typed(client,'missing-planned-volume',row,request,self.project,paths=paths)
        self.assertEqual(result['spec']['volumes'],[a,b])
        self.assertIn('Include a row for every planned but unwritten volume',client.chat_as.call_args.args[2])
    def test_model_carry_forward_cannot_change_the_selected_proof(self):
        v=self.volume(1,0,draft=True)
        future=dict(id='future-body',branch='origin',year=800,kind='fact',subject='traveller',property='body',value='medic')
        master,_=ledger_edit.merge(dict(base='chronicle.json',add_branches=[],add_events=[future],retrospective=False),self.raw)
        self.write('master.json',master)
        new=json.loads((self.project/v['plan']).read_bytes());new['canon']='master.json'
        self.write('new-plan.json',new)
        request='Carry forward canon chapter ch-1 from v1-plan.json and ch-1.json to new-plan.json. Save rebased.json.'
        row=resolve(request);self.assertEqual(row['id'],'tool.canon_chapter_rebase')
        spec=dict(old_plan='v1-plan.json',old_draft='ch-1.json',new_plan='new-plan.json',chapter_id='ch-1')
        client=Mock();client.chat_as.return_value=json.dumps(dict(spec=spec,output='rebased.json'))
        paths=['new-plan.json','v1-plan.json','ch-1.json','master.json']
        self.assertEqual(prepare_typed(client,'carry',row,request,self.project,paths=paths)['spec'],spec)
        client.chat_as.return_value=json.dumps(dict(spec=dict(spec,chapter_id='other'),output='rebased.json'))
        with self.assertRaisesRegex(ValueError,'changed explicitly named chapter'):
            prepare_typed(client,'carry2',row,request,self.project,paths=paths)
    def test_installed_saga_extension_host_reopens_real_draft_files(self):
        from ci_native_canon_series import native_saga_extension
        from ci_canon_quest_evidence import PASSAGE
        self.write('series-plan.json',self.plan)
        plan=self.p;events=series.resolve(plan,self.raw)
        for row in plan['chapters']:
            chapter_id=row['id'];facts=events[chapter_id]
            prose=('I recall my life. I speak. ' if chapter_id=='origin-chapter' else 'Mera remembered a note by the river. ')+' '.join(e['value'] for e in facts)+' '+' '.join('quiet memory' for _ in range(65))
            spec=dict(series_plan='series-plan.json',chapter_id=chapter_id,paragraphs=[prose],claims=[dict(event=e['id'],quote=e['value'],value=e['value']) for e in facts])
            self.write(chapter_id+'-spec.json',spec)
            reviewed,_=chapter.review(self.project,chapter_id+'-spec.json',chapter_id+'.json')
            chapter.execute(self.project,reviewed)
        self.write('assemble-spec.json',dict(series_plan='series-plan.json',chapters=['origin-chapter.json','alternate-chapter.json']))
        reviewed,_=assembly.review(self.project,'assemble-spec.json','volume.txt');assembly.execute(self.project,reviewed)
        before=(self.project/'volume.txt').read_bytes();self.assertEqual(before.decode().count(PASSAGE),2)
        client=Mock();client.chat_as.side_effect=[
            json.dumps(dict(spec=dict(canon='chronicle.json',title='Fixture saga',volumes=[
                dict(id='first',plan='series-plan.json',drafts=['origin-chapter.json','alternate-chapter.json'],manuscript='volume.txt'),
                dict(id='second',plan='second-plan.json',drafts=[],manuscript=None)],links=[],require_complete=False),output='saga.json')),
            json.dumps(dict(spec=dict(old_plan='series-plan.json',old_draft='origin-chapter.json',new_plan='revised-plan.json',chapter_id='origin-chapter'),output='carried.json')),
            json.dumps(dict(spec=dict(series_plan='series-plan.json',selection='all_verified_in_plan_order',chapter_count=2),output='verified-manifest.txt'))]
        proof=native_saga_extension(self.project,client,Mock(),[],self.raw,self.plan)
        self.assertEqual(proof['audit']['assembled_compatible_volumes'],1)
        self.assertEqual(proof['audit']['drafted_units'],2)
        self.assertFalse(proof['audit']['source_bound_complete'])
        self.assertTrue(proof['carry']['prose_unchanged'])
        self.assertEqual((self.project/'volume.txt').read_bytes(),before)
        # Synthetic model response only. The actual native receipt is a
        # separate installed gate and is intentionally not asserted here.
        self.assertEqual(proof['audit_calls'],[])
        self.assertEqual(proof['carry_calls'],[])
        self.assertEqual((self.project/'verified-manifest.txt').read_bytes(),before)
        self.assertEqual(proof['compact_calls'],[])
    def test_ordinary_chat_discovers_complete_verified_large_volume_without_hand_listing(self):
        pl=copy.deepcopy(self.p);pl['chapters']=[]
        for i in range(32):
            c=copy.deepcopy(self.p['chapters'][i%2]);c['id']=f'unit-{i:03}';pl['chapters'].append(c)
        raw=self.write('full-plan.json',pl);paths=[]
        for c in pl['chapters']:
            events=series.resolve(pl,self.raw)[c['id']]
            prose=('I recall my life. I speak. ' if c['viewpoint'].startswith('first') else 'Mera looked toward the river. ')+' '.join(e['value'] for e in events)+' '+' '.join('quiet memory' for _ in range(65))
            spec=dict(series_plan='full-plan.json',chapter_id=c['id'],paragraphs=[prose],claims=[dict(event=e['id'],quote=e['value'],value=e['value']) for e in events])
            name='verified-chapter-manuscript-'+c['id']+'.json'
            self.write(name,chapter.verified(spec,raw,self.raw));paths.append(name)
        client=Mock();model_spec=dict(series_plan='full-plan.json',selection='all_verified_in_plan_order',chapter_count=32)
        client.chat_as.return_value=json.dumps(dict(spec=model_spec,output='full-book.txt'))
        request='Assemble canon manuscript from full-plan.json using all verified chapter drafts. Save full-book.txt.'
        ordered=list(reversed(paths))+['full-plan.json','chronicle.json']
        # Nonselected names exceed the generic 700-character file list.
        self.assertGreater(sum(map(len,ordered)),700)
        value=prepare_typed(client,'assemble-all',resolve(request),request,self.project,paths=ordered)
        self.assertEqual(value['spec'],dict(series_plan='full-plan.json',chapters=paths))
        self.assertNotIn(paths[0],client.chat_as.call_args.args[2])
        self.assertIsNotNone(typed_generation_schema([dict(role='user',content=client.chat_as.call_args.args[2])]))
        self.write('assemble-all-spec.json',value['spec'])
        reviewed,_=assembly.review(self.project,'assemble-all-spec.json','full-book.txt')
        receipt=assembly.execute(self.project,reviewed);self.assertEqual(len(receipt['sections']),32)
        self.write('duplicate.json',(self.project/paths[0]).read_bytes())
        with self.assertRaisesRegex(ValueError,'every exact chapter draft once'):
            prepare_typed(client,'ambiguous',resolve(request),request,self.project,paths=ordered+['duplicate.json'])
        client.chat_as.return_value=json.dumps(dict(spec=dict(model_spec,chapter_count=31),output='wrong.txt'))
        with self.assertRaisesRegex(ValueError,'complete exact verified'):
            prepare_typed(client,'wrong-count',resolve(request),request,self.project,paths=ordered)
        self.assertFalse((self.project/'wrong.txt').exists())
        original=(self.project/paths[0]).read_bytes()
        stale=json.loads(original);stale['paragraphs']=['Replaced with unrelated text.'];self.write(paths[0],stale)
        with self.assertRaises(ValueError):
            prepare_typed(client,'tampered',resolve(request),request,self.project,paths=ordered)
        self.write(paths[0],original)
        with self.assertRaisesRegex(ValueError,'every exact chapter draft once'):
            prepare_typed(client,'excluded',resolve(request),request,self.project,paths=ordered,exclude=[paths[0]])
    def test_full_novel_length_volume_and_generic_budget_remain_distinct(self):
        from deepthort_local import long_form_writing
        pl=copy.deepcopy(self.p);pl['chapters']=[]
        for i in range(64):
            c=copy.deepcopy(self.p['chapters'][i%2]);c['id']=f'unit-{i:03}';pl['chapters'].append(c)
        raw=self.write('novel-plan.json',pl);paths=[];proofs={}
        for c in pl['chapters']:
            events=series.resolve(pl,self.raw)[c['id']]
            first=('I recall my life. I speak. ' if c['viewpoint'].startswith('first') else 'Mera remembered a note by the river. ')+' '.join(e['value'] for e in events)
            # Synthetic bulk words test scale, not creative writing quality.
            prose=[first]+[' '.join(['quiet memory']*153) for _ in range(5)]
            spec=dict(series_plan='novel-plan.json',chapter_id=c['id'],paragraphs=prose,claims=[dict(event=e['id'],quote=e['value'],value=e['value']) for e in events])
            name=c['id']+'.json';proof=chapter.verified(spec,raw,self.raw);self.write(name,proof);paths.append(name);proofs[c['id']]=proof['paragraphs']
        generic=dict(title=pl['title'],outline=[dict(id=c['id'],heading=c['heading'],level=1,min_words=c['min_words']) for c in pl['chapters']],drafts=proofs)
        with self.assertRaisesRegex(ValueError,'exceeds text budget'):long_form_writing.checked(generic)
        self.write('novel-assembly.json',dict(series_plan='novel-plan.json',chapters=paths))
        reviewed,_=assembly.review(self.project,'novel-assembly.json','novel.txt')
        receipt=assembly.execute(self.project,reviewed)
        self.assertEqual(len(receipt['sections']),64)
        self.assertGreater(receipt['words'],95000)
        self.assertGreater((self.project/'novel.txt').stat().st_size,600000)
        self.assertTrue(receipt['declared_claims_verified'])
        self.assertFalse(receipt['literary_quality_verified'])
        from deepthort_local import canon_epub_export,canon_docx_export
        self.write('novel-edition.json',dict(series_plan='novel-plan.json',manuscript='novel.txt',author='Fixture Author',language='en-AU',page_size='A4'))
        for tool,ext in ((canon_epub_export,'epub'),(canon_docx_export,'docx')):
            prepared,_=tool.review(self.project,'novel-edition.json','novel.'+ext)
            result=tool.execute(self.project,prepared)
            self.assertEqual(result['chapters'],64)
            self.assertEqual(result['words'],receipt['words'])
            self.assertTrue(result['source_text_verified'])
            self.assertFalse(result['published'])
if __name__=='__main__':unittest.main()
