from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cobble.commission import CommissionWorker, RUN_MARKED, candidate, named_deliverables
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
