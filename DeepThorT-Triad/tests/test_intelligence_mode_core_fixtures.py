import unittest
from unittest.mock import patch
from deepthort_local import intelligence_mode_core_fixtures as fixtures

class CoreProfileTests(unittest.TestCase):
    def test_exact_dispatch(self):
        from contextlib import ExitStack
        with ExitStack() as stack:
            mocks=[stack.enter_context(patch.object(fixtures,n)) for n in ('mathematics','relationships','precedence','correction')]
            for mode in fixtures.PROFILES:
                self.assertEqual(fixtures.run_fixture(mode),{'mode':mode,'status':'passed','fixture_only':True})
            for mock in mocks:mock.assert_called_once_with()
            with self.assertRaises(ValueError):fixtures.run_fixture('--unknown')
    def test_wrong_math(self):
        with patch('deepthort_local.mathematical_reasoning.solve_linear',return_value={'status':'inconsistent'}):
            with self.assertRaisesRegex(RuntimeError,'disagrees'):fixtures.mathematics()
    def test_wrong_graph(self):
        with patch('deepthort_local.graph_reasoning.relationships',return_value={'status':'no_path'}):
            with self.assertRaisesRegex(RuntimeError,'disagrees'):fixtures.relationships()
    def test_wrong_precedence(self):
        with patch('deepthort_local.symbolic_reasoning.examine',return_value={'status':'unknown'}):
            with self.assertRaisesRegex(RuntimeError,'disagrees'):fixtures.precedence()
    def test_wrong_correction(self):
        with patch('deepthort_local.intelligence_contracts.diagnose',return_value={'codes':[]}):
            with self.assertRaisesRegex(RuntimeError,'disagrees'):fixtures.correction()
