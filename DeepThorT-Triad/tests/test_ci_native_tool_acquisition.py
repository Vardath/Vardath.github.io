import json
import unittest
from ci_native_tool_acquisition import ARGS,INPUT,OUTPUT,HELP,CS,digest,verify_result
from deepthort_local.triad_profiles import ALL_PROFILES

class NativeUnfamiliarToolProofTests(unittest.TestCase):
    def valid(self):
        return {'role':'implementation','revision':ALL_PROFILES['implementation'][2],'pid':1,
            'native_calls':[{'answer':json.dumps({'title':'Motif converter','purpose':'Convert motif file',
                'args':ARGS,'artifact':'crystal.txt'}),'generation':{'budget_observed':True}}],
            'approval_gates_verified':True,'recipe_reopened_verified':True,'no_pending_replay':True,
            'independent_behavior_verified':True,'input_unchanged':True,'actual_external_account_used':False,
            'whole_release_verified':False,'input_sha256':digest(INPUT),'artifact_sha256':digest(OUTPUT),
            'compiled_source_sha256':digest(CS.encode()),'artifact_bytes':len(OUTPUT),'help_excerpt':HELP,
            'receipt_status':'artifact_produced'}
    def test_exact_proof_requires_approval_no_replay_and_verified_content(self):
        r=self.valid();self.assertTrue(verify_result(r))
        for key in ('approval_gates_verified','recipe_reopened_verified','no_pending_replay','independent_behavior_verified','input_unchanged'):
            with self.subTest(key=key),self.assertRaises(ValueError):verify_result(dict(r,**{key:False}))
        with self.assertRaises(ValueError):verify_result(dict(r,artifact_sha256='0'*64))
        with self.assertRaises(ValueError):verify_result(dict(r,actual_external_account_used=True))
    def test_native_recipe_flags_and_whole_path_placeholders_checked(self):
        r=self.valid()
        recipe=json.loads(r['native_calls'][0]['answer']);recipe['args'][1]='{{input}}/motifs.txt'
        r['native_calls'][0]['answer']=json.dumps(recipe)
        with self.assertRaisesRegex(ValueError,'documented command'):verify_result(r)
