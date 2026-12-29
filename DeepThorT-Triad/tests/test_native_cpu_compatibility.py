"""Check process-local Windows ISA baseline; native CI must prove inference."""
import unittest
from deepthort_local.native_offline import configure_native_cpu

class NativeCpuCompatibilityTests(unittest.TestCase):
    def test_windows_baseline_caps_both_dispatchers_without_changing_resources(self):
        env={'OV_CPU_MAX_ISA':'AVX512_CORE_AMX','ONEDNN_MAX_CPU_ISA':'AVX512_CORE_AMX',
             'DNNL_MAX_CPU_ISA':'AVX512_CORE_AMX','COBBLE_CPU_PERCENT':'40','UNCHANGED':'yes'}
        actual=configure_native_cpu(platform='nt',environment=env)
        self.assertEqual(actual,{'OV_CPU_MAX_ISA':'AVX2','ONEDNN_MAX_CPU_ISA':'AVX2','DNNL_MAX_CPU_ISA':'AVX2'})
        self.assertEqual(env['COBBLE_CPU_PERCENT'],'40')
        self.assertEqual(env['UNCHANGED'],'yes')
        self.assertTrue(all(env[k]==v for k,v in actual.items()))
        self.assertEqual(configure_native_cpu(platform='nt',environment=env),actual)
    def test_other_platform_keeps_native_dispatch(self):
        env={'ONEDNN_MAX_CPU_ISA':'AVX512_CORE'}
        self.assertEqual(configure_native_cpu(platform='posix',environment=env),{})
        self.assertEqual(env,{'ONEDNN_MAX_CPU_ISA':'AVX512_CORE'})

if __name__=='__main__':unittest.main()
