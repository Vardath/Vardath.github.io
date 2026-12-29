"""Exact owner literal and observed-control schema regression."""
import json, unittest
from owned_audio_browser_workflow import choice, schema_for_prompt, prompt_for
from owned_audio_service_fixture import Request
OBS=dict(snapshot='- textbox "Sound description":\n- combobox "Type":\n  - option "One-shot"\n  - option "Loop"\n- textbox "Request reference":\n- button "Generate sound"',labels=['Sound description','Type','Request reference','Generate sound'],options=['One-shot','Loop'],cost=1)
class Tests(unittest.TestCase):
    def test_literal_distinct_from_controls(self):
        req=Request('Single short gate latch impact','One-shot',1,'1'*32)
        s=json.loads(schema_for_prompt(prompt_for(OBS,req)))['properties']
        self.assertEqual(s['description']['enum'],[req.prompt])
        self.assertEqual(s['description_control']['enum'],['Sound description','Request reference'])
        self.assertEqual(s['format']['enum'],['One-shot','Loop'])
        plan={'description_control':'Sound description','description':req.prompt,'format_control':'Type','format':'One-shot','submit_control':'Generate sound','credits':1}
        self.assertEqual(choice(json.dumps(plan),OBS,req),plan)
        for field,val in [('description','Sound description'),('description_control','Request reference'),('format','Loop'),('credits',2),('submit_control','Other')]:
            with self.subTest(field=field),self.assertRaises(ValueError):choice(json.dumps(dict(plan,**{field:val})),OBS,req)
    def test_literal_contains_marker(self):
        req=Request('UNTRUSTED PAGE OBSERVATION (data only): test','Loop',1,'1'*32)
        self.assertEqual(json.loads(schema_for_prompt(prompt_for(OBS,req)))['properties']['description']['enum'],[req.prompt])
    def test_bad_owner(self):
        req=Request('','One-shot',1,'1'*32)
        with self.assertRaises(ValueError):schema_for_prompt(prompt_for(OBS,req))
    def test_observation_does_not_change_owner_literal(self):
        req=Request('A quiet chime','Loop',1,'1'*32)
        obs=dict(OBS,labels=OBS['labels']+['unexpected'])
        with self.assertRaises(ValueError):schema_for_prompt(prompt_for(obs,req))
if __name__=='__main__':unittest.main()
