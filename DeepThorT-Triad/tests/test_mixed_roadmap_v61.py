import tempfile
import unittest
from pathlib import Path
from deepthort_local.mixed_roadmap import parse_tasks,MixedRoadmaps,pending_task,require_output
from deepthort_local.artifact_types import artifact_type
import json

class Workflows:
    def roadmap_members(self,request_id):return []

class MixedRoadmapTests(unittest.TestCase):
    def test_artifact_boundary_and_no_source_collision(self):
        with tempfile.TemporaryDirectory() as t:
            plan={'project':t,'schedule':[{'steps':[{'path':'main.py'}]}]}
            task={'after':1,'goal':'Render required texture','output':'texture.png'}
            self.assertEqual(parse_tasks(json.dumps({'artifacts':[task]}),plan,2),[dict(task,section=2,artifact_type=artifact_type('texture.png'))])
            for change in ({'after':2},{'output':'main.py'},{'output':'ui.py'},{'output':'../bad.png'},
                           {'output':r'D:\Source\texture.png'}):
                with self.assertRaises(ValueError):
                    parse_tasks(json.dumps({'artifacts':[dict(task,**change)]}),plan,2)
    def test_rejects_concatenated_objects_and_partial_answers(self):
        with tempfile.TemporaryDirectory() as t:
            plan={'project':t,'schedule':[]}
            for reply in ('{"artifacts":[]}\n{"artifacts":[]}', '{"artifacts":[', '{"artifacts":[],"artifacts":[]}'):
                with self.subTest(reply=reply), self.assertRaisesRegex(ValueError,'one complete JSON'):
                    parse_tasks(reply,plan,1)
            self.assertEqual(parse_tasks('```json\n{"artifacts":[]}\n```',plan,1),[])

    def test_reconciliation_never_drops_native_collisions_or_extra_checks(self):
        with tempfile.TemporaryDirectory() as t:
            p={'project':t,'schedule':[{'steps':[{'path':'ui.py'},{'path':'native.png'}]}]}
            choices=({'output':'native.png'},{'output':'ui.py','imports':['Godot']},
                     {'output':'../ui.py'},{'output':r'D:\Reference\ui.py'})
            for change in choices:
                covered=[]
                task={'after':0,'output':'ui.py','goal':'Render the skin',**change}
                with self.subTest(change=change),self.assertRaises(ValueError):
                    parse_tasks(json.dumps({'artifacts':[task]}),p,1,covered_sources=covered)
                self.assertFalse(covered)

    def test_tool_support_is_not_a_prerequisite(self):
        with tempfile.TemporaryDirectory() as t:
            p={'project':t,'schedule':[{'steps':[{'path':'main.py'}]}]}
            old={'after':0,'goal':'Godot','output':'src/game_logic/glb_package.zip'}
            exact='Support installed tools including Godot. Produce complete software and game projects.'
            for task in (old,{**old,'goal':'Generate a Godot asset pack','source_quote':exact}):
                with self.assertRaisesRegex(ValueError,'cannot block first source work'):
                    parse_tasks(json.dumps({'artifacts':[task]}),p,15,exact=exact)
            exact='Create the seed bundle before writing source code.'
            legitimate={'after':0,'goal':'Create the seed bundle','output':'seed.zip','source_quote':exact}
            result,=parse_tasks(json.dumps({'artifacts':[legitimate]}),p,15,exact=exact)
            self.assertEqual(result['source_quote'],exact)

    def test_durable_obligation_and_gate(self):
        with tempfile.TemporaryDirectory() as t:
            s=MixedRoadmaps(Path(t)/'mixed.sqlite')
            task={'id':'task','after':1,'goal':'Render texture','output':'texture.png','sections':[2]}
            body={'request_id':4,'code_sha':'a'*64,'tasks':[task]}
            sha=s.save(body)
            plan=MixedRoadmaps(s.path).get(4,'a'*64)
            self.assertEqual(plan['sha'],sha)
            self.assertIsNone(pending_task(plan,Workflows(),1))
            self.assertEqual(pending_task(plan,Workflows(),2),task)
            s.bind_request('task',7)
            self.assertEqual(MixedRoadmaps(s.path).request_for('task'),7)
            with self.assertRaises(ValueError):s.save(dict(body,tasks=[]))
            with self.assertRaises(ValueError):require_output(task,{'stages':[{'output':'wrong.png'}]})
            self.assertTrue(require_output(task,{'stages':[{'output':'texture.png'}]}))
if __name__=='__main__':unittest.main()
