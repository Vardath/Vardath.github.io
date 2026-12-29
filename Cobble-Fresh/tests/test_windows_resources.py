import ctypes
import sys
import unittest
from cobble.windows_resources import BasicLimits, CpuRate, ExtendedLimits, ResourcePolicy, cap_current_windows_process

class WindowsResources(unittest.TestCase):
    def test_policy_applies_aggregate_rates_not_per_worker(self):
        physical=40*1024**3
        cpu,commit=ResourcePolicy().limits(physical)
        self.assertEqual(cpu,4000)
        self.assertEqual(commit,36*1024**3)
        self.assertEqual(ctypes.sizeof(CpuRate),8)
        if ctypes.sizeof(ctypes.c_size_t)==8:
            self.assertEqual(ctypes.sizeof(BasicLimits),64)
            self.assertEqual(ctypes.sizeof(ExtendedLimits),144)
        for policy in (ResourcePolicy(0), ResourcePolicy(101), ResourcePolicy(commit_percent=0)):
            with self.assertRaises(ValueError):
                policy.limits(physical)

    @unittest.skipIf(sys.platform=='win32','may attach the test runner to a native job')
    def test_linux_cannot_report_native_policy_enforced(self):
        with self.assertRaisesRegex(OSError,'cannot be verified'):
            cap_current_windows_process()

    def test_normal_startup_retains_job_handle_until_exit(self):
        from cobble.__main__ import apply_startup_resources
        registered=[]
        class FakeNativeJob:
            def close(self):
                pass
        job=FakeNativeJob()
        self.assertIs(apply_startup_resources('win32',attach=lambda:job,at_exit=registered.append),job)
        self.assertEqual(registered,[job.close])
        def native_failure():
            raise OSError('nested job was not permitted')
        with self.assertRaisesRegex(OSError,'nested job'):
            apply_startup_resources('win32',attach=native_failure,at_exit=registered.append)
        self.assertIsNone(apply_startup_resources('linux',attach=native_failure))
        self.assertEqual(registered,[job.close])
