import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from ci_native_gemma_midi import CHAT_BRIEF, hosted_paths, persisted_chat_probe


class HostedGemmaGuardTests(unittest.TestCase):
    def test_exact_build_in_disposable_host_only(self):
        with TemporaryDirectory() as temp, TemporaryDirectory() as exterior:
            work=Path(temp)
            build=work/'Build-receipt.json'
            proof=work/'Gemma-proof.json'
            build.write_text(json.dumps({'source_commit':'a'*40,'setup_sha256':'b'*64}),encoding='utf-8')
            env={'GITHUB_ACTIONS':'true','RUNNER_TEMP':temp,'GITHUB_SHA':'a'*40}
            record,b,p=hosted_paths(work,build,proof,env=env,platform='win32')
            self.assertEqual((record['source_commit'],b,p),('a'*40,build.resolve(),proof.resolve()))
            with self.assertRaises(RuntimeError):
                hosted_paths(work,build,proof,env=env,platform='linux')
            with self.assertRaises(ValueError):
                hosted_paths(exterior,build,proof,env=env,platform='win32')
            with self.assertRaises(ValueError):
                hosted_paths(work,build,Path(exterior)/'outside.json',env=env,platform='win32')
            with self.assertRaises(ValueError):
                hosted_paths(work,build,proof,env=dict(env,GITHUB_SHA='c'*40),platform='win32')
            proof.touch()
            with self.assertRaises(ValueError):
                hosted_paths(work,build,proof,env=env,platform='win32')


class PersistedChatMidiProbeTests(unittest.TestCase):
    def test_new_harness_checks_original_scope_and_leaves_other_chat_pending(self):
        from ci_gemma_midi_evidence import EXPECTED, REVISION
        from deepthort_local.agent_contract import validate_creative_assignment
        from deepthort_local.creative_core import digest, request_packet
        with TemporaryDirectory() as temp:
            root=Path(temp)
            def compose(**call):
                # Synthetic fixture to exercise the harness shape, not real attestation.
                self.assertEqual((call['requester'],call['brief']),('user',CHAT_BRIEF))
                self.assertFalse(call['cancelled']())
                packet=request_packet('user',call['scope'],call['brief'])
                folder=root/'state'/'creative-tasks'/'fixture'
                folder.mkdir(parents=True)
                (folder/'score.mid').write_bytes(EXPECTED)
                receipt=dict(status='artifact_created',requester='user',scope=call['scope'],
                    assigned_role='multimedia',assignment_sha256=validate_creative_assignment(packet),
                    brief_sha256=digest(CHAT_BRIEF.encode()),revision=REVISION,pid=123,
                    kind='midi',artifact='score.mid',sha256=digest(EXPECTED),notes=4,bpm=100,
                    native_inference_verified=True,project_publication_authorized=False)
                (folder/'request.json').write_text(json.dumps(packet),'utf-8')
                (folder/'receipt.json').write_text(json.dumps(receipt),'utf-8')
                return folder,receipt
            proof=persisted_chat_probe(root,root,compose)
            self.assertTrue(proof['through_conversation_store_verified'])
            self.assertTrue(proof['separate_chat_left_pending'])
            self.assertFalse(proof['whole_release_verified'])

    def test_actual_production_path_rejects_non_native_output_in_live_gate(self):
        from deepthort_local.creative_core import create_midi
        with TemporaryDirectory() as temp:
            root=Path(temp)
            def compose(**call):
                return create_midi(**call,root=root,
                    generate=lambda *args:(json.dumps({'bpm':100,'notes':[[p,480] for p in (60,62,64,65)]}),123))
            with self.assertRaisesRegex(ValueError,'native receipt invalid'):
                persisted_chat_probe(root,root,compose)


