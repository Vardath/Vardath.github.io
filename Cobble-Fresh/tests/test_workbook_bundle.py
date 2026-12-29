"""Keep the spreadsheet's input identity and reservations inside its worker."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cobble.project_bundle import ProjectBundle
from cobble.spreadsheet import WorkbookWorker
from cobble.state import State
from cobble.web_report import WebReportWorker


class WorkbookBundle(unittest.TestCase):
    def test_indirect_csv_is_checked_again_after_bundle_admission(self):
        with TemporaryDirectory() as work:
            root=Path(work).resolve()
            store=State(root/'state.sqlite')
            csv=root/'costs.csv'
            csv.write_text('Item,Cost\nInk,10\n',encoding='utf-8')
            (root/'budget.json').write_text(json.dumps(dict(source='costs.csv',
                destination='budget.xlsx',total_column='Cost')),encoding='utf-8')
            (root/'labels.csv').write_text('Item,Label\nInk,blue\n',encoding='utf-8')
            workbook=WorkbookWorker(store,'p','c',root)
            report=WebReportWorker(store,'p','c',root)
            bundle=ProjectBundle(store,'p','c',root,workbook=workbook,report=report)
            self.addCleanup(bundle.close)
            self.addCleanup(workbook.close)
            self.addCleanup(report.close)
            actual=bundle._build
            delayed=[]
            bundle._build=lambda *args:delayed.append(args)
            request='Make a workbook from budget.json and a report from labels.csv, then package as items.zip.'
            order=bundle.enqueue(request)
            bundle.pool.shutdown(wait=True)
            self.assertEqual(order.work_id,1)
            self.assertEqual(len(delayed),1)
            self.assertEqual(store.bundle_children('p','c',1),{})
            csv.write_text('Item,Cost\nInk,999\n',encoding='utf-8')
            actual(*delayed[0])
            receipt=store.latest_work('p','c',1)
            self.assertEqual(receipt['state'],'failed')
            self.assertIn('input changed after its original review',receipt['detail'])
            self.assertEqual(store.bundle_children('p','c',1),{})
            for name in ('budget.xlsx','items.zip','labels-report.html'):
                self.assertFalse((root/name).exists())

    def test_workbook_descriptor_checks_source_quote_scope_and_total_before_registration(self):
        with TemporaryDirectory() as work:
            root=Path(work).resolve()
            store=State(root/'state.sqlite')
            (root/'costs.csv').write_text('Item,Cost\nInk,10\n',encoding='utf-8')
            workbook=WorkbookWorker(store,'p','c',root)
            try:
                for change in ({'source':'../costs.csv'}, {'source':'costs.csv" as "bad.xlsx'},
                               {'destination':'CON.xlsx'},{'total_column':'Missing'},
                               {'destination':'budget.xlsx','unknown':True}):
                    with self.subTest(change=change):
                        body=dict(source='costs.csv',destination='budget.xlsx',total_column='Cost')
                        body.update(change)
                        with self.assertRaises(ValueError):
                            workbook.prepare_bundle(json.dumps(body).encode())
                checked,dest,identity,fingerprint=workbook.prepare_bundle(
                    b'{"source":"costs.csv","destination":"budget.xlsx","total_column":null}')
                self.assertEqual(dest,'budget.xlsx')
                self.assertNotEqual(identity,fingerprint)
                old=root/'costs.csv'
                old.write_text('Item,Cost\nPaper,13\n',encoding='utf-8')
                self.assertIn('changed',workbook.enqueue(checked,expected_csv=identity))
                self.assertIsNone(store.latest_work('p','c',1))
            finally:
                workbook.close()
