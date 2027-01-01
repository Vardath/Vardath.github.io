"""Reference index unit tests; these do not count as translation acceptance."""
from contextlib import closing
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

    def test_unspaced_burmese_compounds_from_actual_index(self):
        self.spec["code"]="my"
        rows=[{"word":"စာအုပ်","lang_code":"my","pos":"noun","senses":[{"glosses":["book"]}]},
              {"word":"မီးဖို","lang_code":"my","pos":"noun","senses":[{"glosses":["stove"]}]}]
        self.source.write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows),encoding="utf8")
        self.spec.update(bytes=self.source.stat().st_size,sha256=hashlib.sha256(self.source.read_bytes()).hexdigest())
        ref.build("fixture",self.source,self.root)
        source="စာအုပ်ကိုမီးဖိုနားမှာထားပါ။"
        self.assertEqual(ref._myanmar_dictionary_forms(source,self.root),["စာအုပ်","မီးဖို"])
        hint=ref.translation_hint("my",source,self.root)
        self.assertIn("book",hint)
        self.assertIn("stove",hint)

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
        with patch.object(ref,"translation_hint",side_effect=lambda c,s,**kw:original(c,s,self.root,**kw)):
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

    def test_idiom_lookup_requires_attested_label_and_exact_phrase(self):
        row={"head":"hold water","data":{"pos":"verb","senses":[{"glosses":["be convincing"],"tags":["idiomatic"]},{"glosses":["contain liquid"]}]},"source":"fixture","license":"test","revision":"test"}
        with patch.object(ref,"lookup",return_value=[row]):
            result=ref.reference_question('English idiom "hold water"',self.root)
            self.assertIn("be convincing",result)
            self.assertNotIn("contain liquid",result)
            self.assertIn("No matching",ref.reference_question('English idiom "held water"',self.root))
            self.assertIn("No matching",ref.reference_question('English proverb "hold water"',self.root))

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

    def test_normal_ai_setup_excludes_large_references(self):
        from deepthort_local.multimedia_profile import install_plan
        plan=install_plan(self.root,role_ok=lambda _:True,runtime_ok=True,media_ok=True,creative_ok=True,memory_ok=True,intelligence_ok=True,receptionist_ok=True,translator_ok=lambda _:True)
        self.assertEqual(plan,[])
        explicit=install_plan(self.root,role_ok=lambda _:True,runtime_ok=True,media_ok=True,creative_ok=True,memory_ok=True,intelligence_ok=True,receptionist_ok=True,translator_ok=lambda _:True,include_large_references=True)
        self.assertEqual(explicit,ref.setup_components(self.root))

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

    def test_reverse_target_gloss_with_provenance(self):
        ref.build("fixture",self.source,self.root)
        self.assertEqual(ref.reverse_lookup("la","light",self.root)[0]["target_form"],"lumen")
        self.assertEqual(ref.reverse_lookup("la","light",self.root)[0]["source"],self.spec["url"])
        self.assertFalse(ref.reverse_lookup("la","luminous",self.root))
        self.assertFalse(ref.reverse_lookup("en","light",self.root))
        self.assertIn("lumen",ref.target_translation_hint("en","la","light",self.root))
        self.assertFalse(ref.target_translation_hint("fr","la","light",self.root))
        original=ref.target_translation_hint
        with patch.object(ref,"target_translation_hint",side_effect=lambda c,t,s,**kw:original(c,t,s,self.root,**kw)):
            self.assertIn("lumen",_lexical_review_hint("light",{"source_language":"en"},target="la"))

    def test_reverse_gloss_not_arbitrary_definition_word(self):
        self.assertEqual(list(ref._reverse_keys({"reverse_glosses":["a vessel that holds water"]})),[("a vessel that holds water","a vessel that holds water")])
        self.assertNotIn("water",[x[0] for x in ref._reverse_keys({"reverse_glosses":["a vessel that holds water"]})])
        self.assertIn(("railing","railing; handrail"),list(ref._reverse_keys({"reverse_glosses":["railing; handrail"]})))

    def test_existing_legacy_index_rebuilt_from_verified_source(self):
        canonical=self.root/"fixture.source"
        canonical.write_bytes(self.source.read_bytes())
        ref.build("fixture",canonical,self.root)
        index=self.root/"fixture.sqlite"
        from contextlib import closing
        with closing(sqlite3.connect(index)) as db,db:
            db.execute("DROP TABLE reverse_gloss")
            db.execute("UPDATE metadata SET v='1' WHERE k='schema'")
        self.assertTrue(ref.lookup("la","lumina",self.root))
        self.assertFalse(ref.reverse_lookup("la","light",self.root))
        self.assertEqual(ref.coverage(self.root)[0]["index_schema"],1)
        with self.assertRaisesRegex(ValueError,"upgrade"):
            ref.verify_index("fixture",self.root)
        self.assertEqual(ref.ensure_index("fixture",self.root),1)
        self.assertEqual(ref.verify_index("fixture",self.root),1)
        self.assertEqual(ref.reverse_lookup("la","light",self.root)[0]["forms"][0]["form"],"lumina")
        self.assertEqual(ref.coverage(self.root)[0]["index_schema"],2)
        self.assertGreater(ref.coverage(self.root)[0]["reverse_glosses"],0)
        self.assertEqual(canonical.read_bytes(),self.source.read_bytes())

    def test_failed_upgrade_preserves_legacy_index_and_source(self):
        canonical=self.root/"fixture.source"
        canonical.write_bytes(self.source.read_bytes())
        ref.build("fixture",canonical,self.root)
        index=self.root/"fixture.sqlite"
        from contextlib import closing
        with closing(sqlite3.connect(index)) as db,db:
            db.execute("DROP TABLE reverse_gloss")
            db.execute("UPDATE metadata SET v='1' WHERE k='schema'")
        before=index.read_bytes()
        with patch.object(ref.os,"replace",side_effect=PermissionError("open on Windows")):
            with self.assertRaises(PermissionError):ref.ensure_index("fixture",self.root)
        self.assertEqual(index.read_bytes(),before)
        self.assertEqual(canonical.read_bytes(),self.source.read_bytes())
        self.assertTrue(ref.lookup("la","lumina",self.root))

    def test_batch_reverse_queries_and_target_alias(self):
        self.spec["name"]="Latin"
        ref.build("fixture",self.source,self.root)
        hits=ref.reverse_lookup_many("la",["light","luminous","LIGHT"],self.root)
        self.assertEqual(hits["light"][0]["target_form"],"lumen")
        self.assertEqual(hits["luminous"],[])
        self.assertIn("lumen",ref.target_translation_hint("en","Latin","lights",self.root))

    def test_reverse_batch_across_multiple_packs(self):
        from unittest.mock import patch
        second=self.root/"second.jsonl"
        second.write_text(json.dumps({"word":"lux","lang_code":"la","senses":[{"glosses":["light"]}]})+"\n",encoding="utf8")
        spec2={**self.spec,"id":"second","bytes":second.stat().st_size,
               "sha256":hashlib.sha256(second.read_bytes()).hexdigest(),"url":"https://example.invalid/second.jsonl"}
        with patch.object(ref,"packs",return_value={"fixture":self.spec,"second":spec2}):
            ref.build("fixture",self.source,self.root)
            ref.build("second",second,self.root)
            hits=ref.reverse_lookup_many("la",["light","luminous"],self.root)
            self.assertEqual({row["target_form"] for row in hits["light"]},{"lumen","lux"})
            self.assertEqual(hits["luminous"],[])

    def test_direct_pair_never_invents_pivot(self):
        self.spec["name"]="Latin"
        record={"word":"lumen","lang_code":"la","translations":[{"code":"fr","word":"lumière","sense":"light"},{"code":"de","word":"Licht","sense":"light"}]}
        self.source.write_text(json.dumps(record,ensure_ascii=False)+"\n",encoding="utf8")
        self.spec["sha256"]=hashlib.sha256(self.source.read_bytes()).hexdigest()
        self.spec["bytes"]=self.source.stat().st_size
        ref.build("fixture",self.source,self.root)
        hint=ref.target_translation_hint("la","French","lumen",self.root)
        self.assertIn("lumière",hint)
        self.assertNotIn("Licht",hint)
        self.assertNotIn("lumière",ref.target_translation_hint("la","German","lumen",self.root))
        self.assertFalse(ref.target_translation_hint("la","Swahili","lumen",self.root))

    def test_unimorph_source_separate_from_glosses_and_used_in_chat(self):
        data="lumen\tlumina\tN;NOM;PL\nlumen\tlumina\tN;ACC;PL\nbad line\n"
        source=self.root/"um.tsv";source.write_text(data,encoding="utf8")
        spec={"id":"um","kind":"unimorph","code":"la","name":"Latin",
              "bytes":source.stat().st_size,"sha256":hashlib.sha256(source.read_bytes()).hexdigest(),
              "url":"https://example.invalid/um.tsv","license":"fixture","revision":"test","attribution":"fixture"}
        with patch.object(ref,"packs",return_value={"um":spec}):
            self.assertEqual(ref.build("um",source,self.root),2)
            rows=ref.lookup("la","lumina",self.root,category="morphology")
            self.assertEqual({r["data"]["morphology"]["features"] for r in rows},{"N;NOM;PL","N;ACC;PL"})
            self.assertFalse(ref.lookup("la","lumina",self.root,category="senses"))
            self.assertFalse(ref.reverse_lookup("la","light",self.root))
            self.assertIn("N;NOM;PL",ref.morphology_hint("la","lumina",self.root))
            self.assertIn("N;ACC;PL",ref.reference_question("Inflection of 'lumina' in Latin?",self.root))
            original=ref.morphology_hint
            with patch.object(ref,"morphology_hint",side_effect=lambda c,s,**kw:original(c,s,self.root,**kw)):
                self.assertIn("N;NOM;PL",_lexical_review_hint("lumina",{"source_language":"la"},target="en"))

    def test_short_action_not_crowded_out_by_long_nouns(self):
        # Synthetic dictionary fixture, unrelated to acceptance sentences.
        words=[('elephantine','noun','large animal'),('bookshelves','noun','shelves'),('sculptures','noun','statues'),('windowsills','noun','ledges'),('curtains','noun','drapes'),('sat','verb','sit in the past')]
        def hits(code,form,*args,**kwargs):
            for word,pos,meaning in words:
                if word==form:return [{'head':word,'source':'https://example.invalid/'+('x'*150),'data':{'pos':pos,'senses':[{'glosses':[meaning,'alternative meaning','third meaning']}]}}]
            return []
        with patch.object(ref,'lookup',side_effect=hits):
            hint=ref.translation_hint('xx','elephantine bookshelves sculptures windowsills curtains sat',self.root,max_chars=800)
            self.assertIn('sit in the past',hint)
            self.assertIn('drapes',hint)
            self.assertIn('statues',hint)

