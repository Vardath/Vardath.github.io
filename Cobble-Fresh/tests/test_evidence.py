from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cobble.evidence import Receipt, gate_report, verify_receipt


class Evidence(unittest.TestCase):
    def test_local_format_and_model_opinion_cannot_claim_native_windows(self):
        with TemporaryDirectory() as name:
            folder=Path(name)
            path=folder/'artifact.bin'
            path.write_bytes(b'portable artifact test')
            digest=sha256(path.read_bytes()).hexdigest()
            received=[
               Receipt('native_windows_gui_launch','trusted_local_test_harness','linux',True,path.name,digest),
               Receipt('fresh_windows_install','model_verdict','windows-native',True,path.name,digest),
            ]
            self.assertTrue(all(not verify_receipt(folder,r) for r in received))
            result=gate_report(folder,received)
            self.assertFalse(result['windows_release_verified'])
            self.assertIn('fresh_windows_install',result['open_gates']['windows_release']['missing_evidence'])
            self.assertIn('end_to_end_acceptance',result['open_gates']['windows_release']['missing_gates'])

    def test_real_receipt_hash_and_allowed_path_reopened(self):
        with TemporaryDirectory() as name:
            root=Path(name)
            raw=b'safe source check transcript'
            (root/'good.txt').write_bytes(raw)
            digest=sha256(raw).hexdigest()
            a=Receipt('actual_run_test_receipts','trusted_local_test_harness','linux',True,'good.txt',digest)
            self.assertTrue(verify_receipt(root,a))
            b=Receipt('actual_run_test_receipts','trusted_local_test_harness','linux',True,'../good.txt',digest)
            self.assertFalse(verify_receipt(root,b))
            (root/'good.txt').write_bytes(b'a different test')
            self.assertFalse(verify_receipt(root,a))

    def test_windows_acceptance_requires_each_full_scenario_on_the_exact_install(self):
        import json

        with TemporaryDirectory() as name:
            root=Path(name)
            brief='a'*64
            app='b'*64

            def receipt(scenario, *, kind='full_scenario', app_digest=app,
                        actor='trusted_local_test_harness', system='windows-native'):
                path=root/f'{scenario}-{kind}-{app_digest[0]}.json'
                raw=json.dumps(dict(scenario=scenario,passed=True,scope=kind,
                                    original_brief_sha256=brief,app_archive_sha256=app_digest)).encode()
                path.write_bytes(raw)
                return Receipt(f'windows_scenario_{scenario}',actor,system,True,
                               path.name,sha256(raw).hexdigest())

            exact=[receipt(letter) for letter in 'ABCDEFGHIJKLMN']
            sample=receipt('O',kind='scoped_fixture')
            wrong_app=receipt('O',app_digest='c'*64)
            aggregate=Receipt('required_windows_scenario_receipts',sample.actor,sample.system,
                              True,sample.path,sample.expected_sha256)

            def report(items):
                return gate_report(root,items,original_brief_sha256=brief,app_archive_sha256=app)

            for invalid in (sample,wrong_app,aggregate,exact[0],
                            receipt('O',actor='model_verdict'),
                            receipt('O',system='linux')):
                partial=report([*exact,invalid])
                self.assertEqual(partial['missing_windows_scenarios'],('O',))
                self.assertIn(aggregate.key,partial['open_gates']['end_to_end_acceptance']['missing_evidence'])
            full=report([*exact,receipt('O')])
            self.assertEqual(full['missing_windows_scenarios'],())
            self.assertNotIn(aggregate.key,full['open_gates']['end_to_end_acceptance']['missing_evidence'])
            self.assertFalse(full['windows_release_verified'], 'Scenario proofs do not replace the other gates')
            self.assertEqual(len(gate_report(root,exact)['missing_windows_scenarios']),15)
