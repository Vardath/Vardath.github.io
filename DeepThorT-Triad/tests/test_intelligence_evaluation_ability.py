import unittest
from unittest.mock import Mock,patch
from deepthort_local.intelligence_evaluation import cases,score,evaluate,creative_evaluation_reply
from deepthort_local.symbolic_reasoning import cycle_evidence

class IntelligenceEvaluationTests(unittest.TestCase):
    def test_disjoint_role_cases_and_exact_semantics(self):
        import json
        for role in ('janus','sentinel','implementation','memory','multimedia'):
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

    def test_gemma_evaluation_uses_creative_revision_and_exact_amendment(self):
        import json
        from deepthort_local.creative_profile import REVISION
        train,_,_=cases('multimedia')
        row=train[0]
        wrong=dict(row['expected'],bpm=row['expected']['bpm']-15)
        self.assertLess(score(row,json.dumps(wrong))[0],1)
        def optimizer(**kw):
            self.assertEqual(kw['role'],'multimedia')
            kw['ask']('multimedia',kw['seed'],row['input'])
            return {'production_changed':False}
        ask=Mock(return_value=json.dumps(row['expected']))
        result=evaluate('multimedia',ask,optimizer=optimizer)
        self.assertEqual(result['revision'],REVISION)
        self.assertEqual(result['native_requests'],1)
        self.assertFalse(result['production_changed'])

    def test_creative_evaluation_reads_verified_artifact_not_text_broker(self):
        import json,tempfile
        from pathlib import Path
        from deepthort_local.creative_core import midi,digest
        from deepthort_local.creative_profile import REVISION
        expected=cases('multimedia')[0][0]['expected']
        with tempfile.TemporaryDirectory() as td:
            folder=Path(td)
            raw=midi(expected)
            (folder/'score.mid').write_bytes(raw)
            def create(**kw):
                self.assertEqual(kw['requester'],'acceptance')
                self.assertIn('exact prompt',kw['brief'])
                return folder,{'native_inference_verified':True,'revision':REVISION,
                    'scope':kw['scope'],'status':'artifact_created',
                    'project_publication_authorized':False,'artifact':'score.mid',
                    'brief_sha256':digest(kw['brief'].encode('utf-8')),
                    'sha256':digest(raw)}
            self.assertEqual(json.loads(creative_evaluation_reply('instruction','exact prompt',create=create)),expected)
            (folder/'score.mid').write_bytes(b'changed')
            with self.assertRaisesRegex(RuntimeError,'identity changed'):
                creative_evaluation_reply('instruction','exact prompt',create=create)
