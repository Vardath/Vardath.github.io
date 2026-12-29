import json
import tempfile
import unittest
from pathlib import Path
from download_model import read_smoke_result
from deepthort_local.triad_profiles import PROFILES,model_path,smoke_verified,RUNTIME_VERSION

class InstallQualityTests(unittest.TestCase):
    def test_verified_generation_not_confused_with_quality(self):
        with tempfile.TemporaryDirectory() as tmp:
            log=Path(tmp)/'probe.log'
            result={'role':'janus','native_generation':'passed','exact_arithmetic_reply':'failed'}
            log.write_text('Synthetic reply: explanation\nTRIAD_SMOKE_RESULT '+json.dumps(result))
            self.assertEqual(read_smoke_result(log,'janus'),result)
            with self.assertRaises(RuntimeError):read_smoke_result(log,'sentinel')
            log.write_text('no valid receipt')
            with self.assertRaises(RuntimeError):read_smoke_result(log,'janus')
    def test_receipt_matches_pinned_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=model_path('janus',tmp);p.mkdir(parents=True)
            receipt={'role':'janus','native_generation':'passed','exact_arithmetic_reply':'failed',
                'repo':PROFILES['janus'][1],'revision':PROFILES['janus'][2],'runtime':RUNTIME_VERSION}
            dest=p/'native-smoke.json'
            dest.write_text(json.dumps(receipt))
            self.assertTrue(smoke_verified('janus',tmp))
            receipt['revision']='wrong'
            dest.write_text(json.dumps(receipt))
            self.assertFalse(smoke_verified('janus',tmp))


class ModelSmokeLeaseTests(unittest.TestCase):
    def test_smoke_holds_lease_through_cleanup_and_publication(self):
        from contextlib import contextmanager
        from unittest.mock import patch
        from types import SimpleNamespace
        import download_model as installer
        from deepthort_local import triad_job,triad_profiles
        from deepthort_local.intelligence_mode_readiness import installation_guard,runtime_read_guard
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            exe=triad_profiles.runtime_path(root)
            exe.parent.mkdir(parents=True)
            exe.touch()
            (root/'runtime/openvino-verified.json').write_text(json.dumps({'version':RUNTIME_VERSION,'installation_generation':'a'*32}))
            base=triad_profiles.model_path('memory',root)
            receipt=base/'native-smoke.json'
            manifest={'repo':triad_profiles.MEMORY_PROFILE[1],'revision':triad_profiles.MEMORY_PROFILE[2],'files':{}}
            events=[]
            def check(phase):
                with self.assertRaisesRegex(RuntimeError,'busy'):
                    with installation_guard(root):pass
                with runtime_read_guard(root):pass
                events.append(phase)
            @contextmanager
            def child(*args,**kwargs):
                check('launch')
                self.assertFalse(receipt.exists())
                alive=lambda:False
                alive.code=lambda:0
                try:yield 42,alive
                finally:check('cleanup')
            def read(*args):
                check('read')
                return {'role':'memory','native_generation':'passed','exact_arithmetic_reply':'passed'}
            original=installer.atomic_json
            def publish(path,data):
                check('publish' if path==receipt else 'manifest')
                original(path,data)
            with (patch.object(installer,'ROOT',root),
                  patch.object(installer.sys,'argv',['installer','--role','memory']),
                  patch.object(triad_job,'verify_root_cap'),patch.object(installer,'prepare_runtime_for_models',return_value='reused'),
                  patch.object(installer,'DiskGate'),patch.object(installer,'manifest',return_value=manifest),
                  patch.object(installer.shutil,'disk_usage',return_value=SimpleNamespace(free=10**10)),
                  patch.object(installer,'model_path',return_value=base),
                  patch.object(triad_job,'child_server',child),
                  patch.object(installer,'read_smoke_result',side_effect=read),
                  patch.object(installer,'atomic_json',side_effect=publish)):
                installer.main()
            self.assertEqual(events,['manifest','launch','cleanup','read','publish'])
            self.assertEqual(json.loads(receipt.read_text())['runtime'],RUNTIME_VERSION)
            self.assertEqual(json.loads(receipt.read_text())['runtime_installation_generation'],'a'*32)
            self.assertEqual(triad_profiles.smoke_generation_status('memory',root),'current')
            with installation_guard(root):pass

    def test_smoke_contention_prevents_receipt_publication_and_launch(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        import download_model as installer
        from deepthort_local import triad_job,triad_profiles
        from deepthort_local.intelligence_mode_readiness import installation_guard
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            base=triad_profiles.model_path('memory',root)
            manifest={'repo':'fixture','revision':'fixture','files':{}}
            with (patch.object(installer,'ROOT',root),
                  patch.object(installer.sys,'argv',['installer','--role','memory']),
                  patch.object(triad_job,'verify_root_cap'),patch.object(installer,'prepare_runtime_for_models',return_value='reused'),
                  patch.object(installer,'DiskGate'),patch.object(installer,'manifest',return_value=manifest),
                  patch.object(installer.shutil,'disk_usage',return_value=SimpleNamespace(free=10**10)),
                  patch.object(installer,'model_path',return_value=base),
                  patch.object(triad_job,'child_server') as child,patch.object(installer,'atomic_json') as publish):
                with installation_guard(root):
                    with self.assertRaisesRegex(RuntimeError,'busy'):installer.main()
                child.assert_not_called()
                publish.assert_not_called()


    def test_runtime_generation_classifies_historical_without_blocking_checkpoint(self):
        from deepthort_local import triad_profiles as profiles
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            exe=profiles.runtime_path(root)
            exe.parent.mkdir(parents=True);exe.touch()
            marker=root/'runtime/openvino-verified.json'
            marker.write_text(json.dumps({'version':RUNTIME_VERSION,'installation_generation':'a'*32}))
            base=model_path('janus',root);base.mkdir(parents=True)
            receipt=base/'native-smoke.json'
            record={'role':'janus','repo':PROFILES['janus'][1],'revision':PROFILES['janus'][2],
                    'runtime':RUNTIME_VERSION,'native_generation':'passed','exact_arithmetic_reply':'failed'}
            def write():receipt.write_text(json.dumps(record))
            write()
            self.assertEqual(profiles.smoke_generation_status('janus',root),'legacy_unbound')
            self.assertTrue(smoke_verified('janus',root))
            record['runtime_installation_generation']='a'*32;write()
            self.assertEqual(profiles.smoke_generation_status('janus',root),'current')
            marker.write_text(json.dumps({'version':RUNTIME_VERSION,'installation_generation':'b'*32}))
            self.assertEqual(profiles.smoke_generation_status('janus',root),'historical')
            self.assertTrue(smoke_verified('janus',root))
            record['runtime_installation_generation']='invalid';write()
            self.assertEqual(profiles.smoke_generation_status('janus',root),'unverified')
            record['runtime_installation_generation']='a'*32;write()
            marker.write_text(json.dumps({'version':RUNTIME_VERSION}))
            self.assertEqual(profiles.smoke_generation_status('janus',root),'runtime_unbound')
            exe.unlink()
            self.assertEqual(profiles.smoke_generation_status('janus',root),'runtime_unverified')
