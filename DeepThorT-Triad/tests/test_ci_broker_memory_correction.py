"""Verifier mechanics only; real inference runs on the hosted Windows broker."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from ci_native_conversation_correction import exercise
from deepthort_local.triad_profiles import MEMORY_PROFILE
from tests.test_ci_broker_memory_evidence import health


class CorrectionProofTests(unittest.TestCase):
    def run_case(self,mode):
        status=health();status['backend']='native-openvino-ir-cpu';status['memory_model']['revision']=MEMORY_PROFILE[2]
        class Client:
            def chat_as(inner,role,session,prompt,*,max_tokens):
                self.assertEqual(role,'memory')
                self.assertTrue(session.startswith('observer-'))
                row=status['memory_model']['instances'][0]
                if mode!='no_generation':row['attempted']+=1;row['completed']+=1
                if mode=='changed_worker':row['pid']=111;status['memory_model']['pid']=111
                candidates=json.loads(prompt.split('CANDIDATES: ',1)[1]);self.assertEqual(len(candidates),1)
                return json.dumps({'keep':['C1' if mode=='wrong_id' else candidates[0]['id']],'reason':'Fixture only'})
        with tempfile.TemporaryDirectory() as td:
            return exercise(Path(td),Client(),lambda:copy.deepcopy(status),pid=status['pid'])

    def test_valid_host_contract_binds_native_counter_and_scope(self):
        result=self.run_case('correct')
        self.assertTrue(result['explicit_correction_verified'])
        self.assertTrue(result['original_history_preserved'])
        self.assertTrue(result['unrelated_no_native_call_verified'])
        self.assertEqual(result['completed_generations'],1)
        self.assertFalse(result['whole_release_verified'])

    def test_invalid_receipts_fail(self):
        for mode in ('no_generation','changed_worker','wrong_id'):
            with self.subTest(mode=mode),self.assertRaises(ValueError):self.run_case(mode)
