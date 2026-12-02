import json
from pathlib import Path
import tempfile
import unittest
from deepthort_local.intelligence_coverage import baseline,read_result,MARKER

class CoverageReceiptTests(unittest.TestCase):
    def test_exact_baseline_and_missing_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);scope=root/'deepthort_local';scope.mkdir()
            path=scope/'fixture.py';path.write_bytes(b'def choose(flag):\n    if flag:\n        return 1\n    return 0\n')
            before=baseline(root)
            row={'path':'deepthort_local/fixture.py','sha256':before['deepthort_local/fixture.py'],
                 'statements':4,'missing_lines':[4],'branches':2,'branches_taken':1}
            report={'status':'observed','files':[row]}
            line=MARKER+json.dumps(report)
            self.assertEqual(read_result(line,root,before),report)
            self.assertEqual(read_result(line,root,before,timed_out=True)['status'],'incomplete')
            self.assertEqual(read_result(line+'\n'+line,root,before)['status'],'incomplete')
            for bad in (dict(row,path='../outside.py'),dict(row,branches_taken=3),dict(row,missing_lines=[5]),
                        dict(row,sha256='wrong')):
                self.assertEqual(read_result(MARKER+json.dumps(dict(report,files=[bad])),root,before)['status'],'incomplete')
            path.write_bytes(b'# changed\n')
            self.assertIn(read_result(line,root,before)['status'],('stale_source','incomplete'))

    def test_optional_coverage_does_not_create_success_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'deepthort_local').mkdir()
            before=baseline(root)
            self.assertEqual(read_result(MARKER+'{"status":"unavailable","files":[]}',root,before)['status'],'unavailable')
            self.assertEqual(read_result('Ran 10 tests\nOK',root,before)['status'],'incomplete')


class MutationPreparationTests(unittest.TestCase):
    def test_disposable_fixture_integrity_and_results(self):
        import tempfile
        from pathlib import Path
        from deepthort_local.intelligence_mutation import create_fixture,intact,parse_results,compare
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)/'fixture'
            hashes=create_fixture(root,strong=True)
            self.assertTrue(intact(root,hashes))
            (root/'sample.py').write_text('changed',encoding='utf-8')
            self.assertFalse(intact(root,hashes))
            with self.assertRaises(FileExistsError):create_fixture(root,strong=False)
        strong=parse_results('    sample.x_increment__mutmut_1: killed\n')
        weak=parse_results('    sample.x_increment__mutmut_1: survived\n')
        result=compare(strong,weak)
        self.assertEqual(result['strong_killed'],1)
        self.assertEqual(result['weak_killed'],0)
        self.assertTrue(result['fixture_only'])
        self.assertFalse(result['production_changed'])
        with self.assertRaises(ValueError):compare(strong,{'sample.other':'killed'})
        for invalid in ('','other.x: killed','sample.x: invented','sample.x: killed\nsample.x: survived'):
            with self.assertRaises(ValueError):parse_results(invalid)

    def test_mutation_runner_executes_only_disposable_fixture_and_checks_results(self):
        from pathlib import Path
        from types import SimpleNamespace
        from deepthort_local.intelligence_mutation import run_fixture,ENTRYPOINT
        calls=[]
        def run(args,**kw):
            root=kw['cwd']
            calls.append((root,args[1:]))
            self.assertTrue((root/'sample.py').is_file())
            self.assertEqual(kw['env']['PYTEST_DISABLE_PLUGIN_AUTOLOAD'],'1')
            self.assertTrue(kw['check'])
            self.assertEqual(args[1:6],['-I','-X','utf8','-c',ENTRYPOINT])
            self.assertEqual(kw['encoding'],'utf-8')
            if args[-2]=='results':
                self.assertEqual(args[-2:],['results','--all=true'])
                return SimpleNamespace(stdout='sample.x_increment__mutmut_1: '+('killed' if root.name=='strong' else 'survived'))
            self.assertEqual(args[-3:],['run','--max-children','1'])
            return SimpleNamespace(stdout='')
        report=run_fixture(run=run,check_version=lambda name:'3.9.0')
        self.assertEqual(len(calls),4)
        self.assertTrue(report['source_integrity_verified'])
        self.assertEqual(report['newly_detected'],['sample.x_increment__mutmut_1'])
        self.assertFalse(calls[0][0].parent.exists())
        def altered(args,**kw):
            if args[-2:]==['results','--all=true']:(kw['cwd']/'sample.py').write_text('changed',encoding='utf-8')
            return run(args,**kw)
        with self.assertRaisesRegex(RuntimeError,'Original fixture changed'):
            run_fixture(run=altered,check_version=lambda name:'3.9.0')

    def test_native_failure_exposes_bounded_fixture_diagnostics(self):
        import subprocess
        from deepthort_local.intelligence_mutation import run_fixture
        def fails(args,**kw):
            raise subprocess.CalledProcessError(1,args,output='x'*7000+'fixture stats failed',
                                                stderr='spawn worker error')
        with self.assertRaises(RuntimeError) as caught:
            run_fixture(run=fails,check_version=lambda name:'3.9.0')
        detail=str(caught.exception)
        self.assertIn('strong run failed',detail)
        self.assertIn('exit=1',detail)
        self.assertIn('fixture stats failed',detail)
        self.assertIn('spawn worker error',detail)
        self.assertLess(len(detail),6500)

    def test_native_timeout_exposes_partial_diagnostics(self):
        import subprocess
        from deepthort_local.intelligence_mutation import run_fixture
        def fails(args,**kw):
            raise subprocess.TimeoutExpired(args,120,output=b'partial output',stderr=b'child stalled')
        with self.assertRaisesRegex(RuntimeError,'TimeoutExpired') as caught:
            run_fixture(run=fails,check_version=lambda name:'3.9.0')
        self.assertIn('partial output',str(caught.exception))
        self.assertIn('child stalled',str(caught.exception))


