from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cobble.natural_bundle import from_owner_text
from cobble.project_bundle import ProjectBundle
from cobble.state import State
from cobble.web_report import WebReportWorker


class NaturalBundleTest(unittest.TestCase):
    def test_snapshot_prevents_dispatch_after_file_changes(self):
        with TemporaryDirectory() as work:
            root=Path(work).resolve()
            store=State(root/'state.sqlite')
            csv=root/'prices.csv'
            csv.write_text('item,price\npear,5\n',encoding='utf-8')
            report=WebReportWorker(store,'owner','plan',root)
            worker=ProjectBundle(store,'owner','plan',root,report=report)
            start=worker._build
            seen=[]
            worker._build=lambda *args:seen.append(args)
            directive='Make a report from prices.csv and package as receipt.zip.'
            try:
                raw,known=from_owner_text(worker,directive)
                order=worker.enqueue_data(directive,raw,frozen=known)
                worker.pool.shutdown(wait=True)
                self.assertEqual(order.work_id,1)
                self.assertEqual(len(seen),1)
                csv.write_text('item,price\npear,10\n',encoding='utf-8')
                start(*seen[0])
                state=store.latest_work('owner','plan',1)
                self.assertEqual(state['state'],'failed')
                self.assertIn('input changed after its original review',state['detail'])
                self.assertEqual(store.bundle_children('owner','plan',1),{})
                self.assertFalse((root/'receipt.zip').exists())
                self.assertFalse((root/'prices-report.html').exists())
            finally:
                worker.close()
                report.close()

    def test_rejects_nonlocal_inputs_unrequested_types_and_unbound_outputs(self):
        with TemporaryDirectory() as work:
            root=Path(work).resolve()
            store=State(root/'state.sqlite')
            (root/'prices.csv').write_text('item,price\npear,5\n',encoding='utf-8')
            bundle=ProjectBundle(store,'owner','plan',root)
            try:
                for directive in ('Make a report from ../prices.csv and package as receipt.zip.',
                                  'Make a narrated video from prices.csv and package as receipt.zip.',
                                  'Make a report from prices.csv.',
                                  'Make a calculator and a report from prices.csv and package as receipt.zip.'):
                    with self.subTest(directive=directive):
                        with self.assertRaises(ValueError):
                            from_owner_text(bundle,directive)
            finally:
                bundle.close()
