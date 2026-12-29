import copy
import unittest
from ci_native_video_plan import BRIEF,verify_plan,check_calls
from deepthort_local.video_planning import binding,SCHEMA
from deepthort_local.chat_action_router import is_video_production_request

class NativeVideoPlanContract(unittest.TestCase):
    def setUp(self):
        self.req={'id':1,'project':'owned-fixture','chat_id':'synthetic','prompt':BRIEF}
        self.plan={'schema':SCHEMA,'binding':binding(self.req),'status':'reviewed_draft','rendered':False,'assets_acquired':False,'audio_generated':False,
                   'outline':{'title':'A route','audience':'general','language':'English','style':'fiction','aspect':'16:9','target_seconds':30,
                              'scenes':[{'title':'Discovery','intent':'Find a brass lantern'},{'title':'Crossing','intent':'Cross a silver river'}]},
                   'scripts':[{'scene':1,'narration':'I found a brass lantern.','visual':'A brass lantern glowing','asset_source':'generate','research_needed':[]},
                              {'scene':2,'narration':'I crossed a silver river.','visual':'A silver river at night','asset_source':'generate','research_needed':[]}]}
    def test_actual_request_and_exact_plan_constraints(self):
        self.assertTrue(is_video_production_request(BRIEF))
        self.assertEqual(verify_plan(self.req,self.plan),self.plan)
        for path,wrong in [(('outline','target_seconds'),29),(('outline','aspect'),'9:16'),(('outline','language'),'French')]:
            x=copy.deepcopy(self.plan);x[path[0]][path[1]]=wrong
            with self.assertRaises(ValueError):verify_plan(self.req,x)
        for key,wrong in [('asset_source','stock'),('narration','I found a lamp'),('visual','Generic sunset'),('research_needed',['source needed'])]:
            x=copy.deepcopy(self.plan);x['scripts'][0][key]=wrong
            with self.assertRaises(ValueError):verify_plan(self.req,x)
    def test_actual_two_roles_and_generations_required(self):
        rows=[{'role':role,'pid':n+100,'observed':True,'answer':'actual response'} for n,role in enumerate(('janus','sentinel')) for _ in range(3)]
        self.assertEqual(check_calls(rows),{'janus':3,'sentinel':3})
        x=copy.deepcopy(rows);x[0]['observed']=False
        with self.assertRaises(ValueError):check_calls(x)
        with self.assertRaises(ValueError):check_calls(rows[:-1])
        x=copy.deepcopy(rows);x[-1]['pid']=100
        with self.assertRaises(ValueError):check_calls(x)
