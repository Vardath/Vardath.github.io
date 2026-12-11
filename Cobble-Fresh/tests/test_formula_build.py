import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from cobble.formula_build import compile_spec, FormulaWorker
from cobble.reception import Reception
from cobble.state import State

SPEC=dict(name='cost_total',inputs=[dict(name='units',min=0,max=99),dict(name='price',min=0,max=200)],
          formula='units * price + 10 if units < 20 else units * price',
          examples=[dict(args=[3,15],expected=55),dict(args=[20,15],expected=300)])

class FormulaBuild(unittest.TestCase):
    def test_validates_formula_and_examples_before_any_compiler(self):
        _,source,checks=compile_spec(json.dumps(SPEC).encode())
        self.assertIn('v0',source)
        self.assertIn('printf',source)
        self.assertGreater(len(checks),4)
        for formula in ('__import__("os")','units**20','units * 1000000000000000','2 / 0'):
            with self.assertRaises(ValueError):
                compile_spec(json.dumps(dict(SPEC,formula=formula)).encode())
        with self.assertRaises(ValueError):
            compile_spec(json.dumps(dict(SPEC,examples=[dict(args=[3,15],expected=120)])).encode())
        with self.assertRaises(ValueError):
            compile_spec(b'{"name":"x","name":"y"}')

    @unittest.skipUnless(Path('/usr/bin/gcc').is_file(),'GCC required')
    def test_chat_uses_formula_without_training_specific_recipe(self):
        import subprocess
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            raw=json.dumps(SPEC,indent=2).encode()
            (root/'fees.json').write_bytes(raw)
            store=State(root/'state.sqlite')
            worker=FormulaWorker(store,str(root),'local',root,'/usr/bin/gcc')
            reception=Reception(store,str(root),'local',None,work=worker)
            try:
                self.assertIn('Job #1',reception.submit('Build an integer calculator from fees.json.').result(timeout=2))
                until=time.monotonic()+5
                while time.monotonic()<until:
                    row=store.latest_work(str(root),'local',1)
                    if row['state'] in ('complete','failed','cancelled'):
                        break
                    time.sleep(.02)
                self.assertIn('native Linux executable tests passed',row['detail'])
                self.assertEqual(row['state'],'complete')
                run=subprocess.run([root/'cost_total/cost_total','17','9'],capture_output=True,text=True,check=True)
                self.assertEqual(run.stdout,'163\n')
                self.assertEqual((root/'cost_total/specification.json').read_bytes(),raw)
                self.assertEqual(len(store.list_work(str(root),'local')),1)
                self.assertIn('already exists',reception.submit('Build an integer calculator from fees.json.').result(timeout=2))
            finally:
                reception.close()
