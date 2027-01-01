"""PARGRAM lookup must preserve published label provenance and grammar limits."""
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from deepthort_local import translation_reference_classical as classical
from deepthort_local import translation_reference_malagasy as pargram
from deepthort_local.translation_neural import contextual_reference_candidates

class MalagasyReference(TestCase):
    def test_full_index_exact_bidirectional_lexical_labels(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp);base=root/"classical-lexica"/pargram.NAME
            base.mkdir(parents=True);(base/"grammar").mkdir();(base/"morphology").mkdir()
            files={
                "grammar/malagasy-noun-lex.lfg":'MALAGASY NOUN LEXICON (1.0)\n"Rules"\nvato !N XLE @(INANIM-CN stone)\n   @NO-HA-NOMINALIZATION.\n\nvoa !N XLE @(INANIM-CN seed_or_fruit).\n',
                "grammar/malagasy-indeclinable-lex.lfg":'tsy NEG * @(PRED tsy);\n ETC.\n',
                "morphology/malagasy-nouns.txt":'LEXICON ListedNounRoots\n<"@U.ACT.AN@" {vato}> StrongSuff; ! stone\n',
                "LICENSE":"Synthetic licence marker","INDEX-LICENSE.txt":"Synthetic derived notice"}
            for path,content in files.items():(base/path).write_text(content,encoding="utf8")
            spec=dict(classical.sources()[pargram.NAME])
            spec.update(files={x:{"bytes":(base/x).stat().st_size,"sha256":hashlib.sha256((base/x).read_bytes()).hexdigest()} for x in files if x!="INDEX-LICENSE.txt"},
                        counts={"grammar/malagasy-noun-lex.lfg":2,"grammar/malagasy-indeclinable-lex.lfg":1,"morphology/malagasy-nouns.txt":1},expected_labels=2)
            (base/"INDEX-LICENSE.txt").write_bytes(classical._malagasy_notice(spec))
            with patch.object(classical,"sources",return_value={pargram.NAME:spec}):
                self.assertEqual(classical.build(pargram.NAME,root,reserve_bytes=0)["labelled_entries"],2)
                self.assertEqual(pargram.lookup("vato",root)[0]["source_labels"],["stone"])
                self.assertEqual(pargram.lookup("stone",root,reverse=True)[0]["form"],"vato")
                self.assertEqual(pargram.lookup("tsy",root)[0]["source_labels"],[])
                self.assertEqual(pargram.lookup("tsy",root,reverse=True),[])
                self.assertEqual(classical.lookup("mg","vato",root),[])
                self.assertIn("stone",pargram.hint("mg","vato",root))
                self.assertEqual(pargram.hint("fr","vato",root),"")
                self.assertEqual(pargram.lookup("vato",root)[0]["source_line"],3)
                self.assertEqual(pargram.lookup("vatony",root),[])
                self.assertIn(("lexical","vato","stone"),[r[:3] for r in contextual_reference_candidates("vato tsara","mg","en",root=root)])
                self.assertEqual(pargram.candidates("tsy",root),())
                self.assertIn(("lexical","stone","vato"),[r[:3] for r in contextual_reference_candidates("stone", "en", "mg", root=root)])


    def test_indexed_lexical_context_and_actor_hypothesis(self):
        from deepthort_local import translation_reference_db as db
        from deepthort_local.translation_neural import initial_contextual_candidates
        def row(head,gloss):
            return {"head":head,"data":{"source_format":"dictionary-gloss","glosses":[gloss]},
                    "source":"synthetic source","revision":"fixture","license":"fixture"}
        data={"vidy":[row("vidy","verb; to buy; ; ; noun; price; value")],
              "trano":[row("trano","noun; house")],"vato":[row("vato","noun; rock, stone")]}
        with patch.object(db,"lookup",side_effect=lambda c,t,r,**kw:data.get(t,[])) as retrieve:
            entries=pargram.indexed_lexical_context("Nividy trano efatra i Rabe.")
            self.assertEqual(entries[0][0:2],("possible-actor-root","Nividy"))
            self.assertIn("verb; to buy",entries[0][2])
            self.assertIn(("indexed-lexical","trano","noun; house"),[x[:3] for x in entries])
            self.assertEqual(pargram.counted_noun_evidence("Nahita trano efatra aho."),(("trano",4,"house"),))
            self.assertEqual(pargram.counted_noun_evidence("Nahita vato efatra aho."),())
            self.assertTrue(all(c.kwargs["only_pack"]==pargram._DICTIONARY_PACK for c in retrieve.call_args_list))
        with patch("deepthort_local.translation_neural.contextual_reference_candidates",return_value=entries):
            self.assertEqual(initial_contextual_candidates("Nividy trano efatra i Rabe.","mg","en",("mg",)),entries)
            self.assertEqual(initial_contextual_candidates("Nividy trano efatra i Rabe.","mg","en",("mg","sw")),())
            tentative=initial_contextual_candidates("Nividy trano efatra i Rabe.","mg","en",("mg","tdx","skg","xmv"))
            self.assertTrue(tentative)
            self.assertTrue(all(r[0].startswith("possible-standard-Malagasy-") for r in tentative))

    def test_possible_present_form_preserves_uncertain_dictionary_pos(self):
        with patch.object(pargram,"_indexed_glosses",side_effect=lambda term,root: [
            ({"source":"fixture","revision":"1","license":"fixture"},["noun; sing"])] if term=="mihira" else []):
            rows=pargram.indexed_lexical_context("Nihira tamin'ny alina.")
            self.assertEqual(rows[0][:2],("possible-tense-headword","Nihira"))
            self.assertIn("mihira",rows[0][2])
            self.assertIn("noun; sing",rows[0][2])
