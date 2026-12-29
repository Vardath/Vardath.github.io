import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from PIL import Image
from deepthort_local import assistant_library_build as m
from deepthort_local.assistant_library import AssistantLibrary
from deepthort_local.chat_action_router import actions,prepare_typed,resolve,typed_generation_schema

class AssistantLibraryBuildTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.root=Path(temp.name).resolve()
        (self.root/'notes.md').write_text('owner notes',encoding='utf8')
        with Image.new('RGB',(8,8),'red') as image:image.save(self.root/'avatar.png')
        self.spec={'assets':[{'name':'notes','path':'notes.md','category':'document','origin':'owner_import'},
                             {'name':'avatar','path':'avatar.png','category':'avatar','origin':'local_artifact'}]}
        (self.root/'manifest.json').write_text(json.dumps(self.spec),encoding='utf8')
    def test_native_project_subprocess(self):
        plan,_=m.review(self.root,'manifest.json','catalog.db')
        run=subprocess.run([sys.executable,'-I','-B',m.__file__,'--root',str(self.root),'--plan',json.dumps(plan)],
                           capture_output=True,text=True,timeout=30)
        self.assertEqual(run.returncode,0,run.stdout+run.stderr)
        result=json.loads(run.stdout)
        self.assertEqual(result['status'],'local_catalog_created')
        cat=AssistantLibrary(self.root/'catalog.db')
        self.assertEqual(len(cat.list_assets('assistant')),2)
        self.assertEqual(cat.read_asset('assistant',result['assets'][0]['id'],1),b'owner notes')
        self.assertIsNone(cat.selected_avatar('assistant'))
        self.assertFalse(result['published_externally'])
    def test_review_stale_and_overwrite(self):
        plan,_=m.review(self.root,'manifest.json','catalog.db')
        (self.root/'notes.md').write_text('altered')
        with self.assertRaises(ValueError):m.execute(self.root,plan)
        self.assertFalse((self.root/'catalog.db').exists())
        (self.root/'catalog.db').write_bytes(b'existing')
        with self.assertRaises(ValueError):m.review(self.root,'manifest.json','catalog.db')
        self.assertEqual((self.root/'catalog.db').read_bytes(),b'existing')
    def test_natural_chat_prepares_selected_files(self):
        row=actions()['tool.assistant_library_build']
        self.assertEqual(resolve('Create assistant library')['id'],'tool.assistant_library_build')
        model=Mock();model.chat.return_value=json.dumps({'spec':self.spec,'output':'catalog.db'})
        got=prepare_typed(model,'fixture',row,'Create assistant library from notes.md and avatar.png',self.root,
                          ['notes.md','avatar.png'])
        self.assertEqual(got['spec'],self.spec)
        changed={'assets':[dict(self.spec['assets'][0],path='missing.md')]}
        model.chat.return_value=json.dumps({'spec':changed,'output':'catalog.db'})
        with self.assertRaises(ValueError):prepare_typed(model,'fixture',row,'Create assistant library',self.root,['notes.md'])
    def test_explicit_quoted_output_preserved(self):
        row=actions()['tool.assistant_library_build']
        model=Mock()
        phrase='Create assistant library "My Library.db" from notes.md and avatar.png'
        expected={'spec':self.spec,'output':'My Library.db'}
        model.chat.side_effect=[json.dumps(dict(expected,output='Library.db')),json.dumps(expected)]
        got=prepare_typed(model,'fixture',row,phrase,self.root,['notes.md','avatar.png'])
        self.assertEqual(got,expected)
        self.assertEqual(model.chat.call_count,2)
        self.assertFalse((self.root/'My Library.db').exists())

    def test_exact_explicit_asset_labels_are_not_model_guesses(self):
        phrase=('Create assistant library My.db with "avatar.png" named "Blue Dragon", category avatar, origin local_artifact, '
                'and notes.md named Owner Notes, category document, origin owner_import.')
        row=resolve(phrase)
        expected={'spec':{'assets':[dict(self.spec['assets'][0],name='Owner Notes'),
                                    dict(self.spec['assets'][1],name='Blue Dragon')]},'output':'My.db'}
        wrong=json.loads(json.dumps(expected));wrong['spec']['assets'][1]['name']='avatar.png'
        model=Mock();model.chat.side_effect=[json.dumps(wrong),json.dumps(expected)]
        paths=['notes.md','avatar.png']
        self.assertEqual(prepare_typed(model,'fixture',row,phrase,self.root,paths),expected)
        self.assertEqual(model.chat.call_count,2)
        prompt=model.chat.call_args.args[1]
        schema=json.loads(typed_generation_schema([{'role':'user','content':prompt}]))
        assets=schema['anyOf'][0]['properties']['spec']['properties']['assets']
        self.assertEqual(assets['minItems'],2)
        fields={v['properties']['path']['enum'][0]:v['properties'] for v in assets['items']['anyOf']}
        self.assertEqual(fields['avatar.png']['name'],{'enum':['Blue Dragon']})
        self.assertEqual(fields['notes.md']['origin'],{'enum':['owner_import']})
        self.assertIn('Preserve explicitly requested asset metadata',prompt)
        for field,value in [('name','wrong'),('category','artwork'),('origin','owner_import')]:
            wrong=json.loads(json.dumps(expected));wrong['spec']['assets'][1][field]=value
            model.reset_mock();model.chat.side_effect=[json.dumps(wrong)]*2
            with self.assertRaises(ValueError):prepare_typed(model,'fixture',row,phrase,self.root,paths)
        wrong=json.loads(json.dumps(expected));wrong['spec']['assets'].pop()
        model.reset_mock();model.chat.side_effect=[json.dumps(wrong)]*2
        with self.assertRaises(ValueError):prepare_typed(model,'fixture',row,phrase,self.root,paths)
        self.assertFalse((self.root/'My.db').exists())

if __name__=='__main__':unittest.main()
