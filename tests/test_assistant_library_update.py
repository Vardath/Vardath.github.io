import json
import sqlite3
from contextlib import closing
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from PIL import Image
from deepthort_local import assistant_library_update as m, assistant_library_build as build
from deepthort_local.assistant_library import AssistantLibrary
from deepthort_local.chat_action_router import actions, prepare_typed, resolve, typed_generation_schema

class AssistantLibraryUpdateTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.root=Path(temp.name).resolve()
        (self.root/'notes.md').write_text('original',encoding='utf8')
        a=Image.new('RGB',(8,8),'red');b=Image.new('RGB',(8,8),'blue')
        a.save(self.root/'avatar.gif',save_all=True,append_images=[b],duration=80,loop=0)
        a.close();b.close()
        spec={'assets':[{'name':'notes','path':'notes.md','category':'document','origin':'owner_import'},
                       {'name':'avatar','path':'avatar.gif','category':'avatar','origin':'local_artifact'}]}
        (self.root/'manifest.json').write_text(json.dumps(spec))
        plan,_=build.review(self.root,'manifest.json','catalog.db')
        result=build.execute(self.root,plan)
        self.first,self.avatar=result['assets']
        self.original=(self.root/'catalog.db').read_bytes()
        (self.root/'notes.md').write_text('revised',encoding='utf8')
        self.spec={'catalog':'catalog.db','assets':[dict(spec['assets'][0],previous={'id':self.first['id'],'version':1})],
                   'select':{'id':self.avatar['id'],'version':1}}
        self.save()
    def save(self):
        (self.root/'update.json').write_text(json.dumps(self.spec))
    def test_real_subprocess_revisions_and_explicit_selection(self):
        plan,shown=m.review(self.root,'update.json','revision.db')
        self.assertIsNone(shown['previous_avatar'])
        run=subprocess.run([sys.executable,'-I','-B',m.__file__,'--root',str(self.root),'--plan',json.dumps(plan)],
                           capture_output=True,text=True,timeout=30)
        self.assertEqual(run.returncode,0,run.stdout+run.stderr)
        result=json.loads(run.stdout)
        self.assertEqual(result['status'],'local_catalog_revised')
        self.assertEqual((self.root/'catalog.db').read_bytes(),self.original)
        cat=AssistantLibrary(self.root/'revision.db')
        self.assertEqual(cat.read_asset('assistant',self.first['id'],1),b'original')
        self.assertEqual(cat.read_asset('assistant',self.first['id'],2),b'revised')
        self.assertEqual(cat.selected_avatar('assistant'),self.spec['select'])
    def test_tampered_sql_and_corrupt_content(self):
        for stmt in ("CREATE TRIGGER surprise AFTER INSERT ON asset BEGIN DELETE FROM revision; END",
                     "UPDATE blob SET content=x'12'"):
            (self.root/'catalog.db').write_bytes(self.original)
            with closing(sqlite3.connect(self.root/'catalog.db')) as db, db:db.execute(stmt)
            with self.assertRaises(ValueError):m.review(self.root,'update.json','revision.db')
            self.assertFalse((self.root/'revision.db').exists())
    def test_stale_and_invalid_selection(self):
        self.spec['assets'][0]['previous']['version']=2;self.save()
        with self.assertRaises(ValueError):m.review(self.root,'update.json','revision.db')
        self.spec['assets'][0]['previous']['version']=1
        self.spec['select']={'id':self.first['id'],'version':1};self.save()
        with self.assertRaises(ValueError):m.review(self.root,'update.json','revision.db')
    def test_source_changes_and_sidecar(self):
        plan,_=m.review(self.root,'update.json','revision.db')
        (self.root/'notes.md').write_text('changed')
        with self.assertRaises(ValueError):m.execute(self.root,plan)
        (self.root/'catalog.db-wal').write_bytes(b'not closed')
        with self.assertRaises(ValueError):m.review(self.root,'update.json','revision.db')
        self.assertFalse((self.root/'revision.db').exists())
    def test_router_prepares_update(self):
        row=actions()['tool.assistant_library_update']
        self.assertEqual(resolve('Update assistant library')['id'],row['id'])
        model=Mock();model.chat.return_value=json.dumps({'spec':self.spec,'output':'revision.db'})
        got=prepare_typed(model,'fixture',row,'Update assistant library catalog.db, revise notes',self.root,['catalog.db','notes.md'])
        self.assertEqual(got['spec'],self.spec)
        prompt=model.chat.call_args.args[1]
        self.assertIn(self.first['id'],prompt)
        self.assertIn(self.avatar['id'],prompt)
        self.assertNotIn('owner notes',prompt)
        self.assertIn('missing',prepare_typed(model,'fixture',row,'Update assistant library',self.root,['catalog.db','notes.md']))
    def test_bound_output_and_revision_id_choices(self):
        row=actions()['tool.assistant_library_update']
        phrase='Update assistant library catalog.db, revise notes from notes.md, select avatar revision 1, save new revision.db.'
        model=Mock()
        correct={'spec':self.spec,'output':'revision.db'}
        model.chat.side_effect=[json.dumps(dict(correct,output='revision.json')),json.dumps(correct)]
        result=prepare_typed(model,'fixture',row,phrase,self.root,['catalog.db','notes.md'])
        self.assertEqual(result,correct)
        self.assertEqual(model.chat.call_count,2)
        prompt=model.chat.call_args.args[1]
        self.assertIn('Use exact requested new .db output: revision.db',prompt)
        schema=json.loads(typed_generation_schema([{'role':'user','content':prompt}]))['anyOf'][0]['properties']
        self.assertEqual(schema['output'],{'enum':['revision.db']})
        spec=schema['spec']['properties']
        self.assertEqual(spec['catalog'],{'enum':['catalog.db']})
        fields=spec['assets']['items']['properties']
        self.assertEqual(fields['path'],{'enum':['notes.md']})
        self.assertEqual(fields['previous']['properties']['id'],{'enum':[self.first['id']]})
        self.assertEqual(spec['assets']['minItems'],1)
        self.assertEqual(spec['assets']['maxItems'],1)
        self.assertEqual(spec['select']['properties']['id'],{'enum':[self.avatar['id']]})
        self.assertFalse((self.root/'revision.db').exists())
        # A syntactically valid invented/replaced ID must be corrected rather
        # than copied into the review or silently normalized by the host.
        bad=json.loads(json.dumps(correct))
        bad['spec']['assets'][0]['previous']['id']='f'*32
        model.reset_mock();model.chat.side_effect=[json.dumps(bad),json.dumps(correct)]
        self.assertEqual(prepare_typed(model,'fixture',row,phrase,self.root,['catalog.db','notes.md']),correct)
        self.assertEqual(model.chat.call_count,2)
        model.reset_mock();model.chat.side_effect=[json.dumps(bad),json.dumps(bad)]
        with self.assertRaises(ValueError):
            prepare_typed(model,'fixture',row,phrase,self.root,['catalog.db','notes.md'])
        self.assertFalse((self.root/'revision.db').exists())

    def test_revision_and_selection_do_not_duplicate_asset_sources(self):
        row=actions()['tool.assistant_library_update']
        phrase='Update assistant library catalog.db: revise notes from notes.md, origin owner_import, select avatar avatar revision 1, save new revision.db.'
        correct={'spec':self.spec,'output':'revision.db'}
        bad=json.loads(json.dumps(correct))
        bad['spec']['assets'].append({'name':'avatar','path':'notes.md','category':'avatar','origin':'local_artifact',
                                      'previous':{'id':self.avatar['id'],'version':1}})
        model=Mock();model.chat.side_effect=[json.dumps(bad),json.dumps(correct)]
        paths=['catalog.db','notes.md']
        self.assertEqual(prepare_typed(model,'fixture',row,phrase,self.root,paths),correct)
        schema=json.loads(typed_generation_schema([{'role':'user','content':model.chat.call_args.args[1]}]))['anyOf'][0]['properties']['spec']['properties']
        self.assertEqual(schema['assets']['minItems'],1)
        self.assertEqual(schema['assets']['maxItems'],1)
        fields=schema['assets']['items']['properties']
        self.assertEqual(fields['name'],{'enum':['notes']})
        self.assertEqual(fields['origin'],{'enum':['owner_import']})
        self.assertEqual(schema['select']['properties']['id'],{'enum':[self.avatar['id']]})
        for mutation in ('wrong_origin','no_selection','new_instead_of_revision'):
            wrong=json.loads(json.dumps(correct))
            if mutation=='wrong_origin':wrong['spec']['assets'][0]['origin']='local_artifact'
            elif mutation=='no_selection':wrong['spec']['select']=None
            else:wrong['spec']['assets'][0]['previous']=None
            model.reset_mock();model.chat.side_effect=[json.dumps(wrong)]*2
            with self.assertRaises(ValueError):prepare_typed(model,'fixture',row,phrase,self.root,paths)
        self.assertFalse((self.root/'revision.db').exists())

    def test_preserve_selection_in_new_revision(self):
        plan,_=m.review(self.root,'update.json','revision.db');m.execute(self.root,plan)
        self.spec={'catalog':'revision.db','assets':[{'name':'new','path':'manifest.json','category':'reference','origin':'owner_import','previous':None}], 'select':None}
        self.save()
        plan,_=m.review(self.root,'update.json','next.db')
        result=m.execute(self.root,plan)
        self.assertEqual(result['selected_avatar'],{'id':self.avatar['id'],'version':1})

if __name__=='__main__':unittest.main()
