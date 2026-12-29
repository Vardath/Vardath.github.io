"""Reference index unit tests; these do not count as translation acceptance."""
import hashlib
import sqlite3
import os
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from deepthort_local import translation_reference_db as ref
from deepthort_local.book_translation import _lexical_review_hint


class ReferenceDatabase(TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.source=self.root/"source.jsonl"
        row={"word":"lumen","lang_code":"la","pos":"noun","forms":[{"form":"lumina","tags":["plural"]}],"sounds":[{"ipa":"/ˈluː.mɛn/"}],"etymology_text":"Example etymology","senses":[{"glosses":["light"],"synonyms":[{"word":"lux"}]}]}
        self.source.write_text(json.dumps(row)+"\n"+json.dumps({**row,"word":"other","lang_code":"en"})+"\n",encoding="utf8")
        self.spec={"id":"fixture","kind":"jsonl","code":"la","bytes":self.source.stat().st_size,"sha256":hashlib.sha256(self.source.read_bytes()).hexdigest(),"url":"https://example.invalid/data.jsonl","license":"fixture","revision":"test","attribution":"fixture"}
        self.addCleanup(patch.stopall)
        patch.object(ref,"packs",return_value={"fixture":self.spec}).start()

    def test_index_and_inflected_lookup(self):
        self.assertEqual(ref.build("fixture",self.source,self.root),1)
        row=ref.lookup("la","lumina",self.root)[0]
        self.assertEqual(row["head"],"lumen")
        self.assertEqual(row["data"]["sounds"][0]["ipa"],"/ˈluː.mɛn/")
        self.assertEqual(row["data"]["senses"][0]["synonyms"][0]["word"],"lux")
        self.assertEqual(row["source"],self.spec["url"])
        self.assertFalse(ref.lookup("en","other",self.root))
        self.assertFalse(ref.lookup("la","missing",self.root))

    def test_missing_pack_is_not_error(self):
        self.assertEqual(ref.lookup("la","lumen",self.root),[])
        self.assertEqual(ref.translation_hint("la","lumen",self.root),"")

    def test_corrupt_source_rejected(self):
        self.source.write_text("changed")
        with self.assertRaisesRegex(ValueError,"pinned"):
            ref.build("fixture",self.source,self.root)

    def test_hint_connected_to_book_translation(self):
        ref.build("fixture",self.source,self.root)
        original=ref.translation_hint
        with patch.object(ref,"translation_hint",side_effect=lambda c,s:original(c,s,self.root)):
            self.assertIn("light",_lexical_review_hint("lumina",{"source_language":"la"},target="en"))
            self.assertNotIn("light",_lexical_review_hint("lumina",{"source_language_candidates":["la","it"]},target="en"))
            self.assertNotIn("light",_lexical_review_hint("lumina",{"source_language":"it"},target="en"))

    def test_explicit_install_and_hypothetical(self):
        from deepthort_local import translation_specialist_dialog as dialog
        self.assertEqual(dialog.intent("Install translation reference library"),ref.PACK)
        self.assertIsNone(dialog.intent("What if I install translation reference library?"))
        self.assertEqual(dialog.checked_receipt(ref.PACK,ref.install_receipt(True))["packs"],1)

    def test_reference_question(self):
        self.spec["name"]="Latin"
        ref.build("fixture",self.source,self.root)
        answer=ref.reference_question("What is the etymology of 'lumen' in Latin?",self.root)
        self.assertIn("Example etymology",answer)
        self.assertIn("quoted data",answer)
        self.assertIn("no installed matching record",ref.reference_question("What does 'unknown' mean in Latin?",self.root))
        self.assertFalse(ref.reference_question("Let us discuss Latin grammar",self.root))

    def test_hint_retains_matching_morphology(self):
        ref.build("fixture",self.source,self.root)
        hint=ref.translation_hint("la","lumina",self.root)
        self.assertIn("possible_form_analyses",hint)
        self.assertIn("plural",hint)
        self.assertIn("part_of_speech",hint)
        self.assertLess(len(hint),3800)

    def test_missing_reference_setup_components_are_visible_and_ordered(self):
        from deepthort_local import translation_reference_full as full
        plan=ref.setup_components(self.root)
        self.assertEqual([p[1] for p in plan],[("--pair",ref.PACK),("--pair",full.PACK)])
        self.assertTrue(all(p[0]=="install_translation_specialist.py" for p in plan))

    def test_normal_ai_setup_includes_reference_plan(self):
        from deepthort_local.multimedia_profile import install_plan
        plan=install_plan(self.root,role_ok=lambda _:True,runtime_ok=True,media_ok=True,creative_ok=True,memory_ok=True,intelligence_ok=True,receptionist_ok=True)
        self.assertEqual(plan,ref.setup_components(self.root))

    def test_index_connection_closed_before_atomic_publish(self):
        # Windows forbids renaming an open SQLite DB. Check this explicitly
        # on all platforms, even if POSIX would allow the rename.
        connections=[]
        connect=sqlite3.connect
        replace=os.replace
        def track(*args,**kwargs):
            db=connect(*args,**kwargs);connections.append(db);return db
        def checked(src,dest):
            self.assertTrue(connections)
            for db in connections:
                with self.assertRaises(sqlite3.ProgrammingError):db.execute("SELECT 1")
            return replace(src,dest)
        with patch.object(ref.sqlite3,"connect",side_effect=track),patch.object(ref.os,"replace",side_effect=checked):
            self.assertEqual(ref.build("fixture",self.source,self.root),1)
            self.assertTrue(ref.lookup("la","lumina",self.root))
            for db in connections:
                with self.assertRaises(sqlite3.ProgrammingError):db.execute("SELECT 1")