class ExpandedMorphologyFormats(TestCase):
    def test_preserves_lexical_layout_and_variety(self):
        cases=[
            ("unimorph", "tapa\ttavat\tN;NOM;PL\n", "tavat", None),
            ("unimorph-leading-empty", "\txwardin\txwem\t1;IND;PROG;PRS;SG;V\n", "xwem", None),
            ("unimorph-derivations", "peru\tperuke\tN:N\t-ke\n", "peruke", "-ke"),
            ("unimorph-segmentations", "muodostaa\tmuodostan\tV;ACT;PRS\tmuodosta|n\n", "muodostan", "muodosta|n"),
            ("unimorph-ckb-context", "lemma,surface,latin,latin2,N,N,annotated,quoted context,3,one,two\n", "surface", None)
        ]
        with TemporaryDirectory() as tmp:
            for layout,line,form,detail in cases:
                with self.subTest(layout=layout):
                    p=Path(tmp)/"source";p.write_text(line,encoding="utf8")
                    rows=list(ref._records(p,{"url":"https://example.invalid/data","kind":"unimorph","source_format":layout,"variant":"specific source variety"}))
                    self.assertEqual(len(rows),1)
                    head,forms,data=rows[0]
                    self.assertEqual(forms,[form])
                    self.assertEqual(data["morphology"]["source_variety_or_file"],"specific source variety")
                    if detail:self.assertEqual(data["morphology"]["source_annotation"],detail)
                    if layout=="unimorph-ckb-context":self.assertEqual(data["morphology"]["source_columns"][7],"quoted context")

    def test_pinned_zip_morphology_full_count(self):
        import zipfile
        raw="अंशक\tअंशकम्\tN;ACC;SG;MASC\nअंशक\tअंशकस्य\tN;GEN;SG;MASC\n".encode()
        with TemporaryDirectory() as tmp:
            root=Path(tmp);p=root/"source.zip"
            with zipfile.ZipFile(p,"w",compression=zipfile.ZIP_DEFLATED) as z:z.writestr("san2",raw)
            spec={"id":"san","kind":"unimorph","code":"sa","name":"Sanskrit","bytes":p.stat().st_size,
                  "sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"url":"https://example.invalid/source.zip",
                  "zip_member":"san2","uncompressed_bytes":len(raw),"expected_entries":2,"license":"fixture","revision":"test"}
            with patch.object(ref,"packs",return_value={"san":spec}):
                self.assertEqual(ref.build("san",p,root),2)
                self.assertEqual(ref.lookup("sa","अंशकम्",root,category="morphology")[0]["data"]["morphology"]["lemma"],"अंशक")
                spec["expected_entries"]=3
                (root/"san.sqlite").unlink()
                with self.assertRaisesRegex(ValueError,"Incomplete reference index"):ref.build("san",p,root)

