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
    def test_swahili_lexical_grounding_keeps_real_senses_and_root_alternatives(self):
        import json
        from deepthort_local.translation_reference_specialist_morph import swahili_lexical_context
        from deepthort_local.translation_neural import contextual_reference_candidates
        with tempfile.TemporaryDirectory() as p:
            root=Path(p);source=root/'fixture.source'
            entries=[{"word":"chora","pos":"verb","senses":[{"glosses":["draw","paint"]}]},
                     {"word":"chor","pos":"noun","senses":[{"glosses":["unrelated noun"]}]},
                     {"word":"maua","pos":"noun","senses":[{"glosses":["plural of ua (flowers)"],"tags":["form-of","plural"],"form_of":[{"word":"ua"}]}]},
                     {"word":"Rehema","pos":"name","senses":[{"glosses":["personal name"]}]},
                     {"word":"picha","pos":"noun","senses":[{"glosses":["picture","image"]}]}]
            source.write_text("".join(json.dumps(dict(row,lang_code="sw"))+"\n" for row in entries),encoding="utf8")
            b=source.read_bytes()
            spec=dict(kind="jsonl",code="sw",bytes=len(b),sha256=hashlib.sha256(b).hexdigest(),url="https://example.invalid",revision="fixture",license="fixture")
            with patch.object(db,"packs",return_value={"fixture":spec}):
                self.assertEqual(db.build("fixture",source,root),5)
                rows=swahili_lexical_context("Nilichora maua. Rehema aliichora picha.",root=root)
                self.assertEqual([r[0] for r in rows],["possible-finite-stem","exact-lexical-senses","possible-finite-stem","exact-lexical-senses"])
                self.assertIn("draw OR paint",rows[0][2]);self.assertIn("flowers",rows[1][2])
                self.assertIn("chora (verb)",rows[2][2]);self.assertNotIn("unrelated noun",str(rows))
                self.assertNotIn("personal name",str(rows))
                self.assertEqual(rows[0][3:],(("https://example.invalid",),("fixture",),("fixture",)))
                with patch("deepthort_local.translation_reference_parallel.examples",return_value=[]):
                    candidates=contextual_reference_candidates("Nilichora maua.","sw","en",root=root)
                self.assertTrue(any(r[0]=="exact-lexical-senses" and r[1]=="maua" for r in candidates))
                self.assertEqual(swahili_lexical_context("Unknown.",root=root),())
    def test_derived_verb_senses_are_not_discarded_or_crowded_out(self):
        import json
        from deepthort_local.translation_reference_specialist_morph import swahili_lexical_context
        with tempfile.TemporaryDirectory() as p:
            root=Path(p);source=root/'fixture.source'
            entries=[{"word":word,"pos":"noun","senses":[{"glosses":[gloss]}]} for word,gloss in
                     (("kalamu","pen"),("meza","table"),("viti","chairs"),("vitabu","books"))]
            entries.extend([
                {"word":"fungua","pos":"verb","senses":[
                    {"glosses":["Conversive form of -funga: to open, to unfasten"],"tags":["conversive","form-of"],"form_of":[{"word":"-funga","extra":"to open, to unfasten"}]},
                    {"glosses":["to give birth"],"tags":["euphemistic"]},
                    {"glosses":["bare inflection"],"tags":["form-of"],"form_of":[{"word":"-funga"}]}]},
                {"word":"funga","pos":"verb","senses":[{"glosses":["to close","to fasten"]}]}
            ])
            source.write_text("".join(json.dumps(dict(row,lang_code="sw"))+"\n" for row in entries),encoding="utf8")
            b=source.read_bytes()
            spec=dict(kind="jsonl",code="sw",bytes=len(b),sha256=hashlib.sha256(b).hexdigest(),url="https://example.invalid",revision="fixture",license="fixture")
            with patch.object(db,"packs",return_value={"fixture":spec}):
                self.assertEqual(db.build("fixture",source,root),6)
                rows=swahili_lexical_context("Kalamu, meza, viti na vitabu. Nilifungua dirisha. Nilifunga mlango.",root=root)
                evidence={row[1]:row[2] for row in rows}
                self.assertEqual(len(rows),4)
                self.assertIn("to open",evidence["Nilifungua"])
                self.assertIn("give birth (euphemistic)",evidence["Nilifungua"])
                self.assertNotIn("bare inflection",evidence["Nilifungua"])
                self.assertIn("to close",evidence["Nilifunga"])
    def test_negative_past_short_object_stem_evidence(self):
        import json
        from deepthort_local.translation_reference_specialist_morph import swahili_lexical_context
        with tempfile.TemporaryDirectory() as p:
            root=Path(p);source=root/'fixture.source'
            entries=[{"word":"pa","pos":"verb","senses":[{"glosses":["to give"]}]},
                     {"word":"wageni","pos":"noun","senses":[{"glosses":["guests"]}]}]
            source.write_text("".join(json.dumps(dict(row,lang_code="sw"))+"\n" for row in entries),encoding="utf8")
            b=source.read_bytes()
            spec=dict(kind="jsonl",code="sw",bytes=len(b),sha256=hashlib.sha256(b).hexdigest(),url="https://example.invalid",revision="fixture",license="fixture")
            with patch.object(db,"packs",return_value={"fixture":spec}):
                self.assertEqual(db.build("fixture",source,root),2)
                rows=swahili_lexical_context("Hakuwapa wageni vitabu.",root=root)
                evidence={row[1]:row[2] for row in rows}
                self.assertIn("Possible past negative predicate",evidence["Hakuwapa"])
                self.assertIn("pa (verb): to give",evidence["Hakuwapa"])
                self.assertIn("guests",evidence["wageni"])
if __name__=='__main__':unittest.main()