class NativeStageEvidenceTests(unittest.TestCase):
    def test_only_known_evidence_leaves_the_synthetic_runner(self):
        from ci_native_gemma_midi import native_stage_evidence
        with TemporaryDirectory() as temp:
            root=Path(temp)
            folder=root/'media-test';folder.mkdir()
            (folder/'request.json').write_text('private note',encoding='utf-8')
            (folder/'admitted.flag').touch()
            (folder/'failure.json').write_text('{"error_type":"OSError"}',encoding='utf-8')
            info=native_stage_evidence(root,{'detail':'[WinError 5] Access is denied: private.example'})
            self.assertEqual(info['windows_error'],5)
            self.assertEqual(info['reason_categories'],['access is denied'])
            self.assertTrue(info['files'][0]['admitted.flag'])
            self.assertFalse(info['files'][0]['native-result.json'])
            self.assertEqual(info['files'][0]['error_class'],'OSError')
            self.assertNotIn('private',json.dumps(info))


class NativeImageEvidenceTests(unittest.TestCase):
    def test_diagnostic_keeps_only_fixed_categories(self):
        from ci_native_gemma_midi import image_failure_evidence
        info=image_failure_evidence(RuntimeError('exit 0xC0000017; Gemma image stage: tensor ready; private path; allocation'))
        self.assertEqual(info['native_exit'],'C0000017')
        self.assertIn('tensor ready',info['categories'])
        self.assertIn('allocation',info['categories'])
        self.assertNotIn('private path',json.dumps(info))


    def test_image_gate_checks_reversed_model_labels_and_blank_before_proof(self):
        import hashlib
        from unittest.mock import patch
        from ci_native_gemma_midi import native_inscription_probe
        from deepthort_local.creative_profile import REVISION
        for mode in ('ok','wrong_order','blank_hallucination'):
            with self.subTest(mode=mode), TemporaryDirectory() as tmp:
                root=Path(tmp);calls=[]
                def observe(raw,hint,notify):
                    calls.append(hashlib.sha256(raw).hexdigest())
                    names=(['triangle','square'] if len(calls)==1 else
                           ['square','triangle'] if len(calls)==2 else [])
                    if len(calls)==2 and mode=='wrong_order':names.reverse()
                    if len(calls)==3 and mode=='blank_hallucination':names=['triangle']
                    return {'native_inference_verified':True,'worker_pid':123+len(calls),'revision':REVISION,
                            'image_sha256':calls[-1],'observations_verified':False,'translation_verified':False,
                            'observations':[{'candidates':[n],'box':[20+240*i,0,100,100]}
                                            for i,n in enumerate(names)]}
                proof=root/'Native-Gemma-inscription-proof.json'
                with patch('deepthort_local.gemma_inscription.observe',side_effect=observe):
                    if mode=='ok':
                        native_inscription_probe({'source_commit':'a'*40,'setup_sha256':'b'*64},
                                                  root/'main.json',lambda message:None)
                        result=json.loads(proof.read_text())
                        self.assertTrue(result['native_reversed_signs_verified'])
                        self.assertTrue(result['uniform_blank_guard_verified'])
                        self.assertEqual([result[k] for k in ('image_sha256','reversed_image_sha256','blank_image_sha256')],calls)
                        self.assertEqual(len(set(calls)),3)
                    else:
                        with self.assertRaises(RuntimeError):
                            native_inscription_probe({'source_commit':'a'*40,'setup_sha256':'b'*64},
                                                      root/'main.json',lambda message:None)
                        self.assertFalse(proof.exists())


class NativeGemmaProbeOrderTests(unittest.TestCase):
    def test_focused_image_first_and_default_full_order_both_require_both(self):
        from unittest.mock import patch
        from ci_native_gemma_midi import native
        for image_first,expected in ((False,['midi','image']),(True,['image','midi'])):
            with TemporaryDirectory() as tmp, patch('deepthort_local.triad_job.verify_root_cap'), patch('deepthort_local.creative_profile.installed',return_value=True):
                proof=Path(tmp)/'midi.json'
                called=[]
                def composer(progress):
                    called.append('midi')
                    return {}
                def image(record,path,progress):
                    called.append('image')
                with patch('ci_native_gemma_midi.installed_composer_probe',side_effect=composer), patch('ci_native_gemma_midi.native_inscription_probe',side_effect=image):
                    native({'source_commit':'a'*40,'setup_sha256':'b'*64},proof,lambda message:None,image_first=image_first)
                self.assertEqual(called,expected)
                self.assertTrue(proof.is_file())
