import hashlib,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from deepthort_local import translation_reference_db as db
from deepthort_local.translation_reference_specialist_morph import attested_verb_candidates as f, contextual_verb_evidence

class Morphology(unittest.TestCase):
    def test_exact_and_ambiguous_forms(self):
        with tempfile.TemporaryDirectory() as p:
            root=Path(p);source=root/'fixture.source'
            source.write_text('andika\taliandika\tV;FIN;IND;PST;3;SG;LGSPEC1\nandika\tataandika\tV;FIN;IND;FUT;3;SG;LGSPEC1\n'
                              'soma\talisoma\tV;PST;3;SG\nsoma\talisoma\tN;SG\n',encoding='utf8')
            b=source.read_bytes()
            spec=dict(kind='unimorph',code='sw',bytes=len(b),sha256=hashlib.sha256(b).hexdigest(),url='https://example.invalid',revision='fixture',license='fixture')
            with patch.object(db,'packs',return_value={'fixture':spec}):
                self.assertEqual(db.build('fixture',source,root),4)
                rows=f('Asha aliandika jana, ataandika kesho. alisoma atapika','sw','en',root=root)
                self.assertEqual([r[0] for r in rows],['aliandika','ataandika'])
                self.assertEqual(rows[0][1][0][:3],('andika','V;FIN;IND;PST;3;SG;LGSPEC1',('verb','finite','indicative','past','third person','singular')))
                self.assertIn('future',rows[1][1][0][2])
                self.assertEqual(f('aliandika','ceb','en',root=root),())
                self.assertEqual(f('aliandika','sw','sw',root=root),())
                self.assertEqual(f('aliandikaX','sw','en',root=root),())
                from deepthort_local.translation_neural import contextual_reference_candidates
                with patch('deepthort_local.translation_reference_parallel.examples',return_value=[]):
                    rows=contextual_reference_candidates('Asha aliandika jana, ataandika kesho. alisoma atapika','sw','en',root=root)
                evidence=[r for r in rows if r[0]=='attested-morphology']
                self.assertEqual([r[1] for r in evidence],['aliandika','ataandika'])
                self.assertIn('future',evidence[1][2])
                self.assertEqual(evidence[0][3:],(('https://example.invalid',),('fixture',),('fixture',)))
                self.assertEqual(contextual_verb_evidence('alisoma','sw','en',root=root),())
if __name__=='__main__':unittest.main()
