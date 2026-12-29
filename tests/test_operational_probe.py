import json
import unittest
from unittest.mock import patch,Mock
from deepthort_local.operational_probe import planning,source_update
from deepthort_local.triad_profiles import PROFILES

def health():
    return {'pid':100,'ready':True,'offline':True,'backend':'native-openvino-ir-cpu',
            'serial_memory_mode':True,'memory_retries':0,
            'models':{r:{'name':p[0],'resident':True,'busy':False,'pid':101+i} for i,(r,p) in enumerate(PROFILES.items())}}

class Fixture:
    def __init__(self,*args,**kwargs):self.calls=[]
    def chat(self,session,prompt,max_tokens):
        self.calls.append('janus')
        return json.dumps({'files':[{'path':'settings.json','description':'Set integer count to 7'}]})
    def chat_as(self,role,session,prompt,max_tokens):
        self.calls.append(role)
        # The production PLAN guard expects its first line to be the verdict.
        return 'ACCEPT\nExact requested file and count.'

class OperationalProbeTests(unittest.TestCase):
    def test_actual_planner_review_queue_helpers_accept_serial_mode(self):
        model=Fixture()
        result=planning(health,100,lambda:False,client_factory=lambda *a,**k:model)
        self.assertEqual(result['status'],'passed',result)
        self.assertEqual(model.calls,['janus','sentinel'])
        self.assertEqual(result['evidence']['production_stages']['queue']['count'],1)
    def test_missing_model_not_certified(self):
        result=planning(lambda:None,100,lambda:False)
        self.assertNotEqual(result['status'],'passed')
    def test_source_update_fixture_uses_existing_production_paths(self):
        with patch('deepthort_local.github_self_workspace.source_tree',return_value=('a'*40,'b'*40,{'desktop_app.py':{}})):
            result=source_update()
        self.assertEqual(result['status'],'passed',result)
        self.assertEqual(result['evidence']['production_stages']['package_install_fixture']['status'],'passed')
    def test_source_update_reports_actual_network_failure_separately(self):
        with patch('deepthort_local.github_self_workspace.source_tree',side_effect=OSError('offline')):
            result=source_update()
        self.assertEqual(result['status'],'blocked',result)
        self.assertEqual(result['evidence']['production_stages']['package_install_fixture']['status'],'passed')
