from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cobble.commission import CommissionWorker, RUN_MARKED, candidate, named_deliverables, ready_instruction
from cobble.reception import Reception
from cobble.software_work import WorkHub
from cobble.state import State


BRIEF='''Build the following Windows desktop application as a usable installer. Keep this exact request.

# Local calendar

## Owner workflows 🗓️

List local appointments without contacting a third party. Save appointment names in persistent local storage.

```markdown
## This quoted line is not a new top-level requirement
```

## Availability

Preserve the order of weekdays. Reopening a calendar must not send reminders twice or change a saved event.

## Tests and release

### Scenario A — Reopen

Restart the executable and verify that appointments are still visible.

### Scenario B — Installer

Install into an existing empty folder. Do not claim verification without launching it.
'''


class CommissionTest(unittest.TestCase):
    def test_multibyte_ranges_and_fences(self):
        snapshot=candidate(BRIEF)
        data=BRIEF.encode()
        self.assertEqual(snapshot['brief_sha256'],sha256(data).hexdigest())
        rows=snapshot['index']
        self.assertEqual([r['kind'] for r in rows],['section']*3+['scenario']*2)
        for row in rows:
            chunk=data[row['start_byte']:row['end_byte']]
            self.assertIn(row['heading'],chunk.decode().splitlines()[0])
            self.assertEqual(sha256(chunk).hexdigest(),row['sha256'])
        self.assertIsNone(candidate('Make this brief shorter.\n'+BRIEF))
        self.assertIsNone(candidate('Summarize the following software build plan.\n'+BRIEF))

    def test_ready_prose_reformats_only_direct_sentences_outside_literal_inputs(self):
        heading='Daily utilisation'
        body='## Daily utilisation\nBuild a report from "Time. Save this.csv".\n\nPackage as report.zip.'
        self.assertEqual(ready_instruction(heading,body),
                         ('Build a report from "Time. Save this.csv", Package as report.zip.',False))
        self.assertIsNone(ready_instruction('Library examples',body))
        self.assertIsNone(ready_instruction(heading,body.replace('Build','> Build')))
        self.assertIsNone(ready_instruction(heading,body.replace('Build','    Build')))
        self.assertIsNone(ready_instruction(heading,body.replace('Save this','Save\nthis')))
        self.assertIsNone(ready_instruction(heading,body.replace('\nBuild','\n~~~text\nBuild')+'\n~~~'))
        short='Build a report from inventory.csv, then package as report.zip.'
        self.assertEqual(ready_instruction(heading,'## Daily utilisation\n'+short),(short,True))

    def test_only_explicitly_authorized_top_level_deliverables_start(self):
        line='Deliverable: Build a web report from data.csv and package as report.zip.'
        draft=BRIEF.replace('List local appointments without contacting a third party. Save appointment names in persistent local storage.',line)
        self.assertEqual(named_deliverables(draft,candidate(draft)['index']),[])
        leading='Build this Windows desktop app. '+RUN_MARKED
        fenced=leading+draft[draft.index('\n'):].replace(line,'~~~text\n'+line+'\n~~~')
        self.assertEqual(named_deliverables(fenced,candidate(fenced)['index']),[])
        scenario=fenced.replace('Restart the executable and verify that appointments are still visible.',line)
        self.assertEqual(named_deliverables(scenario,candidate(scenario)['index']),[])
        conflicting=leading+draft[draft.index('\n'):]
        with self.assertRaisesRegex(ValueError,'must contain only'):
            named_deliverables(conflicting,candidate(conflicting)['index'])

    def test_cancel_brief_revokes_both_dispatch_and_assigned_jobs(self):
        with TemporaryDirectory() as folder:
            state=State(Path(folder)/'state.sqlite')
            index=candidate(BRIEF)
            parent=state.register_work('owner','main',BRIEF,0,commission_index=json.dumps(index).encode())
            lease=state.claim_work(parent)
            link=(parent,1,index['index'][0]['sha256'])
            child=state.register_work('owner','main','fixture step',1,bundle_manifest=b'{}',
                                      commission_link=link,commission_lease=lease)
            self.assertEqual(state.cancel_work('owner','main'),(parent,))
            self.assertEqual(state.latest_work('owner','main',child)['state'],'cancelled')
            with self.assertRaisesRegex(ValueError,'brief stopped'):
                state.register_work('owner','main','late step',1,bundle_manifest=b'{}',
                                    commission_link=link,commission_lease=lease)

    def test_dispatch_journal_reserves_exact_plan_and_fingerprints_once(self):
        with TemporaryDirectory() as folder:
            state=State(Path(folder)/'state.sqlite')
            index=candidate(BRIEF)
            parent=state.register_work('owner','main',BRIEF,0,commission_index=json.dumps(index).encode())
            lease=state.claim_work(parent)
            identity=index['index'][0]['sha256']
            link=(parent,1,identity)
            body=b'{}'
            frozen={'report':'a'*64}
            packet=json.dumps({'kind':'bundle','raw':body.decode(),'frozen':frozen}).encode()
            prepared=[(1,identity,sha256(body).hexdigest(),packet)]
            with self.assertRaisesRegex(RuntimeError,'stopped'):
                state.commission_dispatch('owner','elsewhere',parent,lease,prepared)
            state.commission_dispatch('owner','main',parent,lease,prepared)
            with self.assertRaisesRegex(ValueError,'replace'):
                state.commission_dispatch('owner','main',parent,lease,prepared)
            with self.assertRaisesRegex(ValueError,'original brief'):
                state.register_work('owner','main','explicit manual edit',1,
                                    bundle_manifest=body,commission_link=link)
            for wrong in (None,{'report':'b'*64}):
                with self.assertRaisesRegex(ValueError,'does not authorize|no longer authorizes'):
                    state.register_work('owner','main','journal',1,bundle_manifest=body,commission_link=link,
                                        commission_lease=lease,frozen_bundle_inputs=wrong)
            self.assertIsNone(state.commission_dispatch('owner','main',parent,lease)[0]['child_id'])
            child=state.register_work('owner','main','journal',1,bundle_manifest=body,commission_link=link,
                                      commission_lease=lease,frozen_bundle_inputs=frozen)
            row=state.commission_dispatch('owner','main',parent,lease)[0]
            self.assertEqual((row['child_id'],row['state']),(child,'queued'))
            with self.assertRaisesRegex(ValueError,'no longer authorizes'):
                state.register_work('owner','main','duplicate journal',1,bundle_manifest=body,commission_link=link,
                                    commission_lease=lease,frozen_bundle_inputs=frozen)

    def test_named_brief_accepts_windows_timestamp_views_but_rejects_real_changes(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from cobble import commission
        with TemporaryDirectory() as folder:
            root=Path(folder).resolve()
            path=root/'Project requirements.md'
            body=b'\xef\xbb\xbf'+BRIEF.replace('\n','\r\n').encode()
            path.write_bytes(body)
            base=path.lstat()
            values={n:getattr(base,n) for n in ('st_mode','st_dev','st_ino','st_size','st_mtime_ns','st_ctime_ns')}
            opened=SimpleNamespace(**{**values,'st_ctime_ns':values['st_ctime_ns']+100})
            replaced=SimpleNamespace(**{**vars(opened),'st_ino':opened.st_ino+1})
            changed=SimpleNamespace(**{**vars(opened),'st_ctime_ns':opened.st_ctime_ns+100})
            with patch.object(commission,'WINDOWS',True):
                with patch.object(commission.os,'fstat',side_effect=[opened,opened]):
                    reference,text=commission.local_brief(root,path.name)
                    self.assertEqual((reference,text.encode()),(path.name,body))
                with patch.object(commission.os,'fstat',side_effect=[replaced,replaced]):
                    with self.assertRaisesRegex(ValueError,'file identity'):
                        commission.local_brief(root,path.name)
                with patch.object(commission.os,'fstat',side_effect=[opened,changed]):
                    with self.assertRaisesRegex(ValueError,'changed while'):
                        commission.local_brief(root,path.name)
            with patch.object(commission,'WINDOWS',False), patch.object(commission.os,'fstat',return_value=opened):
                with self.assertRaisesRegex(ValueError,'creation/change time'):
                    commission.local_brief(root,path.name)

    def test_named_file_brief_is_exact_snapshot_and_does_not_inherit_later_edits(self):
        from unittest.mock import patch
        from zipfile import ZipFile
        from cobble.project_bundle import ProjectBundle
        from cobble.web_report import WebReportWorker
        with TemporaryDirectory() as folder:
            root=Path(folder).resolve()
            (root/'one.csv').write_bytes(b'item,total\nink,17\n')
            (root/'two.csv').write_bytes(b'item,total\npaper,23\n')
            (root/'three.csv').write_bytes(b'item,total\npens,31\n')
            brief=('\ufeffBuild the following independent local deliverables for Windows.\r\n\r\n'+
                   '\r\n\r\n'.join(
                       f'## {name} — é\r\n\r\nBuild a local web report from {name}.csv and package as {name}.zip.'
                       for name in ('one','two','three'))+'\r\n')
            filename=root/'8 space.md'
            first=brief.encode('utf-8')
            filename.write_bytes(first)
            state=State(root/'state.sqlite')
            web=WebReportWorker(state,'project','main',root)
            bundles=ProjectBundle(state,'project','main',root,report=web)
            worker=CommissionWorker(state,'project','main',bundles,workspace=root)
            owner=Reception(state,'project','main',None,work=WorkHub(commission=worker,projects=bundles,web=web))
            try:
                request='Read "8 space.md" and build it.'
                with patch.object(worker.pool,'submit') as queued:
                    reply=owner.submit(request).result(timeout=5)
                    self.assertIn('retained the exact build brief from "8 space.md"',reply)
                    queued.assert_called_once()
                order=state.commission_order('project','main',1)
                self.assertEqual(order['original'].encode(),first)
                scope=json.loads(order['brief_index'])
                self.assertEqual(scope['brief_sha256'],sha256(first).hexdigest())
                self.assertEqual(state.history('project','main')[0]['request'],request)
                self.assertEqual(state.work_owner_instruction('project','main',1),request)
                filename.write_bytes(first.replace(b'three.zip',b'edited.zip'))
                worker._review(1)
                bundles.pool.shutdown(wait=True)
                self.assertFalse((root/'edited.zip').exists())
                for name,total in (('one',17),('two',23),('three',31)):
                    with ZipFile(root/(name+'.zip')) as result:
                        report=next(p for p in result.namelist() if p.endswith('-report.html'))
                        self.assertIn(f'<td>{total}</td>'.encode(),result.read(report))
                self.assertEqual(filename.read_bytes(),first.replace(b'three.zip',b'edited.zip'))
            finally:
                owner.close()

    def test_file_brief_rejects_other_paths_and_invalid_files_without_work(self):
        with TemporaryDirectory() as parent:
            root=Path(parent).resolve()/'root'
            root.mkdir()
            outside=root.parent/'outside.md'
            outside.write_text(BRIEF,encoding='utf-8')
            (root/'bad.txt').write_bytes(b'\xff\xfeinvalid')
            (root/'big.md').write_bytes(b'x'*(2*1024*1024+1))
            invalid=['../outside.md',str(outside),'absent.md','bad.txt','big.md','con.md']
            try:
                (root/'alias.md').symlink_to(outside)
                invalid.append('alias.md')
            except (OSError,NotImplementedError):
                pass
            state=State(root/'state.sqlite')
            worker=CommissionWorker(state,'project','main',workspace=root)
            try:
                for filename in invalid:
                    reply=worker.enqueue(f'Build the app described in "{filename}".')
                    self.assertIn('No delivery was started',reply,(filename,reply))
                self.assertEqual(state.list_work('project','main'),())
            finally:
                worker.close()

    def test_receptionist_retains_scope_and_reports_real_limit(self):
        with TemporaryDirectory() as folder:
            root=Path(folder)
            state=State(root/'state.sqlite')
            owner=Reception(state,'owner','main',None,work=WorkHub(commission=CommissionWorker(state,'owner','main')))
            try:
                reply=owner.submit(BRIEF).result(timeout=5)
                self.assertIn('Job #1',reply)
                self.assertIn('No executable has been built',reply)
                owner.work.commission.pool.shutdown(wait=True)
                self.assertEqual(state.history('owner','main')[0]['request'],BRIEF)
                order=state.commission_order('owner','main',1)
                self.assertEqual(order['original'],BRIEF)
                self.assertEqual(json.loads(order['brief_index']),candidate(BRIEF))
                self.assertIsNone(state.commission_order('not-owner','main',1))
                status=owner.submit('What is holding up job #1?').result(timeout=5)
                self.assertIn('3 original requirement sections and 2 explicit acceptance scenarios',status)
                self.assertIn('Delivery is blocked',status)
                self.assertEqual(state.latest_work('owner','main',1)['state'],'failed')
                self.assertFalse((root/'setup.exe').exists())
            finally:
                owner.close()

    def test_section_progress_uses_latest_checked_attempt_without_dispatch(self):
        with TemporaryDirectory() as folder:
            state=State(Path(folder)/'state.sqlite')
            index=candidate(BRIEF)
            ident=state.register_work('owner','main',BRIEF,0,commission_index=json.dumps(index).encode())
            lease=state.claim_work(ident)
            state.progress(ident,'running','waiting_verification','Full brief not verified',0,lease=lease)

            def attempt(section, result, *, publish=False):
                link=ident,section,index['index'][section-1]['sha256']
                child=state.register_work('owner','main','test linked operation',1,
                                          bundle_manifest=b'{}',commission_link=link)
                lease=state.claim_work(child)
                if publish:
                    task=state.register_work('owner','main','test individual stage',1,bundle_parent=(child,'step',lease))
                    task_lease=state.claim_work(task)
                    state.progress(task,'running','waiting_verification','Saved file',1,lease=task_lease)
                    state.progress(task,'waiting_verification','complete','Checked file',1)
                    state.verify_bundle_child(child,lease,'step',{'test.txt':'a'*64})
                    self.assertTrue(state.commit_bundle(child,lease,'Checked fixture',lambda: None))
                elif result=='complete':
                    state.progress(child,'running','waiting_verification','Saved fixture',1,lease=lease)
                    state.progress(child,'waiting_verification','complete','Checked fixture',1)
                elif result=='failed':
                    state.progress(child,'running','failed','No local input',0,lease=lease)
                return child

            attempt(1,'failed')
            complete=attempt(1,'complete',publish=True)
            attempt(2,'complete') # A saved count without a checked stage is not enough.
            owner=Reception(state,'owner','main',None)
            outsider=Reception(state,'other','main',None)
            try:
                count=len(state.list_work('owner','main'))
                reply=owner.submit(f"What's the progress on brief job #{ident}?").result(timeout=5)
                self.assertIn('1/3 sections have a checked milestone, 0 active, 1 stopped or unverified, 1 not started',reply)
                self.assertIn('2 acceptance scenarios are not verified',reply)
                self.assertIn(f'Job #{complete} recorded a checked deliverable',
                              owner.submit(f'Check section 1 of brief job #{ident}').result(timeout=5))
                self.assertIn('No checked deliverable',
                              owner.submit(f'How is section 2 of brief job #{ident} going?').result(timeout=5))
                self.assertIn('No linked work',
                              owner.submit(f'Check section 3 of brief job #{ident}').result(timeout=5))
                self.assertIn(f"I don't have a brief job #{ident}",
                              outsider.submit(f'Check section 1 of brief job #{ident}').result(timeout=5))
                self.assertEqual(count,len(state.list_work('owner','main')))
            finally:
                owner.close()
                outsider.close()

    def test_selected_authored_installer_is_scoped_and_needs_a_real_receipt(self):
        from unittest.mock import patch
        from cobble.python_package import PythonPackager
        with TemporaryDirectory() as folder:
            root=Path(folder)
            compiler=root/'compiler.exe'
            compiler.touch()
            state=State(root/'state.sqlite')
            app=PythonPackager(state,'owner','main',root,compiler,root/'makensis.exe')
            brief=BRIEF.replace('## Availability\n\nPreserve the order of weekdays. Reopening a calendar must not send reminders twice or change a saved event.',
                '## Create app\n\nBuild a Windows records app called "Stock" with text Part, integer Count (0 to 99). And make an installer.')
            idx=candidate(brief)
            parent=state.register_work('owner','main',brief,0,commission_index=json.dumps(idx).encode())
            lease=state.claim_work(parent)
            state.progress(parent,'running','failed','The complete brief was not built',0,lease=lease)
            owner=Reception(state,'owner','main',None,work=WorkHub(
                commission=CommissionWorker(state,'owner','main',app_builder=app),python_package=app))
            unrelated=Reception(state,'other','main',None,work=WorkHub(
                commission=CommissionWorker(state,'other','main',app_builder=app)))
            try:
                with patch('cobble.python_package.suitable_runtime',return_value=root), \
                     patch('cobble.tool_installer.configured_nsis',return_value=root/'makensis.exe'), \
                     patch.object(app.pool,'submit') as scheduled:
                    self.assertIn('No selected section started',owner.submit(
                        'Build sections 2 and 3 of brief job #1').result(timeout=5))
                    self.assertFalse(scheduled.called)
                    self.assertIn('found no brief',unrelated.submit('Build section 2 of brief job #1').result(timeout=5))
                    selection='Build section 2 of brief job #1'
                    self.assertIn('section 2 as job #2',owner.submit(selection).result(timeout=5))
                    self.assertEqual(scheduled.call_count,1)
                    self.assertIn('already has job #2',owner.submit(selection).result(timeout=5))
                with state.db() as db:
                    row=db.execute('SELECT m.section,m.section_sha256,m.plan_sha256,p.plan,i.relative_path FROM '
                                   'commission_milestones m JOIN commission_installer_plans p ON p.work_id=m.work_id '
                                   'JOIN work_installers i ON i.work_id=m.work_id').fetchone()
                self.assertEqual(row['section'],2)
                self.assertEqual(row['section_sha256'],idx['index'][1]['sha256'])
                self.assertEqual(sha256(row['plan']).hexdigest(),row['plan_sha256'])
                self.assertEqual(row['relative_path'],'stock/stock-Setup.exe')
                self.assertEqual(state.work_owner_instruction('owner','main',2),selection)
                first=state.claim_work(2)
                self.assertIsNotNone(first)
                self.assertEqual(state.detect_expired('owner','main',clock=lambda:10**11),(2,))
                with patch('cobble.python_package.suitable_runtime',return_value=root), \
                     patch('cobble.tool_installer.configured_nsis',return_value=root/'makensis.exe'), \
                     patch.object(app.pool,'submit') as restarted:
                    (root/'stock').mkdir()
                    self.assertFalse(app.can_continue(2))
                    (root/'stock').rmdir()
                    with state.db() as db:
                        db.execute('UPDATE commission_installer_plans SET plan=? WHERE work_id=2',(b'{}',))
                    self.assertFalse(app.can_continue(2))
                    with state.db() as db:
                        db.execute('UPDATE commission_installer_plans SET plan=? WHERE work_id=2',(row['plan'],))
                    self.assertIn('interrupted',owner.submit('What is the status of job #2?').result(timeout=5))
                    self.assertFalse(restarted.called)
                    self.assertIn('Continued the same job #2',owner.submit(
                        'Continue interrupted job #2.').result(timeout=5))
                    self.assertEqual(restarted.call_count,1)
                    self.assertEqual(restarted.call_args.args[1],2)
                    self.assertEqual(len(state.list_work('owner','main')),2)
                lease=state.claim_work(2)
                state.progress(2,'running','waiting_verification','Fixture processed',1,lease=lease)
                state.progress(2,'waiting_verification','complete','Fixture complete without installer receipt',1)
                self.assertIn('No checked deliverable',owner.submit('Check section 2 of brief job #1').result(timeout=5))
            finally:
                owner.close()
                unrelated.close()

    def test_explicit_marked_installer_can_start_and_continue_without_a_second_command(self):
        from unittest.mock import patch
        from cobble.python_package import PythonPackager
        with TemporaryDirectory() as folder:
            root=Path(folder)
            compiler=root/'compiler.exe'
            compiler.touch()
            state=State(root/'state.sqlite')
            app=PythonPackager(state,'owner','main',root,compiler,root/'makensis.exe')
            commissioner=CommissionWorker(state,'owner','main',app_builder=app)
            owner=Reception(state,'owner','main',None,work=WorkHub(commission=commissioner,python_package=app))
            first='Preserve the order of weekdays. Reopening a calendar must not send reminders twice or change a saved event.'
            line='Build a Windows records app called "Stock" with text Part, integer Count (0 to 99). And make an installer.'
            base=BRIEF.replace('Keep this exact request.','Keep this exact request. '+RUN_MARKED)
            marked=base.replace(first,'Deliverable: '+line)
            try:
                with patch('cobble.python_package.suitable_runtime',return_value=root), \
                     patch('cobble.tool_installer.configured_nsis',return_value=root/'makensis.exe'), \
                     patch.object(app.pool,'submit') as scheduled:
                    rejected=marked.replace('## Tests and release','## Unavailable\n\nDeliverable: Upload all unrelated files.\n\n## Tests and release')
                    self.assertIn('Job #1',owner.submit(rejected).result(timeout=5))
                    commissioner.pool.submit(lambda:None).result(timeout=5)
                    self.assertEqual(state.latest_work('owner','main',1)['state'],'failed')
                    self.assertFalse(scheduled.called)
                    self.assertIn('Job #2',owner.submit(marked).result(timeout=5))
                    commissioner.pool.submit(lambda:None).result(timeout=5)
                    self.assertEqual(scheduled.call_count,1)
                    self.assertEqual(scheduled.call_args.args[1],3)
                    self.assertEqual(state.commission_order('owner','main',2)['original'],marked)
                    self.assertEqual(state.latest_work('owner','main',2)['state'],'waiting_verification')
                    self.assertEqual(state.commission_milestone('owner','main',3)['section'],2)
                    self.assertIsNotNone(state.claim_work(3))
                    self.assertEqual(state.detect_expired('owner','main',clock=lambda:10**11),(3,))
                    self.assertTrue(app.continue_job(3))
                    self.assertEqual(scheduled.call_count,2)
                    self.assertEqual(scheduled.call_args.args[1],3)
                    self.assertEqual(len(state.list_work('owner','main')),3)
            finally:
                owner.close()

    def test_marked_installer_respects_parent_cancellation_between_preflight_and_queue(self):
        from unittest.mock import patch
        from cobble.python_package import PythonPackager
        with TemporaryDirectory() as folder:
            root=Path(folder)
            compiler=root/'compiler.exe'
            compiler.touch()
            state=State(root/'state.sqlite')
            app=PythonPackager(state,'owner','main',root,compiler,root/'makensis.exe')
            commissioner=CommissionWorker(state,'owner','main',app_builder=app)
            owner=Reception(state,'owner','main',None,work=WorkHub(commission=commissioner,python_package=app))
            first='Preserve the order of weekdays. Reopening a calendar must not send reminders twice or change a saved event.'
            text=BRIEF.replace('Keep this exact request.','Keep this exact request. '+RUN_MARKED).replace(first,
                'Deliverable: Build a Windows records app called "Stock" with text Part, integer Count (0 to 99). And make an installer.')
            enqueue=app.enqueue_brief_installer
            def cancel_then_enqueue(request,line,plan,link,*,brief_lease):
                self.assertEqual(state.cancel_work('owner','main',link[0]),(link[0],))
                return enqueue(request,line,plan,link,brief_lease=brief_lease)
            try:
                with patch('cobble.python_package.suitable_runtime',return_value=root), \
                     patch('cobble.tool_installer.configured_nsis',return_value=root/'makensis.exe'), \
                     patch.object(app,'enqueue_brief_installer',side_effect=cancel_then_enqueue), \
                     patch.object(app.pool,'submit') as scheduled:
                    self.assertIn('Job #1',owner.submit(text).result(timeout=5))
                    commissioner.pool.submit(lambda:None).result(timeout=5)
                    self.assertFalse(scheduled.called)
                    self.assertEqual(len(state.list_work('owner','main')),1)
                    self.assertEqual(state.latest_work('owner','main',1)['state'],'cancelled')
            finally:
                owner.close()

    def test_one_active_job_per_section_even_when_different_plans_race(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        with TemporaryDirectory() as folder:
            state=State(Path(folder)/'state.sqlite')
            snapshot=candidate(BRIEF)
            parent=state.register_work('owner','main',BRIEF,0,commission_index=json.dumps(snapshot).encode())
            fence=Barrier(2)
            link=(parent,1,snapshot['index'][0]['sha256'])
            def submit(body):
                fence.wait(timeout=5)
                try:
                    return state.register_work('owner','main','Explicit test plan '+body,1,
                                               bundle_manifest=json.dumps({'name':body}).encode(),commission_link=link)
                except ValueError as error:
                    return str(error)
            with ThreadPoolExecutor(max_workers=2) as threads:
                results=list(threads.map(submit,('first','alternative')))
            self.assertEqual([x for x in results if isinstance(x,int)],[2])
            other=next(x for x in results if isinstance(x,str))
            self.assertIn('Section 1 already has job #2',other)
            self.assertEqual(len(state.list_work('owner','main')),2)
            self.assertEqual(state.cancel_work('owner','main',2),(2,))
            retry=state.register_work('owner','main','New authorized plan',1,
                                      bundle_manifest=b'{"name":"retry"}',commission_link=link)
            self.assertEqual(retry,3)
            self.assertEqual(state.cancel_work('owner','main',parent),(parent,))
            with self.assertRaisesRegex(ValueError,'saved brief was cancelled'):
                state.register_work('owner','main','Unrequested retry',1,
                                    bundle_manifest=b'{"name":"late"}',commission_link=link)

    def test_one_installer_destination_across_chats_without_blocking_other_projects(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        with TemporaryDirectory() as folder:
            state=State(Path(folder)/'state.sqlite')
            barrier=Barrier(2)
            def reserve(chat):
                barrier.wait(timeout=5)
                try:
                    return state.register_work('project',chat,'Installer fixture',1,
                                               installer_path=f'{chat}/Setup.exe')
                except ValueError as error:
                    return str(error)
            with ThreadPoolExecutor(max_workers=2) as threads:
                results=list(threads.map(reserve,('Bench','bench')))
            self.assertEqual([x for x in results if isinstance(x,int)],[1])
            self.assertIn('reserves that output folder',next(x for x in results if isinstance(x,str)))
            self.assertEqual(state.register_work('independent','Main','Different project fixture',1,
                                                 installer_path='bench/Setup.exe'),2)
            winning_chat='Bench' if results[0]==1 else 'bench'
            lease=state.claim_work(1)
            self.assertIsNotNone(lease)
            self.assertEqual(state.detect_expired('project',winning_chat,clock=lambda:10**11),(1,))
            with self.assertRaisesRegex(ValueError,'reserves that output folder'):
                state.register_work('project','Later','Different fixture',1,installer_path='BENCH/Custom.exe')
            self.assertEqual(state.cancel_work('project',winning_chat,1),(1,))
            self.assertEqual(state.register_work('project','Later','Revised fixture',1,
                                                 installer_path='BENCH/Custom.exe'),3)

    def test_unclaimed_installer_can_resume_same_job_after_reopen(self):
        from concurrent.futures import Future
        from unittest.mock import patch
        from cobble.python_package import PythonPackager
        with TemporaryDirectory() as folder:
            root=Path(folder)
            compiler=root/'compiler.exe'
            compiler.touch()
            state=State(root/'state.sqlite')
            first=PythonPackager(state,'owner','main',root,compiler,root/'makensis.exe')
            next_app=PythonPackager(state,'owner','main',root,compiler,root/'makensis.exe')
            line='Build a Windows records app called "Stock" with text Part, integer Count (0 to 99). And make an installer.'
            brief=BRIEF.replace('Preserve the order of weekdays. Reopening a calendar must not send reminders twice or change a saved event.',line)
            index=candidate(brief)
            parent=state.register_work('owner','main',brief,0,commission_index=json.dumps(index).encode())
            link=(parent,2,index['index'][1]['sha256'])
            try:
                with patch('cobble.python_package.suitable_runtime',return_value=root), \
                     patch('cobble.tool_installer.configured_nsis',return_value=root/'makensis.exe'), \
                     patch.object(first.pool,'submit',return_value=Future()) as old, \
                     patch.object(next_app.pool,'submit',return_value=Future()) as restarted:
                    planned=first.prepare_brief_installer(line)
                    task=first.enqueue_brief_installer('Build section 2.',line,planned,link)
                    self.assertEqual(task.work_id,2)
                    self.assertEqual(old.call_count,1)
                    self.assertEqual(state.latest_work('owner','main',2)['state'],'queued')
                    self.assertFalse(first.can_continue(2))
                    self.assertTrue(next_app.can_continue(2))
                    self.assertTrue(next_app.continue_job(2))
                    self.assertFalse(next_app.continue_job(2))
                    self.assertEqual(restarted.call_count,1)
                    self.assertEqual(restarted.call_args.args[1],2)
                    self.assertEqual(len(state.list_work('owner','main')),2)
                    self.assertIsNotNone(state.claim_work(2))
                    self.assertIsNone(state.claim_work(2))
            finally:
                first.close()
                next_app.close()

    def test_plain_independent_brief_validates_every_section_before_any_launch(self):
        from cobble.commission import direct_deliverables

        direct=('Build the following independent local deliverables for Windows.\n\n'
                '## Stock\n\nBuild a Windows records app called "Stock" with text Part, integer Count (0 to 99). And make an installer.\n\n'
                '## Notes\n\nBuild a local web report from ledger.csv and package as notes.zip.\n\n'
                '## Log\n\nBuild a local web report from entries.csv and package as logs.zip.\n')
        sections=candidate(direct)['index']
        self.assertEqual([item[0] for item in direct_deliverables(direct,sections)],[1,2,3])
        self.assertEqual(direct_deliverables(BRIEF,candidate(BRIEF)['index']),[])
        with self.assertRaisesRegex(ValueError,'outside the checked'):
            prose=direct.replace('## Stock','Do not create files yet.\n\n## Stock')
            direct_deliverables(prose,candidate(prose)['index'])
        with self.assertRaisesRegex(ValueError,'outside the checked'):
            prose=direct+'# Additional policy\n\nDo not create files yet.'
            direct_deliverables(prose,candidate(prose)['index'])

        with TemporaryDirectory() as folder:
            from unittest.mock import patch
            state=State(Path(folder)/'jobs.sqlite')
            worker=CommissionWorker(state,'owner','main')
            seen=[]

            def preflight(selected, **kwargs):
                seen.extend(selected)
                raise ValueError('Section 3: required input is missing')

            try:
                with patch.object(worker,'_prepare_selected',side_effect=preflight):
                    worker.enqueue(direct)
                    worker.pool.submit(lambda:None).result(timeout=5)
                self.assertEqual(len(seen),3)
                self.assertEqual(len(state.list_work('owner','main')),1)
                self.assertIn('required input is missing',state.latest_work('owner','main',1)['detail'])
                self.assertEqual(state.commission_order('owner','main',1)['original'],direct)
            finally:
                worker.close()

    def test_full_records_blueprint_prepares_one_recoverable_installer_without_dropping_scope(self):
        from unittest.mock import patch
        from cobble.commission import structured_records_brief
        from cobble.python_package import PythonPackager
        from cobble.record_app import record_request

        brief=('Build a Windows records app called "Workshop Stock".\n\n'
               '## Fields\n- Part: text\n- Count: integer (0 to 90)\n- Shelf: choice (Main|Overflow)\n\n'
               '## Records\nSave records locally.\nLet me search saved records.\n\n'
               '## Installer\nCreate a fresh Windows installer.\n')
        snap=candidate(brief)
        fields=structured_records_brief(brief,snap)
        self.assertEqual((fields[0],fields[1]),(1,snap['index'][0]['sha256']))
        self.assertEqual(record_request(fields[2].split(' And make an installer.')[0])[2],
                         (('text','Part',()),('integer','Count',(0,90)),('choice','Shelf',('Main','Overflow'))))
        bad=brief.replace('Let me search saved records.','Let me phone a supplier.')
        with self.assertRaisesRegex(ValueError,'unsupported action'):
            structured_records_brief(bad,candidate(bad))
        with TemporaryDirectory() as name:
            root=Path(name)
            compiler=root/'compiler.exe'
            compiler.touch()
            state=State(root/'state.sqlite')
            app=PythonPackager(state,'owner','main',root,compiler,root/'makensis.exe')
            worker=CommissionWorker(state,'owner','main',app_builder=app)
            try:
                with patch('cobble.python_package.suitable_runtime',return_value=root), \
                     patch('cobble.tool_installer.configured_nsis',return_value=root/'makensis.exe'), \
                     patch.object(app.pool,'submit') as scheduled:
                    worker.enqueue(bad)
                    worker.pool.submit(lambda:None).result(timeout=5)
                    self.assertFalse(scheduled.called)
                    worker.enqueue(brief)
                    worker.pool.submit(lambda:None).result(timeout=5)
                    self.assertEqual(scheduled.call_args.args[1],3)
                    self.assertEqual(state.commission_order('owner','main',2)['original'],brief)
                    self.assertEqual(state.latest_work('owner','main',2)['state'],'waiting_verification')
                    self.assertTrue(state.claim_work(3))
                    state.detect_expired('owner','main',clock=lambda:10**11)
                    self.assertTrue(app.can_continue(3))
                    self.assertTrue(app.continue_job(3))
                    self.assertEqual(scheduled.call_args.args[1],3)
                    self.assertEqual(len(state.list_work('owner','main')),3)
            finally:
                worker.close()
                app.close()
