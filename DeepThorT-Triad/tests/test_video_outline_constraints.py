"""Exact video directive and constrained output tests; no inference claim."""
from copy import deepcopy
import json
import unittest
from deepthort_local import video_planning as v
from deepthort_local.chat_action_router import typed_generation_schema
from tests import test_ci_native_video_plan as native_fixture

class OutlineConstraints(unittest.TestCase):
    def setUp(self):
        fixture=native_fixture.NativeVideoPlanContract()
        fixture.setUp()
        self.req,self.plan=fixture.req,fixture.plan

    def test_clear_directives_and_ambiguous_plot(self):
        self.assertEqual(v.explicit_short_constraints(self.req['prompt']),
                         {'target_seconds':30,'aspect':'16:9','scene_count':2})
        self.assertEqual(v.explicit_short_constraints('Create a two minute narrated video'),{'target_seconds':120})
        self.assertEqual(v.explicit_short_constraints('Could you please make me a 30-second narrated video?'),{'target_seconds':30})
        self.assertEqual(v.explicit_short_constraints('I want you to create a 2 minute video with aspect ratio 16:9.'),{'target_seconds':120,'aspect':'16:9'})
        self.assertEqual(v.explicit_short_constraints('Cobble, please make a 30 second video.'),{'target_seconds':30})
        self.assertEqual(v.explicit_short_constraints('How can I make a 30-second video?'),{})
        self.assertEqual(v.explicit_short_constraints('Create a video about 30 seconds of an experiment with a 16:9 window'),{})
        self.assertEqual(v.explicit_short_constraints('Make a 9:16 video or use 16:9'),{})
        self.assertEqual(v.explicit_short_constraints('Create a video, aspect ratio 1:1'),{'aspect':'1:1'})
        self.assertEqual(v.requested_seconds('Create a ten hour video'),36000)

    def test_persisted_wrong_outline_rejected_at_product_boundary(self):
        for field,value in [('target_seconds',60),('aspect','9:16')]:
            p=deepcopy(self.plan);p['outline'][field]=value
            with self.assertRaisesRegex(ValueError,field):v.validate_plan(self.req,p)
        p=deepcopy(self.plan);p['outline']['scenes'].pop();p['scripts'].pop()
        with self.assertRaisesRegex(ValueError,'scene_count'):v.validate_plan(self.req,p)
        self.assertEqual(v.validate_plan(self.req,self.plan),self.plan)

    def test_exact_scene_phrase_and_approximate_narration_budget(self):
        self.assertEqual(v.explicit_scene_phrases(self.req['prompt']),{1:'brass lantern',2:'silver river'})
        self.assertEqual(v.short_scene_word_budget(self.req['prompt'],self.plan['outline']),(32,44,38))
        self.assertEqual(v.explicit_scene_phrases('Make a video about a river.'),{})
        p=deepcopy(self.plan);p['scripts'][1]['visual']='The river was silver.'
        with self.assertRaisesRegex(ValueError,'exact requested phrase'):
            v.validate_plan(self.req,p)
        row={k:x for k,x in self.plan['scripts'][0].items() if k!='scene'}
        with self.assertRaisesRegex(ValueError,'narration has'):
            v.validate_scene_binding(row,1,self.req['prompt'],self.plan['outline'],check_words=True)

    def test_short_approved_scene_gains_original_narrative_detail(self):
        plan=deepcopy(self.plan);calls=[];reviews=[]
        plan['scripts'][0]['narration']='I found a brass lantern beneath an old stone arch while the cold mist gathered around the roots of the ancient trees.'
        plan['scripts'][1]['narration']='I crossed a silver river in the quiet night. The lantern glowed as the current moved around my feet, guiding my steps safely toward the far bank, until I could finally stand on shore.'
        addition='Its warm flame lit the moss ahead, and I followed the narrow path toward the river.'
        class Council:
            def _run(self,client,**kw):
                calls.append(kw['prompt'])
                if kw['role']=='JANUS_VIDEO_OUTLINE':return json.dumps(plan['outline'])
                if kw['prompt'].startswith('COBBLE_VIDEO_NARRATION_SUPPLEMENT'):
                    return json.dumps({'addition':addition})
                row=plan['scripts'][0 if len(calls)==2 else 1]
                return json.dumps({k:v for k,v in row.items() if k!='scene'})
        def review(proposal,focus):
            reviews.append(proposal);return {'accepted':True}
        result=v.create_plan(None,Council(),self.req,review=review)
        self.assertEqual(result['scripts'][0]['narration'],plan['scripts'][0]['narration']+' '+addition)
        self.assertEqual(result['scripts'][0]['visual'],plan['scripts'][0]['visual'])
        self.assertEqual(len(calls),4)
        self.assertEqual(len(reviews),4)
        self.assertIn('addition',json.loads(typed_generation_schema([{'role':'user','content':calls[2]}]))['properties'])
        self.assertEqual(reviews[2]['script']['narration'],result['scripts'][0]['narration'])

    def test_shorter_native_addition_retained_then_remaining_words_repaired(self):
        plan=deepcopy(self.plan);calls=[];reviews=[]
        plan['scripts'][0]['narration']='I found a brass lantern beneath the arch and carried it towards the river.'
        plan['scripts'][1]['narration']='I crossed a silver river in the quiet night. The lantern glowed as the current moved around my feet, guiding my steps safely toward the far bank, until I could finally stand on shore.'
        first='Its flame caught the rain, scattering gold across the wet stones and the moss.'
        second='A distant bell rang across the valley.'
        additions=iter([first,second])
        class Council:
            def _run(self,client,**kw):
                calls.append(kw['prompt'])
                if kw['role']=='JANUS_VIDEO_OUTLINE':return json.dumps(plan['outline'])
                if kw['prompt'].startswith('COBBLE_VIDEO_NARRATION_SUPPLEMENT'):
                    return json.dumps({'addition':next(additions)})
                row=plan['scripts'][0 if len(calls)==2 else 1]
                return json.dumps({k:v for k,v in row.items() if k!='scene'})
        def review(proposal,focus):
            reviews.append(proposal);return {'accepted':True}
        result=v.create_plan(None,Council(),self.req,review=review)
        self.assertEqual(result['scripts'][0]['narration'],plan['scripts'][0]['narration']+' '+first+' '+second)
        self.assertIn(first,calls[3])
        self.assertEqual(len(calls),5)
        self.assertEqual(len(reviews),5)
        self.assertGreaterEqual(len(result['scripts'][0]['narration'].split()),32)
        self.assertLessEqual(len(result['scripts'][0]['narration'].split()),44)

    def test_wrong_duration_corrected_before_independent_review(self):
        plan=deepcopy(self.plan);calls=[];reviews=[]
        plan['scripts'][0]['narration']='I found a brass lantern beneath an old stone arch. Its warm light travelled across the wet stones, and I carried it gently down toward the water, where the trees cast long shadows.'
        plan['scripts'][1]['narration']='I crossed a silver river in the quiet night. The lantern glowed as the current moved around my feet, guiding my steps safely toward the far bank, until I could finally stand on shore.'
        class Council:
            def _run(self,client,**kw):
                calls.append(kw['prompt'])
                if kw['role']=='JANUS_VIDEO_OUTLINE':
                    draft=deepcopy(plan['outline'])
                    if len(calls)==1:draft['target_seconds']=60
                    return json.dumps(draft)
                row=plan['scripts'][len(calls)-3]
                return json.dumps({k:v for k,v in row.items() if k!='scene'})
        def review(proposal,focus):
            reviews.append(proposal);return {'accepted':True}
        result=v.create_plan(None,Council(),self.req,review=review)
        self.assertEqual(result,plan)
        self.assertEqual(len(calls),4)
        self.assertIn('expected 30, received 60',calls[1])
        self.assertEqual(len(reviews),3)
        # Structured output binds only field layout, not story values.
        for prompt in calls:
            schema=json.loads(typed_generation_schema([{'role':'user','content':prompt}]))
            self.assertFalse(schema['additionalProperties'])
        first=json.loads(typed_generation_schema([{'role':'user','content':calls[0]}]))
        scene=json.loads(typed_generation_schema([{'role':'user','content':calls[-1]}]))
        self.assertEqual(first['properties']['title']['type'],'string')
        self.assertNotIn('enum',scene['properties']['narration'])
        page=json.loads(typed_generation_schema([{'role':'user','content':
          'Continue the same long-form storyboard. Return ONLY JSON with scenes: exactly 2 objects'}]))
        self.assertEqual(page['required'],['scenes'])
        self.assertIsNone(typed_generation_schema([{'role':'user','content':'Tell me about storyboard formats'}]))
