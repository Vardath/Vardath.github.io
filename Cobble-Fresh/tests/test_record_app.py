from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from cobble.record_app import record_request, record_csv_request, author_records

REQUEST=('Build a Windows records app called "Workshop Stock" with text Item, integer Quantity (0 to 999), '
         'and choice Shelf (Main|Overflow). Save records locally. Let me search saved records.')


class RecordAppTest(unittest.TestCase):
    def test_recognizes_requested_schema_and_refuses_unsafe_or_ambiguous_forms(self):
        name,title,fields=record_request(REQUEST)
        self.assertEqual((name,title),('workshop_stock','Workshop Stock'))
        self.assertEqual(fields,(('text','Item',()),('integer','Quantity',(0,999)),('choice','Shelf',('Main','Overflow'))))
        self.assertIsNone(record_request('Could you tell me what a records app can do?'))
        self.assertEqual(record_request(REQUEST+' Let me edit and remove saved records.'), (name,title,fields))
        for bad in (REQUEST.replace('Quantity (0 to 999)','Quantity'),
                    REQUEST.replace('Shelf (Main|Overflow)','Shelf (Main|main)'),
                    REQUEST.replace('Quantity (0 to 999)','Item (1 to 10)'),
                    REQUEST+' Upload everything.'):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                record_request(bad)

    def test_generated_archive_preserves_safe_records_across_real_processes(self):
        with TemporaryDirectory() as folder:
            root=Path(folder)
            archive=root/'application.pyz'
            data=root/'records.sqlite'
            _,title,fields=record_request(REQUEST)
            author_records(archive,title,fields)
            write='''
import runpy,sys
from pathlib import Path
app=runpy.run_path(sys.argv[1]); r=app['Records'](Path(sys.argv[2]))
try:
    r.add(['bad','1000','Main'])
except ValueError: pass
else: raise AssertionError('bad field accepted')
assert not r.find()
assert r.add(['Pottery A','17','Main'])==['Pottery A',17,'Main']
assert r.add(['Glaze β','22','Overflow'])==['Glaze β',22,'Overflow']
'''
            read='''
import runpy,sys
from pathlib import Path
app=runpy.run_path(sys.argv[1]); r=app['Records'](Path(sys.argv[2]))
assert r.find()==[['Glaze β',22,'Overflow'],['Pottery A',17,'Main']]
assert r.find('OVERFLOW')==[['Glaze β',22,'Overflow']]
'''
            for code in (write,read):
                subprocess.run([sys.executable,'-I','-c',code,archive,data],timeout=15,check=True)

    def test_generated_store_edits_exact_record_and_refuses_stale_delete(self):
        with TemporaryDirectory() as folder:
            root=Path(folder)
            archive=root/'application.pyz'
            data=root/'records.sqlite'
            _,title,fields=record_request(REQUEST)
            author_records(archive,title,fields)
            code='''
import runpy,sys
from pathlib import Path
db=Path(sys.argv[2])
factory=runpy.run_path(sys.argv[1])['Records']
r=factory(db)
r.add(['First','1','Main'])
r.add(['Second','3','Overflow'])
ident,original=r.find_entries('First')[0]
r.edit(ident,original,['First revised','2','Main'])
try:
    r.delete(ident,original)
except ValueError:
    pass
else:
    raise AssertionError('a stale view removed a revised record')
current=factory(db)
target,updated=current.find_entries('revised')[0]
assert target==ident and updated==['First revised',2,'Main']
current.delete(target,updated)
assert factory(db).find()==[['Second',3,'Overflow']]
'''
            subprocess.run([sys.executable,'-I','-c',code,archive,data],timeout=15,check=True)

    def test_csv_to_app_preserves_cells_and_does_not_seed_twice(self):
        with TemporaryDirectory() as folder:
            root=Path(folder).resolve()
            source=root/'store stock.csv'
            original='SKU,Material,Location\n0007,"Clay, red",\n0008,Glaze β, Shelf 2 \n'.encode('utf-8')
            source.write_bytes(original)
            requested='Build a Windows records app called "Workshop Catalog" from "store stock.csv".'
            result=record_csv_request(root,requested)
            self.assertEqual(result[0],'workshop_catalog')
            self.assertEqual(result[3],(('0007','Clay, red',''),('0008','Glaze β',' Shelf 2 ')))
            archive=root/'application.pyz'; data=root/'work.sqlite'
            author_records(archive,result[1],result[2],result[3])
            common='''
import runpy,sys
from pathlib import Path
r=runpy.run_path(sys.argv[1])['Records'](Path(sys.argv[2]))
'''
            first=common+"assert r.find()==[['0008','Glaze β',' Shelf 2 '],['0007','Clay, red','']]; r.add(['0010','Copper',''])"
            second=common+"assert len(r.find())==3 and r.find('0007')==[['0007','Clay, red','']] and r.find('0010')==[['0010','Copper','']]"
            for step in (first,second):
                subprocess.run([sys.executable,'-I','-c',step,archive,data],timeout=15,check=True)
            self.assertEqual(source.read_bytes(),original)
