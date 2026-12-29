import concurrent.futures
import sqlite3
from contextlib import closing
import tempfile
import unittest
from pathlib import Path
from PIL import Image
from deepthort_local.assistant_library import AssistantLibrary

class AssistantLibraryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.db=self.root/'catalog.db'
        self.lib=AssistantLibrary(self.db)
        (self.root/'notes.md').write_text('original')
    def add(self,**kw):
        return self.lib.import_asset('project-a',self.root,'notes.md',name='notes',category='document',origin='owner_import',**kw)
    def test_revisions_and_scope(self):
        first=self.add()
        (self.root/'notes.md').write_text('new version')
        second=self.add(asset_id=first['id'],expected_version=1)
        reopened=AssistantLibrary(self.db)
        self.assertEqual(reopened.read_asset('project-a',first['id'],1),b'original')
        self.assertEqual(reopened.read_asset('project-a',first['id'],2),b'new version')
        self.assertEqual(reopened.list_assets('project-a')[0]['version'],2)
        self.assertEqual(reopened.list_assets('project-b'),[])
        with self.assertRaises(ValueError):
            reopened.read_asset('project-b',first['id'],1)
        self.assertEqual((self.root/'notes.md').read_text(),'new version')
        self.assertFalse(second['model_authorship_verified'])
    def test_concurrent_stale_revision(self):
        first=self.add()
        (self.root/'notes.md').write_text('changed')
        def attempt(_):
            try:return self.add(asset_id=first['id'],expected_version=1)['version']
            except ValueError:return None
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(list(pool.map(attempt,range(2))),[2,None])
        self.assertEqual(self.lib.list_assets('project-a')[0]['version'],2)
    def test_refused_path(self):
        for path in ('../notes.md','state/notes.md','.env','catalog.db'):
            with self.assertRaises(ValueError):
                self.lib.import_asset('project-a',self.root,path,name='x',category='document',origin='owner_import')
        self.assertEqual(self.lib.list_assets('project-a'),[])
    def test_failed_transaction_and_tamper(self):
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("CREATE TRIGGER fail BEFORE INSERT ON revision BEGIN SELECT RAISE(ABORT,'test'); END")
        with self.assertRaises(sqlite3.IntegrityError):self.add()
        with closing(sqlite3.connect(self.db)) as db, db:
            self.assertEqual(db.execute('SELECT count(*) FROM blob').fetchone()[0],0)
            db.execute('DROP TRIGGER fail')
        item=self.add()
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("UPDATE blob SET content=?",(b'corrupt',))
        with self.assertRaises(ValueError):self.lib.read_asset('project-a',item['id'],1)
    def test_avatar_animation_and_explicit_selection(self):
        a=Image.new('RGB',(16,16),'red');b=Image.new('RGB',(16,16),'blue')
        a.save(self.root/'pet.gif',save_all=True,append_images=[b],duration=80,loop=0)
        item=self.lib.import_asset('project-a',self.root,'pet.gif',name='pet',category='avatar',origin='local_artifact')
        self.assertEqual(item['frames'],2)
        self.assertIsNone(self.lib.selected_avatar('project-a'))
        self.lib.select_avatar('project-a',item['id'],1)
        self.assertEqual(AssistantLibrary(self.db).selected_avatar('project-a'),{'id':item['id'],'version':1})
        self.assertEqual(self.lib.list_assets('project-a',origin='local_artifact')[0]['frames'],2)
        a.save(self.root/'pet.gif')
        second=self.lib.import_asset('project-a',self.root,'pet.gif',name='pet',category='avatar',origin='owner_import',asset_id=item['id'],expected_version=1)
        self.assertEqual(second['frames'],1)
        self.assertEqual(self.lib.selected_avatar('project-a')['version'],1)
        with self.assertRaises(ValueError):self.lib.select_avatar('project-b',item['id'],1)

    def test_other_materials_and_exact_origin(self):
        for name,category in [('picture.svg','artwork'),('music.mid','audio'),('clip.mp4','video'),('mesh.obj','design'),('data.csv','reference')]:
            raw=('fixture for '+name).encode()
            (self.root/name).write_bytes(raw)
            item=self.lib.import_asset('project-a',self.root,name,name=name,category=category,origin='owner_import')
            self.assertEqual(self.lib.read_asset('project-a',item['id'],1),raw)
            self.assertEqual(self.lib.list_assets('project-a',category=category)[0]['id'],item['id'])
        self.assertEqual(len(self.lib.list_assets('project-a',origin='owner_import')),5)
        self.assertEqual(self.lib.list_assets('project-a',origin='local_artifact'),[])
        (self.root/'bad.gif').write_bytes(b'not an image')
        with self.assertRaises(OSError):
            self.lib.import_asset('project-a',self.root,'bad.gif',name='bad',category='avatar',origin='owner_import')
        self.assertEqual(len(self.lib.list_assets('project-a')),5)

    def test_duplicate_content_and_different_scope(self):
        first=self.add()
        second=self.lib.import_asset('other-project',self.root,'notes.md',name='other',category='document',origin='owner_import')
        self.assertNotEqual(first['id'],second['id'])
        self.assertEqual(first['sha256'],second['sha256'])
        with closing(sqlite3.connect(self.db)) as db, db:
            self.assertEqual(db.execute('SELECT count(*) FROM blob').fetchone()[0],1)
        with self.assertRaises(ValueError):
            self.add(asset_id=second['id'],expected_version=1)

if __name__=='__main__':unittest.main()
