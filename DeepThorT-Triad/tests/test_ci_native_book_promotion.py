import copy,hashlib,json,tempfile,unittest
from pathlib import Path
from ci_native_book_promotion import connector_fixture,verify_plan,research,URL
from deepthort_local import book_promotion
from deepthort_local.triad_profiles import ALL_PROFILES

class NativePromotionEvidence(unittest.TestCase):
    def evidence(self):
        body='Discover the river libraries of folklore.'
        draft={'spec':{'research':'research.json','drafts':[{'outlet':'reader-news','copy':body+' '+URL}]},'output':'campaign.json'}
        call={'role':'janus','revision':ALL_PROFILES['janus'][2],'pid':1,'generation':{'budget_observed':True},'answer':json.dumps({'copy':body})}
        report=book_promotion.rank(research(),draft['spec']['drafts']);raw=json.dumps(report).encode()
        receipt={'sha256':hashlib.sha256(raw).hexdigest(),'status':'drafted'}
        return draft,[call],report,receipt,raw
    def test_exact_draft_and_receipt(self):
        args=self.evidence();self.assertTrue(verify_plan(*args).endswith(URL))
        with tempfile.TemporaryDirectory() as d:
            fixture=connector_fixture(Path(d),verify_plan(*args))
            self.assertTrue(fixture['uncertain_restart_blocked']);self.assertFalse(fixture['live_network_used'])
            self.assertEqual(fixture['synthetic_provider_mutations'],2)
    def test_missing_native_and_changed_draft_refused(self):
        for invalid in ('role','prose','authorization','link','outlet','digest'):
            with self.subTest(invalid=invalid):
                d,c,r,p,raw=self.evidence()
                if invalid=='role':c[0]['role']='implementation'
                if invalid=='prose':c[0]['answer']='{"copy":"Unrelated text"}'
                if invalid=='authorization':r['spend_authorized']=True
                if invalid=='link':d['spec']['drafts'][0]['copy']='Wrong https://example.org'
                if invalid=='outlet':d['spec']['drafts'][0]['outlet']='paid'
                if invalid=='digest':p['sha256']='0'*64
                with self.assertRaises(ValueError):verify_plan(d,c,r,p,raw)
