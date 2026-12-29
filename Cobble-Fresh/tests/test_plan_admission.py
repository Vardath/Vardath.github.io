from pathlib import Path
import json
from tempfile import TemporaryDirectory
from unittest import TestCase

from cobble.project_bundle import ProjectBundle
from cobble.state import State
from cobble.web_report import WebReportWorker
from cobble.work_receipt import Submitted


class PlanAdmission(TestCase):
    def test_reject_five_generated_drafts_without_starting_an_unrequested_job(self):
        class RepeatingPlanner:
            calls=0
            def answer(self,frames,prompt,**settings):
                self.calls+=1
                return '["optional"]'
        with TemporaryDirectory() as folder:
            root=Path(folder).resolve()
            store=State(root/'state.sqlite')
            planner=RepeatingPlanner()
            report=WebReportWorker(store,'project','main',root)
            worker=ProjectBundle(store,'project','main',root,report=report,planner=planner)
            try:
                (root/'input.csv').write_text('name,count\nsample,2\n',encoding='utf-8')
                raw=json.dumps({'bundle':'result.zip','approved_tasks':[
                    {'id':'needed','kind':'report','input':'input.csv','after':[]},
                    {'id':'optional','kind':'vision','input':'no-vision-file.json','after':[]}],
                    'required':['needed'],'draft':'model'}).encode()
                submitted=worker.enqueue_data('Build the approved local workflow.',raw)
                self.assertIsInstance(submitted,Submitted)
                worker.close()
                self.assertEqual(planner.calls,5)
                jobs=store.list_work('project','main')
                self.assertEqual(len(jobs),1)
                self.assertEqual(jobs[0]['state'],'failed')
                self.assertIn('Five plan checks failed',jobs[0]['detail'])
                self.assertIn('Task is not needed for the requested result: optional',jobs[0]['detail'])
                self.assertFalse((root/'result.zip').exists())
                self.assertFalse((root/'input-report.html').exists())
            finally:
                worker.close()
                report.close()
