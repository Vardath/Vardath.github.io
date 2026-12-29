import json,tempfile,unittest
from pathlib import Path
from owned_audio_browser_workflow import choice,strict_json,browser_assisted
from owned_audio_service_fixture import Request
class BrowserWorkflowTest(unittest.TestCase):
    def setUp(self):
        self.request=Request('Synthetic crystal chime test','Loop',1,'a'*32)
        self.obs={'labels':['Sound description','Type','Request reference','Generate sound'],'options':['One-shot','Loop'],'cost':1}
        self.row=dict(description_control='Sound description',description=self.request.prompt,format_control='Type',format='Loop',submit_control='Generate sound',credits=1)
    def test_exact_plan_and_mutations(self):
        self.assertEqual(choice(json.dumps(self.row),self.obs,self.request),self.row)
        for k,v in [('credits',2),('credits',True),('description','other'),('format','One-shot'),('submit_control','Buy credits'),('description_control','Request reference')]:
            with self.subTest(k=k,v=v),self.assertRaises(ValueError):choice(json.dumps(self.row|{k:v}),self.obs,self.request)
        with self.assertRaises(ValueError):choice(json.dumps(self.row|{'url':'https://unapproved.invalid'}),self.obs,self.request)
        with self.assertRaises(ValueError):strict_json('{"credits":1,"credits":2}')
    def test_unobserved_control_is_not_actionable(self):
        obs=self.obs|{'labels':['Sound description','Type','Request reference']}
        with self.assertRaises(ValueError):choice(json.dumps(self.row),obs,self.request)
    def test_observation_bound_schema_distinguishes_controls_from_values(self):
        from owned_audio_browser_workflow import schema_for_prompt,prompt_for
        observed=self.obs|{'snapshot':'- textbox "Sound description"\n- combobox "Type":\n  - option "One-shot" [selected]\n  - option "Loop"\n- textbox "Request reference"\n- button "Generate sound"'}
        rules=json.loads(schema_for_prompt(prompt_for(observed,self.request)))['properties']
        self.assertEqual(rules['format_control']['enum'],['Type'])
        self.assertEqual(rules['format']['enum'],['One-shot','Loop'])
        self.assertEqual(rules['description_control']['enum'],['Sound description','Request reference'])
        with self.assertRaises(ValueError):schema_for_prompt(prompt_for(observed|{'options':['Unknown']},self.request))
