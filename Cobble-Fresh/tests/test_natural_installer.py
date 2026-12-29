import json
import unittest

from cobble.formula_natural import natural_formula


class NaturalInstaller(unittest.TestCase):
    def test_owner_verification_example_and_installer_intent(self):
        raw,windows,desktop,installer=natural_formula(
            'Could you build a Windows desktop calculator installer named Fresh Quote. '
            'Inputs hours from 1 to 20 and price from 1 to 50. Formula hours * price + 13. '
            'Check 3,5 gives 28.',include_packaging=True)
        self.assertEqual((windows,desktop,installer),(True,True,True))
        self.assertEqual(json.loads(raw)['name'],'fresh_quote')
        self.assertEqual(json.loads(raw)['examples'],[{'args':[3,5],'expected':28}])
