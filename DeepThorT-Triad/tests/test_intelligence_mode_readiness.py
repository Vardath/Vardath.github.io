import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from deepthort_local.intelligence_mode_readiness import ensure
from deepthort_local.intelligence_mode_receipts import receipt_path,load

class IndependentReadinessTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.mode='--vector-search'
        self.identity={'mode':self.mode,'dependency_identity':'a'*64}
        self.observe=Mock(side_effect=lambda root,mode:dict(self.identity))
        self.fixture=Mock(return_value={'mode':self.mode,'status':'passed','fixture_only':True})
    def ensure(self,**kw):
        return ensure(self.root,self.mode,observe_identity=self.observe,fixture=self.fixture,**kw)
    def test_first_use_then_reuse(self):
        self.assertEqual(self.ensure()['evidence'],'new_verified_fixture')
        self.assertEqual(self.observe.call_count,2)
        self.assertEqual(self.ensure()['evidence'],'reused_verified_fixture')
        self.fixture.assert_called_once_with(self.mode)
        self.assertEqual(self.observe.call_count,3)
    def test_changed_identity_requires_native_refresh(self):
        self.ensure()
        self.identity['dependency_identity']='b'*64
        self.assertEqual(self.ensure()['evidence'],'new_verified_fixture')
        self.assertEqual(self.fixture.call_count,2)
    def test_failure_invalidates_only_selected_record(self):
        self.ensure()
        other=receipt_path(self.root,'--unit-conversion')
        other.write_bytes(b'unrelated')
        self.fixture.side_effect=RuntimeError('native failed')
        with self.assertRaisesRegex(RuntimeError,'native failed'):self.ensure(force=True)
        self.assertIsNone(load(self.root,self.mode))
        self.assertEqual(other.read_bytes(),b'unrelated')
    def test_changed_during_probe_cannot_publish(self):
        self.fixture.side_effect=lambda mode:(self.identity.update(dependency_identity='b'*64)
                                               or {'mode':mode,'status':'passed','fixture_only':True})
        with self.assertRaisesRegex(ValueError,'identity changed'):self.ensure()
        self.assertIsNone(load(self.root,self.mode))
    def test_missing_metadata_never_reuses_receipt(self):
        self.ensure()
        self.observe.side_effect=ValueError('missing dependency')
        with self.assertRaisesRegex(ValueError,'missing dependency'):self.ensure()
        self.fixture.assert_called_once_with(self.mode)

    def test_fallback_invocation_uses_same_private_process(self):
        from unittest.mock import patch
        from deepthort_local.intelligence_runtime import invoke
        from deepthort_local.triad_profiles import runtime_path
        exe=runtime_path(self.root)
        exe.parent.mkdir(parents=True,exist_ok=True)
        exe.write_bytes(b'test')
        run=Mock(return_value=Mock(stdout='{"rows":[]}'))
        with patch('deepthort_local.intelligence_plugins.installed',return_value=False):
            self.assertEqual(invoke(self.mode,{},root=self.root,run=run),{'rows':[]})
            self.assertEqual(run.call_args.args[0][-2:],['--independent-mode',self.mode])
            with self.assertRaisesRegex(ValueError,'Unknown intelligence operation'):
                invoke('--unknown-mode',{},root=self.root,run=run)
        with patch('deepthort_local.intelligence_plugins.installed',return_value=True):
            invoke(self.mode,{},root=self.root,run=run)
            self.assertEqual(run.call_args.args[0][-2:], ['--aggregate-mode',self.mode])
    def test_installation_guard_released_on_error(self):
        from deepthort_local.intelligence_mode_readiness import installation_guard
        with self.assertRaisesRegex(RuntimeError,'probe failed'):
            with installation_guard(self.root):
                with self.assertRaisesRegex(RuntimeError,'busy'):
                    with installation_guard(self.root):pass
                raise RuntimeError('probe failed')
        with installation_guard(self.root):pass

    def test_guard_never_reads_or_writes_lock_file(self):
        from deepthort_local.intelligence_mode_readiness import installation_guard
        path=self.root/'runtime'/'intelligence-operation.lock'
        with installation_guard(self.root):
            self.assertEqual(path.stat().st_size,0)
        path.write_bytes(b'existing lock contents')
        with installation_guard(self.root):
            self.assertEqual(path.stat().st_size,len(b'existing lock contents'))
        self.assertEqual(path.read_bytes(),b'existing lock contents')


    def test_intelligence_reinstall_invalidates_scoped_receipts_before_pip(self):
        from unittest.mock import patch
        from deepthort_local.intelligence_plugins import install
        from deepthort_local.triad_profiles import runtime_path
        exe=runtime_path(self.root)
        exe.parent.mkdir(parents=True,exist_ok=True)
        exe.touch()
        self.ensure()
        marker=self.root/'runtime/intelligence-verified.json'
        marker.write_text('old')
        def fail(*args,**kwargs):
            self.assertFalse(marker.exists())
            self.assertIsNone(load(self.root,self.mode))
            raise OSError('pip failed')
        with patch('deepthort_local.triad_job.verify_root_cap'):
            with self.assertRaisesRegex(OSError,'pip failed'):install(self.root,run=fail)
        self.assertIsNone(load(self.root,self.mode))


    def test_shared_readers_exclude_installer_without_serializing(self):
        from deepthort_local.intelligence_mode_readiness import runtime_read_guard,installation_guard,mode_refresh_guard
        with runtime_read_guard(self.root):
            with runtime_read_guard(self.root):
                with self.assertRaisesRegex(RuntimeError,'busy'):
                    with installation_guard(self.root):pass
                with mode_refresh_guard(self.root,self.mode):
                    with mode_refresh_guard(self.root,'--unit-conversion'):pass
        with installation_guard(self.root):
            with self.assertRaisesRegex(RuntimeError,'busy'):
                with runtime_read_guard(self.root):pass
        with runtime_read_guard(self.root):pass

    def test_real_host_route_blocks_before_launch_when_installing(self):
        from unittest.mock import patch
        from deepthort_local.intelligence_runtime import invoke
        from deepthort_local.intelligence_mode_readiness import installation_guard
        with patch('deepthort_local.triad_job.verify_root_cap'),patch('deepthort_local.intelligence_runtime.subprocess.run') as run:
            with installation_guard(self.root):
                with self.assertRaisesRegex(ValueError,'busy'):
                    invoke(self.mode,{},root=self.root)
            run.assert_not_called()

    def test_aggregate_child_rechecks_readiness_and_allows_shared_lease(self):
        from unittest.mock import patch
        import sys
        import intelligence_library_probe as probe
        from deepthort_local.intelligence_mode_readiness import runtime_read_guard,installation_guard
        for ready in (True,False):
            with (patch.object(probe,'ROOT',self.root),
                  patch.object(sys,'argv',['probe','--aggregate-mode',self.mode]),
                  patch('deepthort_local.triad_job.verify_root_cap'),
                  patch('deepthort_local.intelligence_plugins.installed',return_value=ready),
                  patch('deepthort_local.intelligence_mode_readiness.ensure') as ensure,
                  patch.object(probe,'dispatch') as dispatch):
                with runtime_read_guard(self.root):probe.main()
                dispatch.assert_called_once_with([self.mode])
                if ready:ensure.assert_not_called()
                else:ensure.assert_called_once_with(self.root,self.mode)
