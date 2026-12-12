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
