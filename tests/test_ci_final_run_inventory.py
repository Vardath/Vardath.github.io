import copy
import unittest
from pathlib import Path

from ci_final_run_inventory import ARTIFACTS, REQUIRED, WORKFLOW, audit

class FinalInventory(unittest.TestCase):
    def setUp(self):
        self.commit='a'*40
        self.run={'id':42,'path':WORKFLOW,'head_sha':self.commit,'status':'completed','conclusion':'success'}
        self.jobs=[{'name':name,'run_id':42,'status':'completed','conclusion':'success',
                    'steps':[{'name':step,'status':'completed','conclusion':'success'} for step in steps]}
                   for name,steps in REQUIRED.items()]
        self.artifacts=[{'name':name,'expired':False,'size_in_bytes':1,'workflow_run':{'id':42,'head_sha':self.commit}} for name in ARTIFACTS]
    def check(self):
        return audit(self.run,self.jobs,self.artifacts,self.commit)
    def test_complete_metadata_is_not_release(self):
        result=self.check()
        self.assertTrue(result['metadata_inventory_passed'])
        self.assertFalse(result['receipt_contents_verified'])
        self.assertFalse(result['whole_release_verified'])
    def test_planner_scenario_receipt_and_step_required(self):
        self.artifacts=[a for a in self.artifacts if a['name']!='Cobble-original-native-planner-scenarios-evidence']
        self.assertFalse(self.check()['metadata_inventory_passed'])
        self.artifacts.append({'name':'Cobble-original-native-planner-scenarios-evidence','expired':False,'size_in_bytes':1,'workflow_run':{'id':42,'head_sha':self.commit}})
        case=next(j for j in self.jobs if j['name']=='continue-installed-capability-tests')
        case['steps']=[s for s in case['steps'] if not s['name'].startswith('Verify native Planner uses original Bayesian')]
        self.assertFalse(self.check()['metadata_inventory_passed'])
    def test_promotion_gallery_both_required(self):
        for name in ('Cobble-original-native-promotion-evidence','Cobble-original-native-assistant-gallery-evidence'):
            with self.subTest(name=name):
                old=self.artifacts
                self.artifacts=[a for a in old if a['name']!=name]
                self.assertFalse(self.check()['metadata_inventory_passed'])
                self.artifacts=old
        job=next(j for j in self.jobs if j['name']=='continue-installed-capability-tests')
        for marker in ('drafts a reviewed book promotion','builds and revises an assistant library'):
            with self.subTest(marker=marker):
                step=next(s for s in job['steps'] if marker in s['name'])
                step['conclusion']='skipped'
                self.assertFalse(self.check()['metadata_inventory_passed'])
                step['conclusion']='success'
    def test_exact_artifact_source_required(self):
        first=self.artifacts[0]['workflow_run']
        first['head_sha']='b'*40
        self.assertFalse(self.check()['metadata_inventory_passed'])
        del first['head_sha']
        self.assertFalse(self.check()['metadata_inventory_passed'])
    def test_final_workflow_preserves_exact_scoped_scheduler_and_codec(self):
        root=Path(__file__).resolve().parents[2]
        full=(root/WORKFLOW).read_text()
        focused=(root/'.github/workflows/cobble-original-focused-capabilities.yml').read_text()
        for name,next_name in [('installed-recurring-scheduler','affected-broker-and-new-receptionist'),
                               ('actual-installed-codec-exports','native-browser-player-authoring')]:
            with self.subTest(name=name):
                start=focused.index('  '+name+':\n')
                end=focused.index('  '+next_name+':\n',start)
                lines=focused[start:end].splitlines(keepends=True)
                self.assertEqual(lines[1].strip(),'needs: build-focused-installer')
                self.assertIn('needs.build-focused-installer.outputs.',lines[2])
                lines[1]='    needs: clean-setup-and-boot\n'
                del lines[2]
                self.assertIn(''.join(lines),full)
        self.assertIn('DeepThorT-Triad/ci/full-capability-acceptance.json',full)
    def test_wrong_commit_or_workflow(self):
        for field,value in [('head_sha','b'*40),('path','.github/workflows/cobble-original-focused-capabilities.yml')]:
            with self.subTest(field=field):
                old=self.run[field]
                self.run[field]=value
                self.assertFalse(self.check()['metadata_inventory_passed'])
                self.run[field]=old
    def test_missing_codec_or_duration(self):
        for name in ('actual-installed-codec-exports','installed-recurring-scheduler','exact-duration-local-song (480)'):
            with self.subTest(name=name):
                old=self.jobs
                self.jobs=[j for j in self.jobs if j['name']!=name]
                self.assertFalse(self.check()['metadata_inventory_passed'])
                self.jobs=old
    def test_skipped_or_failed_required_step(self):
        for outcome in ('skipped','failure','cancelled'):
            with self.subTest(outcome=outcome):
                self.jobs[0]['steps'][0]['conclusion']=outcome
                self.assertFalse(self.check()['metadata_inventory_passed'])
    def test_replayed_job_or_artifact(self):
        self.jobs[0]['run_id']=41
        self.assertFalse(self.check()['metadata_inventory_passed'])
        self.jobs[0]['run_id']=42
        self.artifacts[0]['workflow_run']['id']=41
        self.assertFalse(self.check()['metadata_inventory_passed'])
    def test_duplicate_missing_or_expired_artifact(self):
        first=self.artifacts[0]
        self.artifacts.append(copy.deepcopy(first))
        self.assertFalse(self.check()['metadata_inventory_passed'])
        self.artifacts.pop()
        first['expired']=True
        self.assertFalse(self.check()['metadata_inventory_passed'])
        self.artifacts.pop(0)
        self.assertFalse(self.check()['metadata_inventory_passed'])
    def test_ambiguous_multiple_job_attempts_are_rejected(self):
        self.jobs.append(copy.deepcopy(self.jobs[0]))
        self.assertFalse(self.check()['metadata_inventory_passed'])
    def test_failed_run_or_unknown_failed_job(self):
        self.run['conclusion']='failure'
        self.assertFalse(self.check()['metadata_inventory_passed'])
        self.run['conclusion']='success'
        self.jobs.append({'name':'another gate','status':'completed','conclusion':'failure'})
        self.assertFalse(self.check()['metadata_inventory_passed'])