class ThaiSourceBoundaryTests(TestCase):
    def test_thai_native_tokens_and_phrases_never_arbitrary_fragments(self):
        # Distinct lexical cases, not a stored acceptance translation.
        source='แมวตัวใหญ่ วิ่งเร็ว'
        with patch('deepthort_local.translation_reference_thai_runtime.tokenize',
                   side_effect=[['แมว','ตัว','ใหญ่'],['วิ่ง','เร็ว']]),patch.object(ref,'lookup',return_value=[]) as lookup:
            ref.translation_hint('th',source)
        queried={call.args[1] for call in lookup.call_args_list}
        self.assertTrue({'แมว','ตัว','ใหญ่','วิ่ง','เร็ว','แมวตัวใหญ่','วิ่งเร็ว'}<=queried)
        self.assertNotIn('วต',queried)
        self.assertNotIn('ใหญ่วิ่ง',queried)
    def test_thai_without_tokenizer_only_exact_spans(self):
        with patch('deepthort_local.translation_reference_thai_runtime.tokenize',return_value=None),patch.object(ref,'lookup',return_value=[]) as lookup:
            ref.translation_hint('th','แมวตัวใหญ่ วิ่งเร็ว')
        self.assertEqual({call.args[1] for call in lookup.call_args_list},{'แมวตัวใหญ่','วิ่งเร็ว'})
    def test_thai_detailed_sources_degrade_without_false_boundaries(self):
        from deepthort_local import translation_reference_dbnary as dn,translation_reference_volubilis as v
        with patch('deepthort_local.translation_reference_thai_runtime.tokenize',return_value=None):
            self.assertEqual(dn._candidate_terms('th','แมวตัวใหญ่ วิ่งเร็ว'),['แมวตัวใหญ่','วิ่งเร็ว'])
        with patch('deepthort_local.translation_reference_thai_runtime.tokenize',return_value=['หนึ่ง','สอง','สาม','สี่','ห้า','หก','เจ็ด','แปด','เก้า']):
            terms=v._matched('th','หนึ่งสองสามสี่ห้าหกเจ็ดแปดเก้า',None)
            self.assertIn('หนึ่ง',terms[:4])
            self.assertIn('เก้า',terms[:4])

