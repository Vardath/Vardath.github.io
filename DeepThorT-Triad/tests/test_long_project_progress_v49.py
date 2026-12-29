"""v49: productive long-lived work, not unlimited repetition of failed inference."""
import json
import tempfile
import unittest
from pathlib import Path

from deepthort_local.agent_plan import PlanError, remaining_plan_gaps
from deepthort_local.hierarchical_planning import HierarchicalPlanStore
from deepthort_local.specification_library import SpecificationIndex, generate_indexed_plan
from deepthort_local.indexed_roadmap_repair import MAX_UNPRODUCTIVE_CALLS, _prompt


def proposal(*entries):
    return json.dumps({'files': [{'path': path, 'description': desc}
                                 for path, desc in entries]})


COMPLETE = proposal(
    ('src/world.gd', 'Implement combat gameplay and sector simulation'),
    ('assets/atlas.tscn', 'Implement the playable map interface and keyboard input'),
    ('tests/world.gd', 'Run deterministic verification for combat and saved games'))


class Model:
    def __init__(self, answers):
        self.answers = iter(answers)
        self.calls = []

    def chat(self, session, prompt, *, max_tokens):
        self.calls.append((session, prompt, max_tokens))
        return next(self.answers)


class LongProjectProgressV49(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.project = self.root / 'project'
        self.project.mkdir()
        self.db = self.root / 'sections.sqlite3'
        self.index = SpecificationIndex(self.db)
        self.hierarchy = HierarchicalPlanStore(self.root / 'hierarchy.sqlite3')
        self.id = 17
        self.chat = 'project-chat'
        self.original = ('Create an original standalone 2D strategy game with sector combat, keyboard inputs, and tests.\n'
                         + ('Keep the network protocol and old saves compatible.\n' * 210))
        self.index.index(self.id, self.original)
        # Fixture proposals are current game-domain reviews, not legacy
        # unlabelled records that production intentionally retires.
        self.index.ensure_review_domain(self.id, self.original)
        self.assertGreater(self.index.status(self.id, self.original)['sections'], 1)

    def populate_sections(self):
        while row := self.index.next_section(self.id, self.original):
            self.index.save_response(self.id, self.original, row['ordinal'],
                                     proposal((f'docs/section{row["ordinal"]}.txt',
                                               f'Original model plan for section {row["ordinal"]}')),
                                     project=self.project)

    def plan(self, model, **kwargs):
        return generate_indexed_plan(model, self.index, self.id, 'plan-17',
            self.original, self.project, max_rounds=kwargs.pop('max_rounds',40),
            hierarchy=self.hierarchy, chat_id=self.chat, **kwargs)

    def test_review_continues_past_one_call_when_each_section_passes(self):
        count = self.index.status(self.id, self.original)['sections']
        model = Model([proposal((f'docs/section{i}.txt', f'Section {i} source proposal'))
                       for i in range(count)] + [COMPLETE])
        answer, stages = self.plan(model, max_rounds=1, continuous=True)
        self.assertEqual(stages, [])
        self.assertIn('hierarchy_ready', json.loads(answer))
        self.assertGreater(len(model.calls), 2)
        self.assertEqual(self.index.status(self.id, self.original)['pending'], 0)
        self.assertFalse(remaining_plan_gaps(self.index.merged_steps(self.id,self.original), self.original))

    def test_installed_section_retries_are_bounded_even_after_progress_and_restart(self):
        first=proposal(('docs/section0.txt','A concrete first section proposal.'))
        model=Model([first]+['This is not JSON']*5)
        with self.assertRaisesRegex(PlanError,'Section 2/.*failed after 5 proposals'):
            self.plan(model,max_rounds=5,continuous=True,section_attempt_limit=5)
        self.assertEqual(len(model.calls),6)
        self.assertEqual(self.index.status(self.id,self.original)['reviewed'],1)
        self.index=SpecificationIndex(self.db)
        replacement=Model([])
        with self.assertRaisesRegex(PlanError,'No build was approved'):
            self.plan(replacement,max_rounds=5,continuous=True,section_attempt_limit=5)
        self.assertEqual(replacement.calls,[])

    def test_installed_section_output_contract_for_windows_destination(self):
        original=r'Build a Windows app into D:\Cobbl using D:\Cobble as the existing reference.'
        self.index.index(18,original)
        prompt=self.index.model_prompt(18,original)
        self.assertIn('ONE JSON object',prompt)
        self.assertIn('Do not include a drive letter',prompt)
        self.assertIn(original,prompt)
        with self.assertRaises(PlanError):
            self.index.save_response(18,original,0,proposal(('D:/Cobble/CobbleApp.cs','Entry point')),project=self.project)
        self.assertEqual(self.index.status(18,original)['reviewed'],0)
        self.index.save_response(18,original,0,proposal(('src/CobbleApp.cs','Windows app entry point')),project=self.project)
        self.assertEqual(self.index.status(18,original)['reviewed'],1)

    def test_eight_unproductive_calls_pause_and_keep_checkpoint(self):
        self.populate_sections()
        before=self.index.merged_steps(self.id,self.original)
        model=Model(['This is not JSON']*MAX_UNPRODUCTIVE_CALLS)
        with self.assertRaisesRegex(PlanError, 'paused for lack of verified progress'):
            self.plan(model, continuous=True)
        self.assertEqual(len(model.calls), MAX_UNPRODUCTIVE_CALLS)
        self.assertEqual(before, self.index.merged_steps(self.id,self.original))
        status=SpecificationIndex(self.db).roadmap_stall_status(self.id,self.original)
        self.assertEqual(status['unproductive_in_a_row'],MAX_UNPRODUCTIVE_CALLS)
        self.assertEqual(status['recorded_attempts'],MAX_UNPRODUCTIVE_CALLS)
        self.assertIsNone(self.hierarchy.latest_for_chat(self.chat,self.project))
        self.assertEqual(list(self.project.iterdir()), [])
        # Explicit retry with an actually useful model correction is still possible.
        reply,_=self.plan(Model([COMPLETE]), max_rounds=1, continuous=True)
        self.assertIn('hierarchy_ready', json.loads(reply))
        self.assertEqual(self.index.roadmap_stall_status(self.id,self.original)['unproductive_in_a_row'],0)

    def test_additional_file_cannot_open_new_acceptance_gap(self):
        self.index.save_response(self.id,self.original,0,COMPLETE,project=self.project)
        self.populate_sections()
        before=self.index.merged_steps(self.id,self.original)
        with self.assertRaisesRegex(PlanError,'introduce unmet'):
            self.index.merge_model_revision(self.id,self.original,0,
                proposal(('assets/atlas.tscn', 'Record map dimensions and border colours')),
                project=self.project)
        self.assertEqual(before,self.index.merged_steps(self.id,self.original))
        # A correction may improve the interface and add a theme without erasing coverage.
        applied=self.index.merge_model_revision(self.id,self.original,0,
            proposal(('assets/atlas.tscn', 'Implement interactive playable map UI and hotkeys'),
                      ('ui/theme.tres','Define the standalone theme palette')),
            project=self.project)
        self.assertTrue(applied)

    def test_outcome_audit_requires_exact_reserved_attempt_and_verified_gap_closure(self):
        self.populate_sections()
        serial=self.index.reserve_revision_attempt(self.id,self.original,0,'exact prompt')
        result=self.index.record_revision_outcome(self.id,self.original,serial,
            ['a','b'], ['b'],file_count=5,accepted=True)
        self.assertEqual(result['checks_closed_total'],1)
        self.assertEqual(result['unproductive_in_a_row'],0)
        other=self.index.reserve_revision_attempt(self.id,self.original,0,'different prompt')
        result=self.index.record_revision_outcome(self.id,self.original,other,
            ['b'],['b'],file_count=5,accepted=True)
        self.assertEqual(result['unproductive_in_a_row'],1)
        self.assertEqual(result['checks_closed_total'],1)
        with self.assertRaises(ValueError):
            self.index.record_revision_outcome(self.id,self.original,999,['a'],[],file_count=1,accepted=True)
        self.assertEqual(SpecificationIndex(self.db).roadmap_stall_status(self.id,self.original), result)

    def test_target_prompt_never_drops_original_section(self):
        self.populate_sections()
        rows=self.index._verified_rows(self.id,self.original)
        text=_prompt(rows,self.original,0,'keyboard controls',
                     ['keyboard controls'],self.index.merged_steps(self.id,self.original))
        self.assertIn(self.original[rows[0][1]:rows[0][2]],text)
        self.assertIn('CHECK TO CLOSE: keyboard controls',text)
        self.assertLessEqual(len(text),7500)
        self.assertNotIn('CURRENT GAPS (',text)

if __name__ == '__main__':
    unittest.main()
