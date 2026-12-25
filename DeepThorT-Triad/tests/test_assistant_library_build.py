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
from deepthort_local.chat_action_router import actions,prepare_typed,resolve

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

if __name__=='__main__':unittest.main()