class RetaggedReferenceTests(TestCase):
    def test_legacy_null_code_index_rebuilds_from_verified_source(self):
        with TemporaryDirectory() as directory:
            root=Path(directory)
            raw="аԥсуа\t<ul><li>Abkhaz</li></ul>\n".encode("utf8")
            source=root/"fixture.source"
            source.write_bytes(raw)
            old={"id":"fixture","name":"Abkhaz","kind":"tsv","code":None,
                 "bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),
                 "url":"https://example.invalid/abkhaz.tsv","license":"fixture","revision":"test"}
            with patch.object(ref,"packs",return_value={"fixture":old}):
                self.assertEqual(ref.ensure_index("fixture",root),1)
                self.assertTrue(ref.lookup("Abkhaz","аԥсуа",root))
                self.assertEqual(ref.reverse_lookup("ab","Abkhaz",root),[])
            new={**old,"code":"ab","legacy_null_code":True}
            with patch.object(ref,"packs",return_value={"fixture":new}):
                self.assertEqual(ref.ensure_index("fixture",root),1)
                self.assertEqual(ref.verify_index("fixture",root),1)
                self.assertTrue(ref.lookup("ab","аԥсуа",root))
                self.assertEqual(ref.reverse_lookup("ab","Abkhaz",root)[0]["target_form"],"аԥсуа")
                self.assertEqual(ref.lookup("ru","аԥсуа",root),[])
                self.assertEqual(source.read_bytes(),raw)
            changed={**new,"revision":"wrong"}
            with patch.object(ref,"packs",return_value={"fixture":changed}):
                with self.assertRaisesRegex(ValueError,"metadata mismatch"):
                    ref.ensure_index("fixture",root)

    def test_unambiguous_language_codes_not_confused_with_unknown_varieties(self):
        packs={p["name"]:p for p in ref.packs().values() if p["kind"]=="tsv"}
        self.assertGreaterEqual(sum(bool(p.get("legacy_null_code")) for p in packs.values()),49)
        for name,code in {"Abkhaz":"ab","Aromanian":"rup","Tocharian A":"xto","Tocharian B":"txb","North Frisian":"frr","Zazaki":"zza","Vilamovian":"wym"}.items():
            self.assertEqual(packs[name]["code"],code)
        self.assertIsNone(packs["Proto-Indo-European"]["code"])
        self.assertIsNone(packs["Rwanda-Rundi"]["code"])

    def test_named_reconstruction_reverse_index_without_fabricating_language_code(self):
        with TemporaryDirectory() as directory:
            root=Path(directory)
            raw="*h₁éḱwos\t<ul><li>horse</li></ul>\n".encode("utf8")
            source=root/"fixture.source"
            source.write_bytes(raw)
            spec={"id":"fixture","name":"Proto-Indo-European","kind":"tsv","code":None,
                  "bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),
                  "url":"https://example.invalid/proto.tsv","license":"fixture","revision":"test"}
            with patch.object(ref,"packs",return_value={"fixture":spec}):
                ref.ensure_index("fixture",root)
                self.assertEqual(ref.reverse_lookup("Proto-Indo-European","horse",root)[0]["target_form"],"*h₁éḱwos")
                self.assertIn("Reconstructed forms",ref.reverse_lookup("proto-indo-european","horse",root)[0]["source_scope"])
                self.assertEqual(ref.reverse_lookup("ine","horse",root),[])
                # SQLite context transactions do not close their file handle.
                # Windows must release it before the atomic index replacement.
                with closing(sqlite3.connect(root/"fixture.sqlite")) as db, db:
                    db.execute("DELETE FROM metadata WHERE k='name_reverse_index'")
                    db.execute("DELETE FROM reverse_gloss")
                with patch.object(ref,"acquire",side_effect=AssertionError("No re-download")):
                    ref.ensure_index("fixture",root)
                self.assertEqual(ref.reverse_lookup("Proto-Indo-European","horse",root)[0]["target_form"],"*h₁éḱwos")
