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

    def test_resume_keeps_verified_child_and_uses_original_manifest_without_duplicate_execution(self):
        from cobble.state import State
        with TemporaryDirectory() as folder:
            root=Path(folder)
            (root/'second.csv').write_text('a,b\n7,9\n')
            raw=json.dumps(manifest(task('first','report','first.csv'),
                                    task('second','report','second.csv',['first']))).encode()
            state=root/'state.sqlite'
            store=State(state)
            project=str(root.resolve())
            parent=store.register_work(project,'main','Build a local project bundle from launch.json.',1,
                                       bundle_manifest=raw)
            lease=store.claim_work(parent)
            child=store.register_work(project,'main','Build a local web report from first.csv.',1,
                                      bundle_parent=(parent,'first',lease))
            staged=root/'first-report.html'
            staged.write_text('<p>First verified report.</p>')
            active=store.claim_work(child)
            store.progress(child,'running','waiting_verification','Report checked',1,lease=active)
            store.progress(child,'waiting_verification','complete','Report verified',1)
            identity=sha256(staged.read_bytes()).hexdigest()
            store.verify_bundle_child(parent,lease,'first',{staged.name:identity})
            with store.db() as db:
                db.execute('UPDATE work_leases SET expires=0 WHERE work_id=?',(parent,))
            (root/'launch.json').write_text('The original saved work must ignore this replacement.')
            run=subprocess.run([sys.executable,'-m','cobble','--state',str(state),'--workspace',str(root),
                                '--ask','Continue interrupted job #1.'],
                               capture_output=True,text=True,check=True,timeout=15)
            self.assertIn('Continued the same job',json.loads(run.stdout)['response'])
            with closing(sqlite3.connect(state)) as db:
                self.assertEqual(db.execute('SELECT state FROM work ORDER BY id').fetchall(),[('complete',)]*3)
            with ZipFile(root/'submission.zip') as zipped:
                proofs=json.loads(zipped.read('verified-output.json'))
                self.assertEqual(proofs['jobs'],{'first':2,'second':3})
                self.assertEqual(proofs['workflow_source_sha256'],sha256(raw).hexdigest())
                self.assertEqual(sha256(zipped.read('first/first-report.html')).hexdigest(),identity)
                self.assertIn(b'<td>9</td>',zipped.read('second/second-report.html'))

    def test_status_uses_parent_progress_without_hiding_specific_child(self):
        from cobble.reception import Reception
        from cobble.state import State
        with TemporaryDirectory() as folder:
            store=State(Path(folder)/'cobble.sqlite')
            root='project'
            app=Reception(store,root,'main',None)
            try:
                parent=store.register_work(root,'main','Build bundle.',1,
                                           bundle_manifest=json.dumps(manifest(task('first','report','a.csv'))).encode())
                lease=store.claim_work(parent)
                store.progress(parent,'running','running','Starting the local report stage.',0,lease=lease)
                child=store.register_work(root,'main','Create report.',1,bundle_parent=(parent,'first',lease))
                self.assertEqual((parent,child),(1,2))
                self.assertIn('Starting the local report stage',
                              app.submit('What is the team doing now?').result(timeout=2))
                self.assertIn('Job #2 is queued',app.submit('What is the status of job #2?').result(timeout=2))
            finally:
                app.close()

    def test_amendment_fences_an_active_plan_and_changes_only_unstarted_stages(self):
        from threading import Event
        from time import monotonic, sleep
        from cobble.project_bundle import ProjectBundle
        from cobble.reception import Reception
        from cobble.software_work import WorkHub
        from cobble.state import State
        from cobble.web_report import WebReportWorker

        with TemporaryDirectory() as folder:
            root=Path(folder).resolve()
            frozen=Event()
            release=Event()
            class HeldReport(WebReportWorker):
                def build(self,token):
                    order=self.store.report_order(self.project,self.chat,token)
                    if order and order['source_name']=='first.csv':
                        frozen.set()
                        if not release.wait(8):
                            raise RuntimeError('Test did not release first real worker')
                    super().build(token)
            for name,value in [('first',23),('old',33),('new',43)]:
                (root/(name+'.csv')).write_text(f'name,value\n{name},{value}\n')
            start=manifest(task('first','report','first.csv'),task('second','report','old.csv',['first']))
            revised=manifest(task('first','report','first.csv'),task('second','report','new.csv',['first']))
            forbidden=manifest(task('first','report','old.csv'),task('second','report','new.csv',['first']))
            for file,payload in [('launch.json',start),('revision.json',revised),('forbidden.json',forbidden)]:
                (root/file).write_text(json.dumps(payload))
            store=State(root/'state.sqlite')
            project=str(root)
            reports=HeldReport(store,project,'main',root)
            bundle=ProjectBundle(store,project,'main',root,report=reports)
            app=Reception(store,project,'main',None,work=WorkHub(web=reports,projects=bundle))
            try:
                self.assertIn('Job #1',app.submit('Build a local project bundle from launch.json.').result(timeout=2))
                self.assertTrue(frozen.wait(2))
                blocked=app.submit('Amend job #1: use project plan forbidden.json.').result(timeout=2)
                self.assertIn('already started',blocked)
                self.assertIn('Amended the unstarted stages',app.submit(
                    'Amend job #1: use project plan revision.json.').result(timeout=2))
                release.set()
                until=monotonic()+10
                while monotonic()<until:
                    current=store.latest_work(project,'main',1)
                    if current['state'] in ('complete','failed'):
                        break
                    sleep(.05)
                self.assertEqual(current['state'],'complete',current['detail'])
                self.assertFalse((root/'old-report.html').exists())
                with closing(sqlite3.connect(store.filename)) as db:
                    jobs=db.execute('SELECT id,state FROM work ORDER BY id').fetchall()
                    self.assertEqual(jobs,[(1,'complete'),(2,'complete'),(3,'complete')])
                    additions=db.execute('SELECT body FROM amendments WHERE work_id=1').fetchall()
                    self.assertEqual(additions,[('use project plan revision.json.',)])
                with ZipFile(root/'submission.zip') as verified:
                    self.assertIn(b'<td>23</td>',verified.read('first/first-report.html'))
                    self.assertIn(b'<td>43</td>',verified.read('second/new-report.html'))
                    evidence=json.loads(verified.read('verified-output.json'))
                    self.assertNotEqual(evidence['original_manifest_sha256'],evidence['workflow_source_sha256'])
            finally:
                release.set()
                app.close()

    def test_report_crash_before_claim_does_not_leave_project_waiting_forever(self):
        from time import monotonic, sleep
        from cobble.project_bundle import ProjectBundle
        from cobble.state import State
        from cobble.web_report import WebReportWorker
        class CrashingReport(WebReportWorker):
            def build(self,token):
                raise RuntimeError('known fixture crash before claim')
        with TemporaryDirectory() as folder:
            root=Path(folder).resolve()
            store=State(root/'state.sqlite')
            source=root/'first.csv'
            source.write_text('name,value\na,5\n')
            (root/'launch.json').write_text(json.dumps(manifest(task('first','report',source.name))))
            reports=CrashingReport(store,'project','chat',root)
            bundle=ProjectBundle(store,'project','chat',root,report=reports)
            try:
                bundle.enqueue('Build a local project bundle from launch.json.')
                deadline=monotonic()+4
                while monotonic()<deadline:
                    parent=store.latest_work('project','chat',1)
                    if parent['state']=='failed':
                        break
                    sleep(.05)
                self.assertEqual(parent['state'],'failed')
                self.assertIn('known fixture crash before claim',parent['detail'])
                self.assertFalse((root/'submission.zip').exists())
            finally:
                store.cancel_work('project','chat',1)
                bundle.close();reports.close()
