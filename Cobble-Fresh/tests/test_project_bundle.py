from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import sqlite3
from contextlib import closing
import subprocess
import sys
import unittest
from zipfile import ZipFile
from cobble.project_bundle import parse_manifest

def manifest(*tasks):
    return {'bundle':'submission.zip','tasks':list(tasks)}

def task(name,kind,source,needs=()):
    return {'id':name,'kind':kind,'input':source,'after':list(needs)}

class ProjectBundle(unittest.TestCase):
    def test_rejects_cycles_unknown_dependencies_and_external_paths(self):
        for config in (
            manifest(task('one','report','table.csv',['one'])),
            manifest(task('one','report','table.csv',['missing'])),
            manifest(task('one','report','../table.csv')),
            manifest(task('one','shell','command.json')),
            manifest(task('one','report','world.csv'),task('one','report','world.csv')),
        ):
            with self.assertRaises(ValueError):
                parse_manifest(json.dumps(config).encode())

    @unittest.skipUnless(Path('/usr/bin/gcc').is_file(),'GCC required')
    def test_real_mixed_workers_verify_and_bundle_executable_and_report(self):
        with TemporaryDirectory() as folder:
            root=Path(folder)
            payload={'name':'capacity','inputs':[{'name':'hours','min':1,'max':12}],
                     'formula':'hours * 6 + 1','examples':[{'args':[4],'expected':25}]}
            (root/'capacity.json').write_text(json.dumps(payload))
            (root/'data.csv').write_text('hour,capacity\n4,25\n')
            spec=manifest(task('native','formula','capacity.json'),
                          task('table','report','data.csv',['native']))
            (root/'launch.json').write_text(json.dumps(spec))
            state=root/'state.sqlite'
            user='Build a local project bundle from launch.json.'
            run=subprocess.run([sys.executable,'-m','cobble','--state',str(state),'--workspace',str(root),
                                '--compiler','/usr/bin/gcc','--ask',user],capture_output=True,check=True,
                               text=True,timeout=18)
            self.assertIn('Job #1 will verify',json.loads(run.stdout)['response'])
            with closing(sqlite3.connect(state)) as db:
                rows=db.execute('SELECT id,original,state,saved FROM work ORDER BY id').fetchall()
            self.assertEqual([t[2] for t in rows],['complete']*3,rows)
            self.assertEqual([t[3] for t in rows],[1,3,1])
            self.assertEqual(rows[0][1],user)
            with ZipFile(root/'submission.zip') as archive:
                evidence=json.loads(archive.read('verified-output.json'))
                self.assertEqual(evidence['jobs'],{'native':2,'table':3})
                binary=archive.read('native/capacity/capacity')
                self.assertEqual(sha256(binary).hexdigest(),evidence['files']['native']['capacity/capacity'])
                html=archive.read('table/data-report.html')
                self.assertIn(b'<td>25</td>',html)
            saved=root/'reopened-executable'
            saved.write_bytes(binary)
            saved.chmod(0o700)
            self.assertEqual(subprocess.check_output([saved,'4'],text=True),'25\n')

    def test_a_failed_child_never_publishes_a_bundle_or_launches_its_dependant(self):
        with TemporaryDirectory() as folder:
            root=Path(folder)
            (root/'broken.csv').write_text('a,b\n1,2,3\n')
            (root/'good.csv').write_text('a,b\n1,2\n')
            specification=manifest(task('first','report','broken.csv'),
                                   task('second','report','good.csv',['first']))
            (root/'launch.json').write_text(json.dumps(specification))
            state=root/'state.sqlite'
            subprocess.run([sys.executable,'-m','cobble','--state',str(state),'--workspace',str(root),
                            '--ask','Build a local project bundle from launch.json.'],
                           capture_output=True,text=True,check=True,timeout=15)
            self.assertFalse((root/'submission.zip').exists())
            self.assertFalse((root/'good-report.html').exists())
            with closing(sqlite3.connect(state)) as db:
                work=db.execute('SELECT state,detail FROM work ORDER BY id').fetchall()
            self.assertEqual(len(work),2)
            self.assertEqual([row[0] for row in work],['failed','failed'])
            self.assertIn('different column counts',work[0][1])
