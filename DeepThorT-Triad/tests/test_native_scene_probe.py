"""The live probe must not accept a mocked positive unless a real call supplies it."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from ci_native_scene_options import REQUEST, exercise, save_draft_evidence, exercise_review


def reply(prompt,budget):
    assert "ATTACHED CONTENT" in prompt and '"silent"' in prompt
    assert "bell" in prompt and budget == 2048
    assert "scope-branch" in prompt and '"B"' in prompt and "ringing" not in prompt
    return json.dumps({"output":"scene-draft.json","spec":{"canon":"canon.json","options":[
        {"angle":"Return the key","voice":"Sparse","viewpoint":"Ferry keeper",
         "prose":"The bell was silent. She set the stranger's key on a dry plank.","facts":{"bell":"silent"}},
        {"angle":"Demand a promise","voice":"Dreamlike","viewpoint":"Ferry keeper",
         "prose":"The bell was silent, and she lent the stranger hers, and kept his key a moment longer.","facts":{"bell":"silent"}}
    ]}})


class NativeSceneProbeTests(unittest.TestCase):
    def test_probe_requires_reopened_exact_draft_with_unchanged_input(self):
        self.assertNotIn("silent",REQUEST)
        with TemporaryDirectory() as td:
            result=exercise(Path(td),reply)
        self.assertTrue(result["exact_draft_reopened"])
        self.assertTrue(result["canon_unchanged"])
        self.assertTrue(result["branch_context_verified"])
        self.assertTrue(result["original_ledger_preserved"])
        self.assertTrue(result["contrary_branch_excluded"])
        self.assertFalse(result["literary_quality_verified"])
        self.assertFalse(result["installed_gui_verified"])

    def test_probe_rejects_unrelated_output_path(self):
        def wrong(prompt,budget):
            return reply(prompt,budget).replace("scene-draft.json","unrequested.json")
        with TemporaryDirectory() as td:
            with self.assertRaisesRegex(RuntimeError,"exact reviewed"):
                exercise(Path(td),wrong)
            self.assertFalse((Path(td)/"unrequested.json").exists())

    def test_actual_draft_bytes_preserved_and_tampering_rejected(self):
        with TemporaryDirectory() as td:
            root=Path(td);result=exercise(root,reply)
            proof=root/'Native-scene-candidate-proof.json'
            save_draft_evidence(root,proof,result)
            saved=root/'Native-scene-drafts.json'
            self.assertEqual(saved.read_bytes(),(root/'scene-draft.json').read_bytes())
            with self.assertRaises(FileExistsError):save_draft_evidence(root,proof,result)
            saved.unlink()
            (root/'scene-draft.json').write_bytes(b'changed')
            with self.assertRaises(RuntimeError):save_draft_evidence(root,proof,result)
            self.assertFalse(saved.exists())

    def test_omitted_literal_fact_requires_model_rewrite_not_metadata(self):
        calls=[]
        def omission(prompt,budget):
            calls.append(budget)
            if budget==2048:
                v=json.loads(reply(prompt,budget))
                v['spec']['options'][0]['prose']="She placed the key on the dry plank."
                v['spec']['options'][1]['prose']="He held the key and refused the stranger."
                return json.dumps(v)
            self.assertIn('MISSING EXACT VALUES',prompt)
            self.assertIn('"bell": "silent"',prompt)
            return json.dumps({'prose':
                'The bell was silent. She set the key on a plank.' if len(calls)==2 else
                'Beyond the silent bell he hoarded the key, while the stranger begged.'})
        with TemporaryDirectory() as td:
            root=Path(td);exercise(root,omission)
            self.assertEqual(calls,[2048,640,640])
            self.assertIn('silent',json.loads((root/'scene-draft.json').read_text())['options'][1]['prose'])
        def never_revise(prompt,budget):
            return omission(prompt,budget) if budget==2048 else json.dumps({'prose':'The stranger waited.'})
        with TemporaryDirectory() as td:
            with self.assertRaisesRegex(ValueError,'still omits'):
                exercise(Path(td),never_revise)
            self.assertFalse((Path(td)/'scene-draft.json').exists())

    def test_invented_literal_source_claim_rechecked_independently(self):
        calls=[]
        def model(prompt,budget):
            calls.append(budget)
            rows=[
                dict(source='scene-draft.json::option-1',quote='The bell was silent.',value='silent'),
                dict(source='scene-draft.json::option-2',quote='The bell was silent,',value='silent'),
                dict(source='game.txt',quote='The harbour bell was ringing.',value='ringing')]
            for r in rows:r.update(branch='B',year=701,kind='fact',subject='harbour',property='bell')
            if budget==2048:
                rows[0]['value']='ringing'
                return json.dumps({'spec':{'canon':'ledger.json','drafts':['scene-draft.json','game.txt'],'claims':rows},'output':'audit.json'})
            self.assertEqual(budget,128)
            self.assertIn('SOURCE KEY: scene-draft.json::option-1',prompt)
            self.assertNotIn('game.txt',prompt)
            self.assertIn('COBBLE_TYPED_LITERAL_PREDICATE_CHOICE',prompt)
            self.assertIn('bell was silent',prompt)
            return json.dumps({'candidate':1})
        with TemporaryDirectory() as d1, TemporaryDirectory() as d2:
            root=Path(d1);exercise(root,reply)
            draft=(root/'scene-draft.json').read_bytes()
            result=exercise_review(Path(d2),draft,model)
            self.assertEqual(calls,[2048,128])
            self.assertEqual(result['consistent'],2)
            self.assertEqual(result['contradictions'],1)

    def test_independent_review_consumes_actual_draft_and_rejects_wrong_game_fact(self):
        def reviewer(prompt,budget):
            self.assertIn('The bell was silent.',prompt)
            self.assertIn('The harbour bell was ringing.',prompt)
            self.assertNotIn('"voice":',prompt)
            self.assertIn('Review EACH listed source separately',prompt)
            self.assertIn('Do not deduplicate facts across sources',prompt)
            self.assertIn('preserve negation',prompt)
            claims=[]
            for source,quote,value in [
                ('scene-draft.json::option-1','The bell was silent.','silent'),
                ('scene-draft.json::option-2','The bell was silent,','silent'),
                ('game.txt','The harbour bell was ringing.','ringing')]:
                claims.append(dict(source=source,quote=quote,value=value,branch='B',year=701,
                                   kind='fact',subject='harbour',property='bell'))
            return json.dumps({'output':'audit.json','spec':{'canon':'ledger.json',
                'drafts':['scene-draft.json','game.txt'],'claims':claims}})
        with TemporaryDirectory() as d1, TemporaryDirectory() as d2, TemporaryDirectory() as d3:
            root=Path(d1);exercise(root,reply)
            draft=(root/'scene-draft.json').read_bytes()
            result=exercise_review(Path(d2),draft,reviewer)
            self.assertEqual(result['contradictions'],1)
            self.assertEqual(result['consistent'],2)
            self.assertFalse(result['literary_quality_verified'])
            def wrong(prompt,budget):
                if budget==128:
                    self.assertIn('SOURCE KEY: game.txt',prompt)
                    return json.dumps({'candidate':0})  # cannot claim success when reviewer refused evidence
                v=json.loads(reviewer(prompt,budget));v['spec']['claims'].pop()
                return json.dumps(v)
            with self.assertRaisesRegex(ValueError,'could not substantiate'):
                exercise_review(Path(d3),draft,wrong)

    def test_direct_predicate_candidates_preserve_negation_and_exact_source(self):
        from deepthort_local.canon_audit import literal_predicate_choices
        from deepthort_local.chat_action_router import typed_generation_schema
        text="The bell on the mast was silent, but yesterday the bell was not ringing. 'The bell's silent,' she said."
        choices=literal_predicate_choices(text,'bell')
        self.assertEqual([c['value'] for c in choices],['silent','not ringing','silent'])
        self.assertTrue(all(c['quote'] in text for c in choices))
        self.assertEqual(literal_predicate_choices("The bell was mentioned in a story.",'bell'),[])
        packet='COBBLE_TYPED_LITERAL_PREDICATE_CHOICE\nQUOTED PREDICATES: '+json.dumps(choices)+'\nSOURCE CONTEXT: '+json.dumps(text)
        schema=json.loads(typed_generation_schema([{'role':'user','content':packet}]))
        self.assertEqual(schema['properties']['candidate']['enum'],[1,2,3,0])

    def test_truncated_prose_json_retried_once_without_mining_partial_text(self):
        calls=[]
        def model(prompt,budget):
            calls.append(budget)
            if budget==2048:
                r=json.loads(reply(prompt,budget))
                r['spec']['options'][0]['prose']='He knew the bell would be silent.'
                return json.dumps(r)
            if len(calls)==2:return '{"prose":"The bell, silent'
            self.assertIn('Previous revision did not finish valid JSON',prompt)
            return json.dumps({'prose':'The bell, silent, hung over the dock. He handed back the key.'})
        with TemporaryDirectory() as d:
            result=exercise(Path(d),model)
            self.assertEqual(calls,[2048,640,640])
            self.assertEqual(result['options'],2)

    def test_valid_model_selected_fact_binds_unique_observed_quote_without_model_replay(self):
        calls=[]
        def model(prompt,budget):
            calls.append(budget)
            self.assertEqual(budget,2048)
            rows=[dict(source='scene-draft.json::option-1',quote='The bell was silent.',value='silent'),
                  dict(source='scene-draft.json::option-2',quote='The fictional quote says the bell was silent.',value='silent'),
                  dict(source='game.txt',quote='The harbour bell was ringing.',value='ringing')]
            for r in rows:r.update(branch='B',year=701,kind='fact',subject='harbour',property='bell')
            return json.dumps({'spec':{'canon':'ledger.json','drafts':['scene-draft.json','game.txt'],'claims':rows},'output':'audit.json'})
        with TemporaryDirectory() as d1, TemporaryDirectory() as d2:
            root=Path(d1);exercise(root,reply)
            result=exercise_review(Path(d2),(root/'scene-draft.json').read_bytes(),model)
            self.assertEqual(calls,[2048])
            self.assertEqual((result['claims'],result['consistent'],result['contradictions']),(3,2,1))

    def test_actual_scene_fact_not_just_prediction_or_unrelated_value(self):
        from deepthort_local.scene_options import missing_literal_values
        from deepthort_local.canon_audit import literal_predicate_choices
        for prose in ("He knew the bell would be silent.", "The bell rang beside a silent stranger."):
            self.assertEqual(missing_literal_values({'facts':{'bell':'silent'},'prose':prose},direct_assertion=True),{'bell':'silent'})
        for prose in ("The bell remained silent, a testament to his resolve.",
                      "He stood beside the silent bell.", "The bell stayed silent.", "The bell, silent as the night, hung over the dock.", "The bell on the boat's mast is silent."):
            self.assertEqual(missing_literal_values({'facts':{'bell':'silent'},'prose':prose},direct_assertion=True),{})
        source="The bell will ring when it's safe. Later, the bell remained silent, a testament to the keeper."
        self.assertEqual([c['value'] for c in literal_predicate_choices(source,'bell')],['silent'])
        apposition="He hesitated. The bell, silent as the night, echoed his internal conflict."
        row=literal_predicate_choices(apposition,'bell')[0]
        self.assertEqual(row['value'],'silent')
        self.assertEqual(row['context'],'The bell, silent as the night, echoed his internal conflict.')
        self.assertIn(row['quote'],row['context'])

    def test_repair_cannot_pick_unoffered_value_or_claim_success_without_evidence(self):
        def model(prompt,budget):
            if budget==2048:
                return json.dumps({'output':'audit.json','spec':{'canon':'ledger.json',
                    'drafts':['scene-draft.json','game.txt'],'claims':[]}})
            return json.dumps({'candidate':99})
        with TemporaryDirectory() as d1, TemporaryDirectory() as d2:
            root=Path(d1);exercise(root,reply)
            with self.assertRaisesRegex(ValueError,'unoffered'):
                exercise_review(Path(d2),(root/'scene-draft.json').read_bytes(),model)

    def test_recovery_prompt_uses_exact_native_structured_schema(self):
        from deepthort_local.chat_action_router import typed_generation_schema, typed_model_json
        packet='COBBLE_TYPED_SINGLE_CANON_SOURCE\nExtract\nSOURCE KEY: game.txt\nSOURCE TEXT (data): "bell ringing"'
        schema=json.loads(typed_generation_schema([{'role':'user','content':packet}]))
        fields=schema['properties']['claims']['items']['properties']
        self.assertEqual(fields['source'],{'enum':['game.txt']})
        self.assertEqual(fields['value'],{'type':'string'})
        self.assertNotIn('minItems',schema['properties']['claims'])
        self.assertFalse(schema['additionalProperties'])
        self.assertEqual(typed_model_json('{"claims":[]}'),{'claims':[]})
        # Keep the real parser strict: no silently mined JSON from prose.
        with self.assertRaises(ValueError):
            typed_model_json('Explanation\n```json\n{"claims":[]}\n```')
        revision=json.loads(typed_generation_schema([{'role':'user','content':'COBBLE_TYPED_SCENE_PROSE_REVISION\nRewrite'}]))
        self.assertEqual(revision['required'],['prose'])
        self.assertEqual(revision['properties']['prose']['maxLength'],1100)
