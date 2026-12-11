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

    @unittest.skipUnless(Path('/usr/bin/gcc').is_file(),'GCC required')
    def test_continue_uses_original_specification_and_does_not_create_another_job(self):
        import subprocess
        from cobble.software_work import WorkHub
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            name='fees.json'
            raw=json.dumps(SPEC,indent=2).encode()
            (root/name).write_bytes(raw)
            request='Build an integer calculator from fees.json.'
            state=root/'state.sqlite'
            store=State(state)
            token=store.register_work(str(root),'local',request,3,formula_input=raw)
            self.assertIsNotNone(store.claim_work(token,ttl=1,clock=lambda:0))
            (root/name).write_text('This newer file is not the approved input.')
            reopened=State(state)
            worker=FormulaWorker(reopened,str(root),'local',root,'/usr/bin/gcc')
            reception=Reception(reopened,str(root),'local',None,work=WorkHub(formula=worker))
            try:
                self.assertIn('interrupted',reception.submit('Is job #1 ready?').result(timeout=2))
                self.assertTrue(worker.can_continue(token))
                private=FormulaWorker(reopened,str(root),'other',root,'/usr/bin/gcc')
                try:
                    self.assertFalse(private.continue_job(token))
                finally:
                    private.close()
                self.assertIn('Continued the same job #1',
                              reception.submit('Continue interrupted job #1.').result(timeout=2))
                self.assertIn('No new job was created',
                              reception.submit('Continue job #1.').result(timeout=2))
                end=time.monotonic()+6
                while time.monotonic()<end:
                    row=reopened.latest_work(str(root),'local',token)
                    if row['state'] in ('complete','failed'):
                        break
                    time.sleep(.025)
                self.assertEqual(row['state'],'complete',row['detail'])
                self.assertEqual(len(reopened.list_work(str(root),'local')),1)
                self.assertEqual((root/'cost_total/specification.json').read_bytes(),raw)
                run=subprocess.run([root/'cost_total/cost_total','17','9'],capture_output=True,text=True,check=True)
                self.assertEqual(run.stdout,'163\n')
            finally:
                reception.close()

    def test_desktop_source_uses_the_same_verified_expression_and_inputs(self):
        from cobble.formula_desktop import compile_desktop_form
        name,c,form,cases=compile_desktop_form(json.dumps(SPEC).encode())
        self.assertEqual(name,'cost_total')
        self.assertIn('int formula_cli',c)
        self.assertIn('CreateWindowExA',form)
        self.assertIn('SetWindowTextA',form)
        self.assertIn(('55\n'),[x.stdout for x in cases if x.arguments[0]=='--gui-smoke'])
        self.assertIn(('300\n'),[x.stdout for x in cases if x.arguments[0]=='--gui-smoke'])
        self.assertNotIn('COBBLE_',form)

    @unittest.skipUnless(Path('/usr/bin/gcc').is_file(),'GCC required')
    def test_regular_chat_calculator_request_builds_without_a_json_file(self):
        import subprocess
        with TemporaryDirectory() as folder:
            root=Path(folder)
            state=root/'state.sqlite'
            request=('Build an integer calculator named Capacity. Input hours from 0 to 20. '
                     'Formula: hours * 6 + 1. For example 4 should return 25.')
            response=subprocess.check_output([__import__('sys').executable,'-m','cobble','--state',str(state),
                                                        '--workspace',str(root),'--compiler','/usr/bin/gcc','--ask',request],
                                             text=True,timeout=20)
            self.assertIn('Job #1',json.loads(response)['response'])
            job=State(state).latest_work(str(root),'main',1)
            self.assertEqual(job['state'],'complete',job['detail'])
            self.assertEqual(subprocess.check_output([root/'capacity/capacity','5'],text=True),'31\n')
            self.assertFalse((root/'capacity.json').exists())

    def test_inline_language_caps_scope_to_an_explicit_construction(self):
        from cobble.formula_natural import natural_formula
        self.assertIsNone(natural_formula('Could we brainstorm a desktop calculator called Quote?'))
        request=('Build a Windows desktop calculator called Quote. Inputs: units from 1 to 20, rate from 0 to 99. '
                 'Formula: units * rate + 5. Check: (2, 5) gives 20.')
        raw,windows,desktop=natural_formula(request)
        self.assertTrue(windows and desktop)
        with self.assertRaisesRegex(ValueError,'Acceptance example disagrees'):
            compile_spec(raw)
