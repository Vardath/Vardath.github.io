import unittest
from unittest.mock import Mock,patch
from deepthort_local.intelligence_evaluation import cases,score,evaluate
from deepthort_local.symbolic_reasoning import cycle_evidence

class IntelligenceEvaluationTests(unittest.TestCase):
    def test_disjoint_role_cases_and_exact_semantics(self):
        import json
        for role in ('janus','sentinel','implementation','memory'):
            train,val,holdout=cases(role)
            all_rows=train+val+holdout
            self.assertEqual(len({r['input'] for r in all_rows}),len(all_rows))
            for row in all_rows:
                self.assertEqual(score(row,json.dumps(row['expected']))[0],1)
                self.assertEqual(score(row,'invalid')[0],0)

    def test_optimizer_callback_and_no_production_adoption(self):
        def optimizer(**kw):
            kw['ask'](kw['role'],kw['seed'],kw['train'][0]['input'])
            return {'role':kw['role'],'production_changed':False}
        ask=Mock(return_value='{}')
        value=evaluate('janus',ask,optimizer=optimizer)
        self.assertEqual(value['native_requests'],1)
        self.assertFalse(value['production_changed'])
        self.assertEqual(ask.call_args.args[0],'janus')

    def test_only_verified_cyclic_core_is_evidence(self):
        graph={'A':('B',),'B':('A',)}
        proc=Mock();proc.stdout='{"status":"inconsistent","conflicting_requirements":["R0","R1"]}'
        run=Mock(return_value=proc)
        with patch('deepthort_local.intelligence_plugins.installed',return_value=True):
            self.assertIn('Z3 identified',cycle_evidence(graph,run=run))
            proc.stdout='{"status":"inconsistent","conflicting_requirements":["R0"]}'
            self.assertEqual(cycle_evidence(graph,run=run),'')
            proc.stdout='{"status":"inconsistent","conflicting_requirements":["unknown"]}'
            self.assertEqual(cycle_evidence(graph,run=run),'')
