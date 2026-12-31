import csv,hashlib,io,json,tarfile,unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from deepthort_local import translation_reference_cldf as c

class ComparativeReferenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.spec={"wold":{"repo":"test/repo","revision":"test","citation":"https://example.org/wold","license":"CC BY 4.0","counts":{"forms":2,"languages":2,"parameters":1,"borrowings":1},"files":{}}}
        p=patch.object(c,"sources",return_value=self.spec);p.start();self.addCleanup(p.stop)
        self.base=c._dir("wold",self.root);(self.base/"cldf").mkdir(parents=True)
        self.write("languages",["ID","Name","Glottocode","ISO639P3code"],[["A","Swahili","swah1253","swh"],["B","English","stan1293","eng"]])
        self.write("parameters",["ID","Name","Concepticon_ID","Concepticon_Gloss"],[["1","world","965","WORLD"]])
        self.write("forms",["ID","Language_ID","Parameter_ID","Form","Segments","Source","Value","original_script","etymological_note"],[["A1","A","1","dunia","d u n i a","1","dunia","","loan"],["B1","B","1","world","w o r l d","2","world","",""]])
        self.write("borrowings",["ID","Target_Form_ID","Source_languoid","Source_certain","Source_word"],[["B","A1","Arabic","yes","dunyā"]])
    def write(self,name,fields,rows):
        f=self.base/"cldf"/(name+".csv")
        with f.open("w",encoding="utf8",newline="") as out:
            w=csv.writer(out);w.writerow(fields);w.writerows(rows)
        self.spec["wold"]["files"]["cldf/"+f.name]={"bytes":f.stat().st_size,"sha256":hashlib.sha256(f.read_bytes()).hexdigest()}
    def test_full_forms_and_loan(self):
        r=c.build("wold",self.root,0)
        self.assertEqual(r["forms"],2);self.assertTrue(c.ready(self.root))
        hit=c.lookup("sw","dunia",self.root)[0]
        self.assertEqual(hit["concept"],"WORLD")
        self.assertEqual(hit["loanword_relations"][0]["Source_languoid"],"Arabic")
        self.assertFalse(c.lookup("en","dunia",self.root))
        self.assertEqual(c.lookup("en","world",self.root,category="concept")[0]["form"],"world")
        self.assertIn("not exact translation",c.hint("sw","dunia",self.root,max_chars=1500))
    def test_verified_catalogue_names_and_target_concepts(self):
        self.assertIsNone(c.named_language("Swahili",self.root))
        c.build("wold",self.root,0)
        self.assertEqual(c.named_language("Swahili",self.root),("Swahili","swh"))
        self.assertIsNone(c.named_language("Swah",self.root))
        self.assertIsNone(c.named_language("Swahili and upload it",self.root))
        self.assertIn("dunia",c.target_concept_hint("sw","world",self.root,max_chars=1500))
        self.assertIn("not ordinary spelling",c.target_concept_hint("sw","world",self.root,max_chars=1500))

    def test_additional_comparative_packs_retrieved_with_historical_scope(self):
        # Use the same source-shaped synthetic fixture to prove newly added
        # catalogs are actually queried, not merely acquired.
        from shutil import copytree
        for name in ("ids","lsi","polyglottaafricana"):
            self.spec[name]={**self.spec["wold"],
                            "citation":"https://example.org/"+name}
            copytree(self.base,c._dir(name,self.root))
            c.build(name,self.root,0)
        hits=c.lookup("sw","dunia",self.root)
        self.assertEqual({hit["dataset"] for hit in hits},{"ids","lsi","polyglottaafricana"})
        historical=next(hit for hit in hits if hit["dataset"]=="lsi")
        self.assertIn("historical",historical["historical_scope"])
        qualified=c.lookup("polyglottaafricana:A","dunia",self.root)
        self.assertEqual(len(qualified),1)
        self.assertEqual(qualified[0]["dataset"],"polyglottaafricana")
        self.assertEqual(qualified[0]["historical_variety_id"],"A")
        self.assertIn("1854",qualified[0]["historical_scope"])
        self.assertEqual(c.lookup("en","world",self.root,category="concept")[0]["form"],"world")
        self.assertIn("not current usage",c.hint("sw","dunia",self.root,max_chars=2000))
        self.assertEqual(c.named_language("Swahili",self.root),("Swahili","swh"))
    def test_abvd_cognates_and_source_dialect(self):
        self.spec["abvd"]={"repo":"test/repo","revision":"test","citation":"https://example.org/abvd","license":"CC BY 4.0","counts":{"forms":2,"languages":2,"parameters":1,"cognates":1,"contributions":2},"files":{}}
        self.base=c._dir("abvd",self.root);(self.base/"cldf").mkdir(parents=True)
        def write(name,fields,rows):
            f=self.base/"cldf"/(name+".csv")
            with f.open("w",encoding="utf8",newline="") as out:
                w=csv.writer(out);w.writerow(fields);w.writerows(rows)
            self.spec["abvd"]["files"]["cldf/"+f.name]={"bytes":f.stat().st_size,"sha256":hashlib.sha256(f.read_bytes()).hexdigest()}
        write("languages",["ID","Name","Glottolog_Name","Glottocode","ISO639P3code"],[["A","Balinese A","Balinese","bali1278","ban"],["B","Balinese B","Balinese","bali1278","ban"]])
        write("parameters",["ID","Name","Concepticon_ID","Concepticon_Gloss"],[["1","hand","1277","HAND"]])
        write("forms",["ID","Language_ID","Parameter_ID","Form","Value","Contribution_ID","Cognacy"],[["A1","A","1","lima","lima","C1","1"],["B1","B","1","limə","limə","C2","1"]])
        write("cognates",["ID","Form_ID","Cognateset_ID"],[["1","A1","1"]])
        write("contributions",["ID","Name","Description","Contributor"],[["C1","Balinese A","recorded dialect","Scholar"],["C2","Balinese B","other dialect","Scholar"]])
        counts=c.build("abvd",self.root,0)
        self.assertEqual((counts["cognates"],counts["contributions"]),(1,2))
        hit=c.lookup("abvd:A","hand",self.root,category="concept")[0]
        self.assertEqual(hit["source_variety"],"Balinese A")
        self.assertEqual(hit["cognate_records"][0]["Cognateset_ID"],"1")
        self.assertEqual(hit["contribution"]["Description"],"recorded dialect")
        self.assertFalse(c.lookup("abvd:B","lima",self.root))
        self.assertEqual(c.lookup("abvd:B","hand",self.root,category="concept")[0]["form"],"limə")
        self.assertEqual(c.named_language("Balinese",self.root),("Balinese","ban"))
        self.assertIn('"source_variety":"Balinese A"',c.source_question('What does "lima" mean in Balinese A?',self.root))
        self.assertFalse(c.source_question('What does "lima" mean in Balinese?',self.root))

    def test_acd_reconstructed_and_etymological_evidence(self):
        self.spec["acd"]={"repo":"test/repo","revision":"test","citation":"https://example.org/acd","license":"CC BY 4.0",
                           "counts":{"forms":2,"languages":2,"parameters":1,"cognates":1,"cognatesets":1,"etyma":1,"borrowings":1,"cf":1,"cfitems":1},"files":{}}
        self.base=c._dir("acd",self.root);(self.base/"cldf").mkdir(parents=True)
        def write(name,fields,rows):
            f=self.base/"cldf"/(name+".csv")
            with f.open("w",encoding="utf8",newline="") as out:
                w=csv.writer(out);w.writerow(fields);w.writerows(rows)
            self.spec["acd"]["files"]["cldf/"+f.name]={"bytes":f.stat().st_size,"sha256":hashlib.sha256(f.read_bytes()).hexdigest()}
        write("languages",["ID","Name","Glottocode","ISO639P3code","Is_Proto"],[["A","Modern","modern123","ban","false"],["P","Proto","proto123","","true"]])
        write("parameters",["ID","Name","Concepticon_ID","Concepticon_Gloss"],[["1","hand","",""]])
        write("forms",["ID","Language_ID","Parameter_ID","Form","Value","Doubt"],[["A1","A","1","lima","lima","false"],["P1","P","1","lima","*lima","true"]])
        write("cognates",["ID","Form_ID","Cognateset_ID","Doubt"],[["1","P1","CS1","true"]])
        write("cognatesets",["ID","Name","Etymon_ID"],[["CS1","Proto *lima","E1"]])
        write("etyma",["ID","Name","Description"],[["E1","*lima","hand"]])
        write("borrowings",["ID","Target_Form_ID","Source_Form_ID"],[["B1","P1","A1"]])
        write("cf",["ID","Name","Category"],[["C1","comparison","root"]])
        write("cfitems",["ID","Cfset_ID","Form_ID"],[["C1-1","C1","P1"]])
        self.assertEqual(c.build("acd",self.root,0)["etyma"],1)
        r=c.lookup("acd:P","hand",self.root,category="concept")[0]
        self.assertTrue(r["reconstructed"])
        self.assertEqual(r["doubt"],"true")
        self.assertEqual(r["cognate_records"][0]["etymon"]["Name"],"*lima")
        self.assertEqual(r["comparisons"][0]["comparison"]["Category"],"root")
        self.assertEqual(r["loanword_relations"][0]["Source_Form_ID"],"A1")
        self.assertFalse(c.lookup("acd:A","*lima",self.root))
        self.assertIsNone(c.named_language("Proto",self.root))
        self.assertEqual(c.lookup("acd:P","*lima",self.root)[0]["original"],"*lima")
        self.assertIn('"reconstructed":true',c.source_question('What does "*lima" mean in Proto?',self.root))
        self.assertFalse(c.source_question('What does "lima" mean in Modern?',self.root))

    def test_northeuralex_original_orthography_and_ipa(self):
        self.spec["northeuralex"]={"repo":"test/repo","revision":"test","citation":"https://example.org/northeuralex","license":"CC-BY-4.0","counts":{"forms":1,"languages":1,"parameters":1},"files":{}}
        self.base=c._dir("northeuralex",self.root);(self.base/"cldf").mkdir(parents=True)
        def write(name,fields,rows):
            f=self.base/"cldf"/(name+".csv")
            with f.open("w",encoding="utf8",newline="") as out:
                w=csv.writer(out);w.writerow(fields);w.writerows(rows)
            self.spec["northeuralex"]["files"]["cldf/"+f.name]={"bytes":f.stat().st_size,"sha256":hashlib.sha256(f.read_bytes()).hexdigest()}
        write("languages",["ID","Name","Glottocode","ISO639P3code"],[["fin","Finnish","finn1318","fin"]])
        write("parameters",["ID","Name","Concepticon_ID","Concepticon_Gloss"],[["E","eye","1248","EYE"]])
        write("forms",["ID","Language_ID","Parameter_ID","Form","Value","Segments"],[["F1","fin","E","silmæ","silmä","s i l m æ"]])
        self.assertEqual(c.build("northeuralex",self.root,0)["forms"],1)
        hit=c.lookup("northeuralex:fin","silmä",self.root)[0]
        self.assertEqual((hit["form"],hit["original"],hit["concept"]),("silmæ","silmä","EYE"))
        self.assertIn("not verified",hit["comparative_scope"])
        self.assertEqual(c.lookup("fin","eye",self.root,category="concept")[0]["original"],"silmä")
        self.assertFalse(c.lookup("eng","silmä",self.root))

    def test_transnewguinea_qualified_variety_lookup(self):
        from shutil import copytree
        self.spec["transnewguineaorg"]={**self.spec["wold"],
             "citation":"https://example.org/transnewguineaorg"}
        copytree(self.base,c._dir("transnewguineaorg",self.root))
        # A publisher ID can also be another variety's ISO or normalized
        # name. Qualified lookup must match only the exact source ID.
        base=c._dir("transnewguineaorg",self.root)
        f=base/"cldf/languages.csv"
        with f.open("a",encoding="utf8",newline="") as out:
            csv.writer(out).writerow(["C","A","test1234","A"])
        f2=base/"cldf/forms.csv"
        with f2.open("a",encoding="utf8",newline="") as out:
            csv.writer(out).writerow(["C1","C","1","dunia","d u n i a","3","dunia","",""])
        self.spec["transnewguineaorg"]={**self.spec["transnewguineaorg"],"counts":{**self.spec["transnewguineaorg"]["counts"],"languages":3,"forms":3},"files":dict(self.spec["transnewguineaorg"]["files"])}
        for path in (f,f2):
            self.spec["transnewguineaorg"]["files"]["cldf/"+path.name]={"bytes":path.stat().st_size,"sha256":hashlib.sha256(path.read_bytes()).hexdigest()}
        c.build("transnewguineaorg",self.root,0)
        hit=c.lookup("transnewguineaorg:A","dunia",self.root)[0]
        self.assertEqual((hit["source_variety"],hit["variety_id"],hit["concept"]),("Swahili","A","WORLD"))
        self.assertIn("not a full dictionary",hit["comparative_scope"])
        self.assertEqual({h["variety_id"] for h in c.lookup("transnewguineaorg:A","dunia",self.root)},{"A"})
        self.assertFalse(c.lookup("transnewguineaorg:B","dunia",self.root))
        self.assertEqual(c.lookup("sw","world",self.root,category="concept")[0]["form"],"dunia")
        self.assertIn("source_reference",c.source_question('What does "dunia" mean in transnewguineaorg:A?',self.root))
        self.assertEqual(c.named_language("Swahili",self.root),("Swahili","swh"))

    def test_bowernpny_cognates_and_qualified_forms(self):
        self.spec["bowernpny"]={"repo":"test/repo","revision":"test","citation":"https://example.org/bowernpny","license":"CC BY 4.0","counts":{"forms":1,"languages":1,"parameters":1,"cognates":1},"files":{}}
        self.base=c._dir("bowernpny",self.root);(self.base/"cldf").mkdir(parents=True)
        def write(name,fields,rows):
            f=self.base/"cldf"/(name+".csv")
            with f.open("w",encoding="utf8",newline="") as out:
                w=csv.writer(out);w.writerow(fields);w.writerows(rows)
            self.spec["bowernpny"]["files"]["cldf/"+f.name]={"bytes":f.stat().st_size,"sha256":hashlib.sha256(f.read_bytes()).hexdigest()}
        write("languages",["ID","Name","Glottocode","ISO639P3code"],[["A","Fixture Australian variety","test1234","abc"]])
        write("parameters",["ID","Name","Concepticon_ID","Concepticon_Gloss"],[["1","hand","1277","HAND"]])
        write("forms",["ID","Language_ID","Parameter_ID","Form","Value","Source"],[["F1","A","1","normalized-form","original-form","FixtureSource"]])
        write("cognates",["ID","Form_ID","Cognateset_ID","Doubt"],[["C1","F1","FixtureSet","true"]])
        self.assertEqual(c.build("bowernpny",self.root,0)["cognates"],1)
        hit=c.lookup("bowernpny:A","original-form",self.root)[0]
        self.assertEqual(hit["form"],"normalized-form")
        self.assertEqual(hit["cognate_records"][0]["Doubt"],"true")
        self.assertEqual(hit["source_reference"],"FixtureSource")
        self.assertIn("Pama-Nyungan",hit["comparative_scope"])
        self.assertFalse(c.lookup("bowernpny:B","original-form",self.root))

    def test_american_reconstruction_keeps_original_and_source(self):
        self.spec["lionnetyotonahua"]={**self.spec["wold"],"citation":"https://example.org/lionnetyotonahua","counts":{"forms":1,"languages":2,"parameters":1},"files":{}}
        base=c._dir("lionnetyotonahua",self.root);(base/"cldf").mkdir(parents=True)
        rows={"languages":(["ID","Name","Glottocode","ISO639P3code"],[["ProtoFixture","Proto Fixture","",""],["NoForms","Metadata Only","meta1234","abc"]]),
              "parameters":(["ID","Name","Concepticon_ID","Concepticon_Gloss"],[["1","hand","1277","HAND"]]),
              "forms":(["ID","Language_ID","Parameter_ID","Form","Value","Source"],[["F1","ProtoFixture","1","*mumu","*múmu","FixtureSource"]])}
        for name,(columns,items) in rows.items():
            p=base/"cldf"/(name+".csv")
            with p.open("w",encoding="utf8",newline="") as out:
                w=csv.writer(out);w.writerow(columns);w.writerows(items)
            self.spec["lionnetyotonahua"]["files"]["cldf/"+p.name]={"bytes":p.stat().st_size,"sha256":hashlib.sha256(p.read_bytes()).hexdigest()}
        c.build("lionnetyotonahua",self.root,0)
        hit=c.lookup("lionnetyotonahua:ProtoFixture","*múmu",self.root)[0]
        self.assertEqual(hit["form"],"*mumu")
        self.assertEqual(hit["source_reference"],"FixtureSource")
        self.assertTrue(hit["reconstructed"])
        self.assertIsNone(c.named_language("Metadata Only",self.root))
        self.assertFalse(c.lookup("lionnetyotonahua:NoForms","hand",self.root,category="concept"))
        self.assertIn("not a full dictionary",hit["comparative_scope"])
        self.assertIn("reconstructed",c.source_question('What does "*múmu" mean in lionnetyotonahua:ProtoFixture?',self.root))

    def test_regional_extra_preserves_source_and_reconstruction(self):
        name="aaleykusunda"
        self.spec[name]={**self.spec["wold"],"citation":"https://example.org/fixture","counts":{"forms":1,"languages":1,"parameters":1},"files":{}}
        base=c._dir(name,self.root);(base/"cldf").mkdir(parents=True)
        rows={"languages":(["ID","Name","Glottocode","ISO639P3code","Location","Remark"],[["ProtoFixture","Proto Fixture","","","Nepal","a"*400]]),
              "parameters":(["ID","Name","Concepticon_ID","Concepticon_Gloss"],[["1","eye","1248","EYE"]]),
              "forms":(["ID","Language_ID","Parameter_ID","Form","Value","Phonemic","Source"],[["F","ProtoFixture","1","mumu","*múmu","mu.mu","FixtureSource"]])}
        for table,(columns,items) in rows.items():
            p=base/"cldf"/(table+".csv")
            with p.open("w",encoding="utf8",newline="") as out:
                w=csv.writer(out);w.writerow(columns);w.writerows(items)
            self.spec[name]["files"]["cldf/"+p.name]={"bytes":p.stat().st_size,"sha256":hashlib.sha256(p.read_bytes()).hexdigest()}
        c.build(name,self.root,0)
        hit=c.lookup(name+":ProtoFixture","*múmu",self.root)[0]
        self.assertTrue(hit["reconstructed"])
        self.assertEqual(hit["phonemic"],"mu.mu")
        self.assertEqual(hit["source_metadata"]["Remark"],"a"*400)
        self.assertEqual(c.lookup(name+":ProtoFixture","eye",self.root,category="concept")[0]["form"],"mumu")
        hint=c.hint(name+":ProtoFixture","*múmu",self.root,max_chars=1000)
        self.assertIn('"reconstructed":true',hint)
        self.assertIn("Nepal",hint)
        self.assertNotIn("a"*400,hint)
        self.assertFalse(c.lookup(name+":other","*múmu",self.root))

    def test_acquires_exact_git_export_bytes(self):
        rel="cldf/forms.csv"; path=self.base/rel
        original=path.read_bytes(); self.assertIn(b"\r\n",original)
        path.unlink()
        payload=io.BytesIO()
        with tarfile.open(fileobj=payload,mode="w:gz") as archive:
            info=tarfile.TarInfo("repo-test/"+rel);info.size=len(original)
            archive.addfile(info,io.BytesIO(original))
        class Response(io.BytesIO):
            def geturl(self):return "https://codeload.github.com/test/repo/tar.gz/test"
        with patch.object(c.urllib.request,"build_opener") as opener:
            opener.return_value.open.return_value=Response(payload.getvalue())
            c.acquire("wold",self.root,0)
        self.assertEqual(path.read_bytes(),original)
        self.assertEqual(c.build("wold",self.root,0)["forms"],2)
    def test_digest_failure(self):
        p=self.base/"cldf/forms.csv";p.write_bytes(p.read_bytes()+b"corrupt")
        with self.assertRaises(ValueError):c.build("wold",self.root,0)
        self.assertFalse(c.ready(self.root))

if __name__=="__main__":unittest.main()