class ProjectMutationPreparationTests(unittest.TestCase):
    def test_reviewed_standalone_project_mutation_preserves_inputs_and_counts(self):
        from types import SimpleNamespace
        from deepthort_local.intelligence_mutation import run_project
        calls=[]
        def run(args,**kw):
            root=kw['cwd'];calls.append(root)
            self.assertEqual((root/'arithmetic.py').read_bytes(),b'def add(a,b): return a+b\n')
            self.assertIn('arithmetic.py',(root/'pyproject.toml').read_text('utf-8'))
            self.assertEqual(kw['env']['PYTEST_DISABLE_PLUGIN_AUTOLOAD'],'1')
            self.assertEqual(args[-2:],['results','--all=true'] if len(calls)==2 else ['--max-children','1'])
            return SimpleNamespace(stdout='arithmetic.x_add__mutmut_1: killed\narithmetic.x_add__mutmut_2: survived\n' if len(calls)==2 else '')
        report=run_project('arithmetic.py','def add(a,b): return a+b\n',
                           {'test_arithmetic.py':'from arithmetic import add\ndef test_add(): assert add(1,2)==3\n'},
                           run=run,check_version=lambda name:'3.9.0')
        self.assertEqual(report['mutation_score'],0.5)
        self.assertTrue(report['all_mutants_decided'])
        self.assertFalse(report['complete_project_verified'])
        self.assertFalse(calls[0].exists())

    def test_project_mutation_rejects_unreviewed_module_and_invalid_results(self):
        from deepthort_local.intelligence_mutation import project_inputs,parse_project_results
        for source in ('../sample.py','pkg/sample.py','conftest.py','test_sample.py'):
            with self.assertRaises(ValueError):project_inputs(source,{'test_sample.py':'pass'})
        for output in ('other.x_f__mutmut_1: killed','sample.x_f__mutmut_1: fabricated',
                       'sample.x_f__mutmut_1: killed\nsample.x_f__mutmut_1: survived'):
            with self.assertRaises(ValueError):parse_project_results(output,'sample')


    def test_reviewed_project_rechecks_original_inputs_and_native_receipt(self):
        import tempfile
        import hashlib
        from pathlib import Path
        from deepthort_local.intelligence_mutation import review_project,execute_project
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve()
            source='def increment(value): return value+1\n'
            test='from sample import increment\ndef test_increment(): assert increment(2)==3\n'
            (root/'sample.py').write_bytes(source.encode())
            (root/'test_sample.py').write_bytes(test.encode())
            plan=review_project(root,'sample.py',['test_sample.py'])
            def native(mode,data,**kw):
                self.assertEqual(mode,'--project-mutation')
                self.assertEqual(data,{'source':'sample.py','source_text':source,'tests':{'test_sample.py':test}})
                return {'backend':'mutmut','source':'sample.py','input_sha256':{
                    'sample.py':hashlib.sha256(source.encode()).hexdigest(),
                    'test_sample.py':hashlib.sha256(test.encode()).hexdigest()},
                    'disposable_inputs_unchanged':True,'fixture_only':False,'complete_project_verified':False,
                    'mutants':{'sample.x_increment__mutmut_1':'killed'},'counts':{'killed':1},
                    'mutation_score':1.0,'all_mutants_decided':True,'status':'observed'}
            self.assertTrue(execute_project(root,plan,invoke=native)['original_inputs_unchanged'])
            self.assertEqual((root/'sample.py').read_bytes(),source.encode())
            (root/'test_sample.py').write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError,'input changed'):
                execute_project(root,plan,invoke=lambda *args,**kwargs:self.fail('Stale input ran'))
