import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from ci_book_translation_evidence import CASES, OUTSIDE_FIXTURE, verify
from deepthort_local.book_library import BookLibrary, run_turn

FRENCH = ("Mira a deux clés rouges. La porte orientale est fermée.",
          "Lea ne traverse pas le pont. Le pont est dangereux.")


class Evidence(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        for case in CASES:
            (self.root/case.filename).write_bytes(case.source.encode('utf-8'))
        unused=self.root/'Unrelated.txt'
        unused.write_text(OUTSIDE_FIXTURE, encoding='utf-8')
        self.db=self.root/'state'/'books.sqlite3'
        BookLibrary(self.db).ingest('fixture',unused)

    def report(self, outputs, *, expected_untranslated=0):
        class ScriptedModel:
            def chat(_,tag,prompt,**kwargs):
                if prompt.startswith('COBBLE_BOOK_TRANSLATION_NAMES\n'):return '{"names":[]}'
                packet=json.loads(prompt.split('\nTRANSLATION INPUT:\n',1)[1])
                index=next(i for i,case in enumerate(CASES) if case.source==packet['source'])
                return json.dumps({'status':'draft','draft':outputs[index],'note':''})
        result=run_turn(self.db,ScriptedModel(),'fixture','Translate the attached books into French',
                        [str(self.root/case.filename) for case in CASES],lambda:False,lambda _:None)
        self.assertIn(f'untranslated: {expected_untranslated}',result)
        return max((self.db.parent/'book-translation-drafts').glob('*.html'),key=lambda p:p.stat().st_mtime_ns)

    def test_independent_checker_accepts_two_exact_editions(self):
        result=verify(self.report(FRENCH),self.root)
        self.assertEqual(result['clauses_checked'],4)
        self.assertEqual(result['fixture_passages'],2)
        self.assertFalse(result['book_length_translation_verified'])

    def test_plausible_errors_cannot_pass_on_shape_alone(self):
        for incorrect in (FRENCH[1].replace('ne traverse pas','traverse'),
                          FRENCH[1].replace('dangereux','sûr')):
            with self.subTest(incorrect=incorrect), self.assertRaisesRegex(ValueError,'missed or changed'):
                verify(self.report((FRENCH[0],incorrect)),self.root)

    def test_extra_sentence_is_rejected_before_evidence_validation(self):
        path=self.report((FRENCH[0],FRENCH[1]+' Une nouvelle phrase.'),expected_untranslated=1)
        with self.assertRaises(ValueError):
            verify(path,self.root)

    def test_failure_names_synthetic_fixture_and_preserves_draft(self):
        wrong=FRENCH[0].replace('deux','trois')
        with self.assertRaises(ValueError) as failed:
            verify(self.report((wrong,FRENCH[1])),self.root)
        detail=str(failed.exception)
        self.assertIn('Port.txt',detail)
        self.assertIn('clauses=2/2',detail)
        self.assertIn(wrong,detail)
        self.assertIn('missing=',detail)
        self.assertIn('rejected=',detail)

    def test_mutated_anchor_or_edition_cannot_pass(self):
        path=self.report(FRENCH)
        raw=path.read_text(encoding='utf-8')
        path.write_text(raw.replace('Port.txt · line 1,','Wrong.txt · line 1,'),encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'anchor'):
            verify(path,self.root)
        path.write_text(raw,encoding='utf-8')
        (self.root/CASES[0].filename).write_bytes(b'Wrong edition')
        with self.assertRaisesRegex(ValueError,'edition digest'):
            verify(path,self.root)

    def test_number_and_colour_mutations_rejected(self):
        for mutation in (FRENCH[0].replace('deux','trois'),FRENCH[0].replace('rouges','bleues')):
            with self.subTest(mutation=mutation), self.assertRaisesRegex(ValueError,'missed or changed'):
                verify(self.report((mutation,FRENCH[1])),self.root)
