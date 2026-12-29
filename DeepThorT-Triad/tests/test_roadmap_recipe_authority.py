import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch
from deepthort_local.roadmap_recipe_authority import template,catalog,activate
from deepthort_local.roadmap_runs import RoadmapRuns
from deepthort_local.tool_workflows import ToolWorkflows,freeze
from deepthort_local.workflow_design import source_binding
from deepthort_local.janus_engine import JanusStore
from tests.test_tool_workflows_v61 import Recipes

class KnownRecipes(Recipes):
    def recipes(self,project):return [self._recipe_row(1,project)]
    def script_needs_review(self,ident,project):return False

class RoadmapRecipeAuthorityTests(unittest.TestCase):
    def test_approved_catalog_durable_and_required_tool_dispatch(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder).resolve();recipes=KnownRecipes(root)
            source=dict(id=4,mode='draft_plan',chat_id='chat',project=str(root),prompt='Build a game')
            task={'id':'task','after':0,'goal':'Generate required data','output':'out1.json'}
            mixed={'sha':'b'*64,'tasks':[task]}
            review=dict(request_id=4,project=str(root),chat_id='chat',manifest_sha256='a'*64,
                        mixed_sha=mixed['sha'],schedule=[])
            review['recipe_authority']=catalog(recipes,review,mixed)
            self.assertEqual(len(review['recipe_authority']),1)
            store=RoadmapRuns(root/'runs.sqlite');store.approve(review)
            run=RoadmapRuns(store.path).get(4)
            self.assertEqual(json.loads(run['recipe_authority']),review['recipe_authority'])
            janus=JanusStore(root/'janus.sqlite');workflows=ToolWorkflows(janus)
            draft=Mock();conv=Mock()
            proposal={'missing':[],'stages':[{'recipe_id':1,'input':''}]}
            m=freeze(recipes,root,proposal['stages'],continuation=True)
            m.update(specification=source_binding(source),mixed_task=task)
            draft.get.return_value={'state':'review','binding':json.dumps(source_binding(source)),
                                    'proposal':json.dumps(proposal),'manifest':json.dumps(m)}
            draft.mixed.return_value=task;draft.recovery.return_value=None
            conv.get.return_value={'state':'responded'}
            link={'request_id':4,'manifest_sha256':run['manifest_sha256'],'project':str(root),'after':0}
            args=(recipes,workflows,draft,conv,Mock(),Mock(),Mock(),run,mixed,task,source,8)
            with patch('deepthort_local.roadmap_recipe_authority.current_source',return_value=True), \
                 patch('deepthort_local.roadmap_recipe_authority.make_binding',return_value=link), \
                 patch('deepthort_local.roadmap_recipe_authority.boundary_open',return_value=True):
                self.assertIsNone(activate(*args,enabled=False))
                self.assertEqual(workflows.list(),[])
                ident=activate(*args,enabled=True)
                self.assertIsInstance(ident,int)
                self.assertIsNone(activate(*args,enabled=True))
                self.assertEqual(len(workflows.list()),1)
                self.assertEqual(janus.actions(),[])
                self.assertEqual(json.loads(workflows.get(ident)['manifest'])['roadmap'],link)

    def test_changed_recipe_is_not_covered_by_old_consent(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder).resolve();recipes=KnownRecipes(root)
            row=recipes._recipe_row(1,root);old=template(recipes,root,row)
            row['args_json']=json.dumps(['--other','{{output}}'])
            self.assertNotEqual(template(recipes,root,row),old)
            (root/'out1.json').write_text('{}')
            with self.assertRaises(ValueError):template(recipes,root,row)

if __name__=='__main__':unittest.main()
