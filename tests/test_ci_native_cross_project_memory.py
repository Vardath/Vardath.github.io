"""Host-only evidence replay; actual native role runs on installed Windows."""
import copy,json,tempfile,unittest
from pathlib import Path
from ci_native_cross_project_memory import exercise
from deepthort_local.triad_profiles import MEMORY_PROFILE
from tests.test_ci_broker_memory_evidence import health
class CrossProjectProofTests(unittest.TestCase):
    def run_case(self,mode):
        status=health();status['backend']='native-openvino-ir-cpu';status['memory_model']['revision']=MEMORY_PROFILE[2]
        class Client:
            def chat_as(inner,role,session,prompt,*,max_tokens):
                self.assertEqual(role,'memory')
                candidates=json.loads(prompt.split('CANDIDATES: ',1)[1])
                self.assertEqual(len(candidates),1)
                row=status['memory_model']['instances'][0]
                if mode!='no_generation':row['attempted']+=1;row['completed']+=1
                if mode=='changed_worker':row['pid']=111;status['memory_model']['pid']=111
                return json.dumps({'keep':[] if mode=='wrong_id' else [candidates[0]['id']],'reason':'Owned replay'})
        with tempfile.TemporaryDirectory() as folder:
            return exercise(Path(folder),Client(),lambda:copy.deepcopy(status),pid=status['pid'])
    def test_exact_cross_scope_proof(self):
        r=self.run_case('correct')
        self.assertTrue(r['advisory_not_requirement'])
        self.assertTrue(r['ordinary_chat_excluded'])
        self.assertTrue(r['stale_source_rejected'])
        self.assertEqual(r['completed_generations'],1)
        self.assertFalse(r['whole_release_verified'])
    def test_wrong_or_unobserved_selection_rejected(self):
        for mode in ('no_generation','changed_worker','wrong_id'):
            with self.subTest(mode=mode),self.assertRaises(ValueError):self.run_case(mode)
