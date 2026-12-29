import unittest
from unittest.mock import patch
from deepthort_local.gui_operation import checked,Windows
from deepthort_local.intelligence_windows_controls import corroborate,validate

SPEC={'executable':'app.exe','window_title':'Test','window_class':'Window','control_id':102,'text':'test'}
CHAIN=[{'handle':11,'parent':10,'control_id':101},{'handle':12,'parent':11,'control_id':102}]

class ControlIdentityTests(unittest.TestCase):
    def test_existing_and_nested_contract(self):
        self.assertEqual(checked(SPEC),SPEC)
        self.assertEqual(checked(dict(SPEC,container_ids=[101]))['container_ids'],[101])
        for bad in ([True],[0],[65536],'101'):
            with self.assertRaises(ValueError):checked(dict(SPEC,container_ids=bad))
        for bad in ([dict(CHAIN[0],handle=10)], [dict(CHAIN[0],parent=9)], [CHAIN[0],dict(CHAIN[1],parent=10)]):
            with self.assertRaises(ValueError):validate(123,10,bad)

    def test_corroboration_preserves_existing_fallback_and_rejects_mismatch(self):
        with patch('deepthort_local.intelligence_runtime.invoke',return_value={'matches':True}) as run:
            self.assertEqual(corroborate(123,10,CHAIN),'verified')
            run.assert_called_once_with('--windows-control-identity',{'pid':123,'top':10,'chain':CHAIN},timeout=10)
        with patch('deepthort_local.intelligence_runtime.invoke',side_effect=ValueError('unavailable')):
            self.assertEqual(corroborate(123,10,CHAIN),'unavailable')
        for bad in ({'matches':False},{'matches':1},{'matches':True,'extra':True}):
            with patch('deepthort_local.intelligence_runtime.invoke',return_value=bad):
                with self.assertRaises(ValueError):corroborate(123,10,CHAIN)

    def test_resolve_exact_chain(self):
        backend=Windows.__new__(Windows)
        with patch.object(backend,'direct_child',side_effect=[11,12]) as direct,patch.object(backend,'edit',return_value=12):
            self.assertEqual(backend.resolve_chain(10,123,[101],102),CHAIN)
            self.assertEqual([call.args for call in direct.call_args_list],[(10,123,101),(11,123,102)])
        with patch.object(backend,'direct_child',side_effect=[11,10]):
            with self.assertRaises(ValueError):backend.resolve_chain(10,123,[101],102)
