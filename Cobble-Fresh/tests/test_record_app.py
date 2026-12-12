from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from cobble.record_app import record_request, author_records

REQUEST=('Build a Windows records app called "Workshop Stock" with text Item, integer Quantity (0 to 999), '
         'and choice Shelf (Main|Overflow). Save records locally. Let me search saved records.')


class RecordAppTest(unittest.TestCase):
    def test_recognizes_requested_schema_and_refuses_unsafe_or_ambiguous_forms(self):
        name,title,fields=record_request(REQUEST)
        self.assertEqual((name,title),('workshop_stock','Workshop Stock'))
        self.assertEqual(fields,(('text','Item',()),('integer','Quantity',(0,999)),('choice','Shelf',('Main','Overflow'))))
        self.assertIsNone(record_request('Could you tell me what a records app can do?'))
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
