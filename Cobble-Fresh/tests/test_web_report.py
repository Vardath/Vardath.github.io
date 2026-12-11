from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from cobble.state import State
from cobble.web_report import report,WebReportWorker

class WebReport(unittest.TestCase):
    def test_keeps_csv_data_in_text_not_markup(self):
        raw=b'label,cost\n"<script>bad()</script>",2\n"desk, left",5\n'
        page,n=report(raw,'Read <only>.csv')
        self.assertEqual(n,2)
        self.assertIn(b'&lt;script&gt;',page)
        self.assertNotIn(b'<script>',page)

    def test_actual_worker_writes_report_without_publishing(self):
        with TemporaryDirectory() as directory:
            p=Path(directory); state=State(p/'state.sqlite')
            (p/'sales.csv').write_bytes(b'item,amount\namber,25\nred,31\n')
            worker=WebReportWorker(state,'P','C',p)
            self.assertIn('Job #1',worker.enqueue('Build a static web report from sales.csv.'))
            worker.pool.shutdown(wait=True)
            self.assertEqual(state.latest_work('P','C',1)['state'],'complete')
            self.assertIn('<td>31</td>',(p/'sales-report.html').read_text())
            self.assertIn('did not overwrite',worker.enqueue('Build a static web report from sales.csv.'))
