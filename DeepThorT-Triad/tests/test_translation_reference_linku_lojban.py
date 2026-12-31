import hashlib, io, tarfile, tempfile, unittest
from pathlib import Path
from unittest.mock import Mock, patch
from deepthort_local import translation_reference_linku as l, translation_reference_lojban as j, translation_reference_conlangs as c
from deepthort_local import translation_reference_db as db, book_translation as b

class ConlangReferences(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
        source,_=l._paths(self.root);source.parent.mkdir()
        files={
            "LICENSE":b"Attribution-ShareAlike 4.0 International",
            "data/words/akesi.toml":b'''id="akesi"
word="akesi"
usage_category="core"
source_language="Dutch"
[representations]
ucsur="U+F1901"
[translations]
definition="reptile, amphibian"
etymology="Dutch lizard"
commentary="discard commentary"
[pu_verbatim]
en="exclude quoted book"
''',
            "data/words/nonsense.toml":b'''id="nonsense"
word="nonsense"
usage_category="sandbox"
[translations]
definition="reptile"
''',
            "data/translations/words.csv":b"language,id,field,text\nes,akesi,definition,reptil\nes,akesi,etymology,lagarto\nes,akesi,commentary,discard translated commentary\n"
        }
        with tarfile.open(source,"w:gz") as archive:
            for name,data in files.items():
                info=tarfile.TarInfo("sona-"+l.REVISION+"/"+name);info.size=len(data);archive.addfile(info,io.BytesIO(data))
        p=patch.object(l,"SOURCE",{"bytes":source.stat().st_size,"sha256":hashlib.sha256(source.read_bytes()).hexdigest()});p.start();self.addCleanup(p.stop)
        root,_=j._paths(self.root);root.mkdir()
        pub=b"placed irrevocably in the public domain"
        cmavo=f"{'coi':<11}{'COI':<9}{'greetings':<42}vocative: hello"
        gismu=f"{' klama':<6}{'kla':<14}{'come':<20}{'':<22}x1 goes to x2 from x3 via x4 using x5"
        es=f"{' klama':<6}{'kla':<14}{'ir':<16}x1 va a x2 desde x3"
        lujvo="ba'armo'a".ljust(31)+"barna+morna: pattern of marks: x1 marks x2"
        files={"cmavo.txt":("header\n"+cmavo+"\n").encode(),
               "gismu.txt":("header\n"+gismu+"\n").encode(),
               "gismu_spanish.txt":("header\nheader\n\n"+es+"\n").encode(),
               "rafsi.txt":b"kla klama come\n",
               "NORALUJV.txt":("<html><pre>\n"+lujvo+"\n").encode(),
               "oblique_keywords.txt":b"klama2;destination\n",
               "public_domain.txt":pub}
        for name,data in files.items():(root/name).write_bytes(data)
        spec={name:("https://example.invalid/"+name,len(data),hashlib.sha256(data).hexdigest()) for name,data in files.items()}
        p=patch.object(j,"SOURCES",spec);p.start();self.addCleanup(p.stop)

    def test_linku_full_scope(self):
        self.assertEqual(l.build(self.root,0)["lexical_records"],2)
        self.assertTrue(l.ready(self.root))
        row=l.lookup(l.CODE,chr(0xf1901),self.root)[0]
        self.assertEqual(row["word"],"akesi")
        self.assertEqual(row["glosses"]["es"],"reptil")
        self.assertEqual(row["etymologies"]["es"],"lagarto")
        self.assertNotIn("discard",str(row))
        self.assertNotIn("book",row["glosses"])
        self.assertEqual(l.lookup(l.CODE,"reptile",self.root,True)[0]["word"],"akesi")
        self.assertEqual(c.named_language("sitelen pona",self.root),("Toki Pona",l.CODE))
        self.assertIn("reptile",db.reference_question('What does "akesi" mean in Toki Pona?',self.root))
        self.assertIn("akesi",l.hint(l.CODE,chr(0xf1901),self.root))
    def test_lojban_places_categories_and_draft(self):
        counts=j.build(self.root,0)
        self.assertEqual(sum(v for k,v in counts.items() if k!="gloss_links"),6)
        self.assertTrue(j.ready(self.root))
        self.assertIn("x5",j.lookup(j.CODE,"klama",self.root)[0]["definition"])
        self.assertEqual(j.lookup(j.CODE,"coi",self.root)[0]["selmaho"],"COI")
        self.assertEqual(j.lookup(j.CODE,"kla",self.root)[0]["root_word"],"klama")
        self.assertEqual(j.lookup(j.CODE,"destination",self.root,True)[0]["place"],2)
        self.assertEqual(j.lookup(j.CODE,"ir",self.root,True,gloss_language="es")[0]["word"],"klama")
        self.assertEqual(j.lookup(j.CODE,"ba'armo'a",self.root)[0]["section"],"lujvo-draft")
        self.assertIn("x5",db.reference_question('What does "klama" mean in Lojban?',self.root))
    def test_route_through_actual_translation(self):
        l.build(self.root,0);j.build(self.root,0)
        real_l=l.named_language;real_j=j.named_language
        with patch.object(l,"named_language",side_effect=lambda name:real_l(name,self.root)),patch.object(j,"named_language",side_effect=lambda name:real_j(name,self.root)):
            for lang,code,word,module in (("Toki Pona",l.CODE,"akesi",l),("Lojban",j.CODE,"klama",j)):
                self.assertEqual(b.inline_request(f"Translate from {lang} to English: {word}"),("English",word,lang))
                self.assertEqual(b.inline_request(f"Translate from English to {lang}: hello"),(lang,"hello","English"))
                client=Mock();client.chat.return_value='{"status":"draft","draft":"hello","note":""}'
                result_hint=module.hint(code,word,self.root)
                self.assertTrue(result_hint)
                with patch.object(module,"hint",return_value=result_hint),patch.object(b,"_specialist_receipt") as neural,patch.object(b,"_protected_names",return_value=[]),patch.object(b,"_translation_lookup",return_value=None):
                    status,draft,note=b._translate_fragment(client,"test","English","word",word,lambda:False,explicit_source=lang)
                    self.assertEqual(status,"uncertain");neural.assert_not_called()
                    self.assertIn(result_hint.strip(),client.chat.call_args.args[1])
    def test_tamper(self):
        source,_=l._paths(self.root);source.write_bytes(source.read_bytes()+b"x")
        with self.assertRaises(ValueError):l.build(self.root,0)
        base,_=j._paths(self.root);(base/"cmavo.txt").write_bytes(b"bad")
        with self.assertRaises(ValueError):j.build(self.root,0)

class KomusanReference(unittest.TestCase):
    def setUp(self):
        from deepthort_local import translation_reference_komusan as k
        self.k=k
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
        base,_=k._paths(self.root);base.mkdir()
        files={
            "README.md":b"CC0 1.0 Universal",
            "data-README.md":b"Author data",
            "dict.txt":"word: example\nclass: noun\ninfl: en (example)\nsense: example object\nen: model; sample (noun)\nes: muestra\n\nword: another\nclass: verb\nsense: compare\nen: compare\n".encode(),
            "extradict.txt":b"sense: candidate only\nen: invented\n",
        }
        for name,raw in files.items():(base/name).write_bytes(raw)
        spec={name:("https://example.invalid/"+name,len(data),hashlib.sha256(data).hexdigest()) for name,data in files.items()}
        p=patch.object(k,"SOURCES",spec);p.start();self.addCleanup(p.stop)

    def test_scope_and_reverse_languages(self):
        k=self.k
        self.assertEqual(k.build(self.root,0),{"published_entries":2,"gloss_links":4,"gloss_languages":2,"candidate_records":1})
        self.assertTrue(k.ready(self.root))
        self.assertEqual(k.lookup(k.CODE,"example",self.root)[0]["influences"],"en (example)")
        self.assertEqual(k.lookup(k.CODE,"muestra",self.root,True,gloss_language="es")[0]["word"],"example")
        self.assertFalse(k.lookup(k.CODE,"muestra",self.root,True))
        self.assertFalse(k.lookup(k.CODE,"invented",self.root,True))
        self.assertEqual(c.named_language("Komusan",self.root),("Komusan",k.CODE))
        self.assertIn("example object",c.hint(k.CODE,"example",self.root))
        self.assertIn("example object",db.reference_question('What does "example" mean in Komusan?',self.root))

    def test_tampered_source(self):
        k=self.k;base,_=k._paths(self.root)
        (base/"dict.txt").write_bytes(b"tampered")
        with self.assertRaises(ValueError):k.build(self.root,0)

if __name__=="__main__":unittest.main()

class LensiskuSnapshot(ConlangReferences):
    def test_modern_lojban_snapshot_with_historic_fallback(self):
        import json
        from deepthort_local import translation_reference_lensisku as lensisku
        j.build(self.root,0)
        source,index=lensisku._paths(self.root);source.parent.mkdir()
        rows=[
            {"word":"klama","word_type":"gismu","definition":"x1 goes to x2 from x3 via x4 using x5.","definition_id":7,"score":9,"gloss_keywords":[{"word":"go","meaning":"travel"}],"place_keywords":[{"word":"destination","meaning":"x2"}],"user":{"username":"not-linguistic-data"}},
            {"word":"flumo","word_type":"experimental gismu","definition":"An experimental definition.","definition_id":8,"score":1,"gloss_keywords":[{"word":"experimental","meaning":None}],"etymology":"Illustrative origin"}
        ]
        raw=json.dumps(rows).encode()
        source.write_bytes(raw)
        with patch.object(lensisku,"SOURCE",{"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}),patch.object(lensisku,"EXPECTED",{"entries":2,"gloss_keywords":2,"place_keywords":1}),patch.object(lensisku,"EXPECTED_FORMS",2):
            self.assertEqual(lensisku.build(self.root,0),{"entries":2,"gloss_keywords":2,"place_keywords":1})
            self.assertTrue(lensisku.ready(self.root))
            modern=j.lookup(j.CODE,"klama",self.root)
            self.assertEqual(modern[0]["definition_id"],7)
            self.assertTrue(any(x["section"]=="gismu" for x in modern))
            self.assertNotIn("user",modern[0])
            self.assertEqual(j.lookup(j.CODE,"go",self.root,True)[0]["word"],"klama")
            self.assertEqual(j.lookup(j.CODE,"flumo",self.root)[0]["section"],"lensisku-experimental gismu")
            self.assertEqual(j.lookup(j.CODE,"ir",self.root,True,gloss_language="es")[0]["word"],"klama")
            self.assertIn("Lensisku",j.hint(j.CODE,"flumo",self.root))
            self.assertIn("Lensisku",j.question('What does "flumo" mean in Lojban?',self.root))
            source.write_bytes(raw+b"x")
            with self.assertRaises(ValueError):lensisku.verify(self.root)
