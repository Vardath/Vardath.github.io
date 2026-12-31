import hashlib
import json
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
import zipfile

from deepthort_local import translation_reference_parallel as p

class ParallelReferenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        source=self.root/"tatoeba-en-swh.source"
        with zipfile.ZipFile(source,"w") as z:
            z.writestr("README","License: CC BY 2.0 FR")
            z.writestr("LICENSE","fixture only")
            z.writestr("Tatoeba.en-swh.en","Three wooden chairs.\nThree blue chairs.\nThree blue chairs.\nA different sentence.\n")
            z.writestr("Tatoeba.en-swh.swh","Viti vitatu vya mbao.\nViti vitatu vya bluu.\nViti vitatu vya bluu.\nSentensi tofauti.\n")
        data=source.read_bytes()
        spec=dict(p.SOURCES["en-swh"],bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),pairs=3,raw_pairs=4)
        patcher=patch.dict(p.SOURCES,{"en-swh":spec},clear=True)
        patcher.start();self.addCleanup(patcher.stop)

    def test_build_and_dedup(self):
        self.assertEqual(p.build("en-swh",self.root)["pairs"],3)
        self.assertEqual(p.verify("en-swh",self.root)["raw_pairs"],4)
        rows=p.examples("en","sw","Please bring three wooden chairs.",self.root)
        self.assertEqual(rows[0]["line"],1)
        self.assertEqual(rows[0]["target"],"Viti vitatu vya mbao.")
        self.assertEqual(rows[0]["license"],"CC BY 2.0 FR")

    def test_direction_and_no_exact_copy(self):
        p.build("en-swh",self.root)
        rows=p.examples("sw","en","Viti vitatu vya mbao vimefika.",self.root)
        self.assertEqual(rows[0]["target"],"Three wooden chairs.")
        self.assertNotIn("Three wooden chairs.",[r["source"] for r in p.examples("en","sw","Three wooden chairs.",self.root)])
        self.assertEqual(p.examples("en","fr","Three wooden chairs",self.root),[])
        self.assertEqual(p.examples("en","sw","The chairs",self.root),[])

    def test_parallel_evidence_reproducible_across_python_processes(self):
        import os,subprocess,sys
        source=self.root/"tatoeba-en-swh.source"
        # Over 80 tied candidates across different token groups: the
        # shortlist and ordering must not depend on hash seed.
        en=[];sw=[]
        for i in range(180):
            en.append(("Wooden blue chairs" if i%2==0 else "Metal round tables")+f" variant{i}.")
            sw.append(f"Viti tofauti namba{i}.")
        with zipfile.ZipFile(source,"w") as z:
            z.writestr("README","License: CC BY 2.0 FR")
            z.writestr("LICENSE","fixture only")
            z.writestr("Tatoeba.en-swh.en","\n".join(en)+"\n")
            z.writestr("Tatoeba.en-swh.swh","\n".join(sw)+"\n")
        data=source.read_bytes()
        spec=dict(p.SOURCES["en-swh"],bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),pairs=180,raw_pairs=180)
        with patch.dict(p.SOURCES,{"en-swh":spec},clear=True):
            p.build("en-swh",self.root)
        script=("import sys,json; from pathlib import Path; from deepthort_local import translation_reference_parallel as p; "
                "p.SOURCES.clear(); p.SOURCES['en-swh']=json.loads(sys.argv[2]); "
                "print(json.dumps(p.examples('en','sw','Wooden blue chairs metal round tables',Path(sys.argv[1]),limit=5),sort_keys=True))")
        outputs=[]
        for seed in (1,2,3,42,91):
            out=subprocess.check_output([sys.executable,"-c",script,str(self.root),json.dumps(spec)],
                env=dict(os.environ,PYTHONHASHSEED=str(seed)),text=True,timeout=20)
            outputs.append(out)
        self.assertTrue(json.loads(outputs[0]))
        self.assertEqual(len(set(outputs)),1)

    def test_bounded_hints_and_corruption(self):
        self.assertEqual(p.translation_hint("en","sw","three wooden chairs now",self.root),"")
        p.build("en-swh",self.root)
        self.assertIn("not answers",p.translation_hint("en","sw","three wooden chairs now",self.root))
        self.assertEqual(p.translation_hint("en","sw","three wooden chairs now",self.root,max_chars=40),"")
        (self.root/"tatoeba-en-swh.source").write_bytes(b"changed")
        with self.assertRaises(ValueError):p.verify("en-swh",self.root)

    def test_application_hint_wired(self):
        from deepthort_local.book_translation import _lexical_review_hint
        with patch.object(p,"translation_hint",return_value="CORPUS_HINT") as hint:
            result=_lexical_review_hint("Please bring three wooden chairs.",{"source_language":"en"},target="Swahili")
        self.assertIn("CORPUS_HINT",result)
        self.assertEqual(hint.call_args.args[:2],("en","sw"))

    def test_full_corpus_not_bypassed_by_small_pair(self):
        from deepthort_local import translation_reference_tatoeba as t
        p.build("en-swh",self.root)
        full={"source":"Bring three wooden chairs tomorrow.","target":"Leta viti vitatu vya mbao kesho.","source_id":432,"target_id":433,"license":"CC BY 2.0 FR"}
        with patch.object(t,"examples",return_value=[full]) as lookup:
            result=p.translation_hint("en","sw","Please bring three wooden chairs tomorrow.",self.root,max_chars=1000)
        lookup.assert_called_once()
        self.assertIn("kesho",result)
        self.assertLess(result.index("kesho"),result.index("Viti vitatu vya mbao."))
        self.assertIn("source_id",result)

    def test_overlong_example_does_not_starve_short_example(self):
        from deepthort_local import translation_reference_tatoeba as t
        p.build("en-swh",self.root)
        full={"source":"Please bring three wooden chairs tomorrow.","target":"X"*2000,"source_id":12}
        with patch.object(t,"examples",return_value=[full]):
            result=p.translation_hint("en","sw","Please bring three wooden chairs tomorrow morning.",self.root,max_chars=500)
        self.assertIn("Viti vitatu vya mbao.",result)
        self.assertNotIn("XXXXX",result)

    def test_corpus_keeps_budget_when_other_references_present(self):
        from deepthort_local.book_translation import _lexical_review_hint
        from deepthort_local import translation_reference_classical as c
        with patch.object(c,"translation_hint",return_value="X"*4000),patch.object(p,"translation_hint",return_value="CORPUS") as lookup:
            result=_lexical_review_hint("Please bring three wooden chairs.",{"source_language":"en"},target="Swahili")
        self.assertIn("CORPUS",result)
        self.assertGreater(lookup.call_args.kwargs["max_chars"],0)


    def test_autshumato_full_archive_preserved_but_bad_numbers_not_retrieved(self):
        import re
        path=self.root/"autshumato-en-zu.source"
        with zipfile.ZipFile(path,"w") as z:
            z.writestr("english.txt","Please bring 3 blue chairs.\nPlease bring 4 blue chairs.\n")
            z.writestr("zulu.txt","Letha 3 izihlalo.\nLetha 6 izihlalo.\n")
            z.writestr("readme.txt","English (en_ZA) & isiZulu (zu_ZA) Creative Commons Attribution 4.0")
        raw=path.read_bytes()
        spec=dict(provider="autshumato",bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),pairs=2,raw_pairs=2,
                  members=["english.txt","zulu.txt"],readme="readme.txt",readme_language_marker="English (en_ZA) & isiZulu (zu_ZA)",
                  max_member_bytes=10000,license="CC BY 4.0",revision="test")
        with patch.dict(p.SOURCES,{"en-zu":spec}):
            self.assertEqual(p.build("en-zu",self.root)["pairs"],2)
            rows=p.examples("en","zu","Could you please bring blue chairs tomorrow?",self.root)
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]["target"],"Letha 3 izihlalo.")
            self.assertEqual(rows[0]["license"],"CC BY 4.0")
            self.assertEqual(rows[0]["provider"],"autshumato")
            self.assertFalse(p.examples("en","zu","Please bring 3 blue chairs.",self.root))
            self.assertEqual(p.verify("en-zu",self.root)["raw_pairs"],2)

    def test_publisher_multiple_groups_and_separate_source_files(self):
        # Synthetic aligned files verified independently; a duplicate remains
        # in the raw source but not in the retrieval index.
        src=self.root/"autshumato-en-xh.source";src.mkdir()
        files={"first.en":"A teacher reads the blue book.\n","first.xh":"Utitshala ufunda incwadi eluhlaza.\n",
               "second.en":"A teacher reads the blue book.\nThe teacher reads a red book.\n","second.xh":"Utitshala ufunda incwadi eluhlaza.\nUtitshala ufunda incwadi ebomvu.\n",
               "notice":"Creative Commons Attribution 4.0 English and isiXhosa"}
        manifest={}
        for name,val in files.items():
            data=val.encode();(src/name).write_bytes(data)
            manifest[name]={"bytes":len(data),"sha256":hashlib.sha256(data).hexdigest()}
        spec={"provider":"autshumato","files":manifest,"raw_pairs":3,"pairs":2,"members":["first.en","first.xh","second.en","second.xh"],
              "groups":[{"label":"crawled","count":1},{"label":"translated","count":2}],"readme":"notice","readme_language_marker":"English and isiXhosa","revision":"fixture","license":"CC BY 4.0"}
        with patch.dict(p.SOURCES,{"en-xh":spec}):
            self.assertTrue(p.source_present("en-xh",self.root))
            self.assertEqual(p.build("en-xh",self.root)["pairs"],2)
            rows=p.examples("en","xh","The teacher reads a different red book.",self.root)
            self.assertEqual(rows[0]["line"],3)
            self.assertEqual(rows[0]["source_group"],"translated")
            self.assertEqual(rows[0]["source_group_line"],2)
            (src/"second.en").write_text("changed")
            self.assertFalse(p.source_present("en-xh",self.root))
            with self.assertRaises(ValueError):p.verify("en-xh",self.root)

    def test_no_obviously_misaligned_publisher_sentence(self):
        self.assertFalse(p._usable_publisher_example("school neat wheel children","intwala abentwana ubuntwana","The school teacher gave the children books."))
        self.assertFalse(p._usable_publisher_example("They visit her grandparents. / It will rain tomorrow.","Isikhathi sanje.","Visit her grandparents tomorrow."))
        self.assertFalse(p._usable_publisher_example("The cost is 45000.","Kubiza 4500.","What is the cost?"))
        self.assertTrue(p._usable_publisher_example("The teacher reads a blue book.","Utitshala ufunda incwadi eluhlaza.","The teacher reads another book."))

    def test_same_language_pair_two_providers_with_reversed_archive_order(self):
        p.build("en-swh",self.root)
        src=self.root/"autshumato-en-swh@second.source"
        with zipfile.ZipFile(src,"w") as z:
            z.writestr("sw.txt","Viti vya mbao vimefika.\n")
            z.writestr("en.txt","Wooden chairs have arrived.\n")
            z.writestr("notice","Creative Commons Attribution 4.0 English and Swahili")
        data=src.read_bytes()
        spec={"provider":"autshumato","bytes":len(data),"sha256":hashlib.sha256(data).hexdigest(),
              "raw_pairs":1,"pairs":1,"members":["sw.txt","en.txt"],"readme":"notice",
              "readme_language_marker":"English and Swahili","max_member_bytes":4096,
              "license":"CC BY 4.0","revision":"test","languages":["swh","en"]}
        with patch.dict(p.SOURCES,{"en-swh@second":spec}):
            p.build("en-swh@second",self.root)
            rows=p.examples("en","sw","Three wooden chairs have arrived today.",self.root)
            self.assertEqual({r["archive"] for r in rows},{"en-swh","en-swh@second"})
            self.assertIn("Viti vya mbao vimefika.",[r["target"] for r in rows])
            self.assertIn("Wooden chairs have arrived.",[r["target"] for r in p.examples("sw","en","Viti vya mbao vimefika leo.",self.root)])


    def test_tok_pisin_obs_all_rows_and_bounded_advisory_lookup(self):
        rows=[{"eng":"The people carried the box to the house.","tpi":"Ol manmeri i karim bokis i go long haus."},
              {"eng":"The people carried 3 boxes to the house.","tpi":"Ol manmeri i karim 4 bokis i go long haus."}]
        data=json.dumps({"translation":rows},ensure_ascii=False).encode()
        source=self.root/"obs-brannan-en-tpi@obs.source";source.write_bytes(data)
        spec={"provider":"obs-brannan","bytes":len(data),"sha256":hashlib.sha256(data).hexdigest(),
              "raw_pairs":2,"pairs":2,"revision":"fixture","license":"CC BY-SA 4.0","domain":"biblical narrative"}
        with patch.dict(p.SOURCES,{"en-tpi@obs":spec}):
            self.assertEqual(p.build("en-tpi@obs",self.root)["pairs"],2)
            found=p.examples("en","tpi","The people carried the box to another house.",self.root)
            self.assertEqual(len(found),1)
            self.assertEqual(found[0]["target"],rows[0]["tpi"])
            self.assertEqual(found[0]["line"],1)
            self.assertEqual(found[0]["domain"],"biblical narrative")
            self.assertEqual(found[0]["license"],"CC BY-SA 4.0")
            self.assertFalse(p.examples("en","tpi",rows[0]["eng"],self.root))
            self.assertEqual(p.examples("tpi","en","Ol manmeri i karim dispela bokis i go long haus.",self.root)[0]["target"],rows[0]["eng"])
            source.write_bytes(b"tampered")
            with self.assertRaises(ValueError):p.verify("en-tpi@obs",self.root)

    def test_cmu_globalvoices_attribution_preserved_in_both_directions(self):
        import bz2
        content=b"""<dataset><file id="77"><metadata url_eng="https://globalvoices.org/en-example" url_mlg="https://mg.globalvoices.org/example"/><data>
        <unit sentence="1"><align><text langid="eng"><s>Blue wooden chairs arrived.</s></text><text langid="mlg"><s>Tonga ny seza hazo manga.</s></text></align></unit>
        <unit sentence="2"><align><text langid="eng"><s>Blue wooden chairs arrived.</s></text><text langid="mlg"><s>Tonga ny seza hazo manga.</s></text></align></unit>
        <unit sentence="3"><align><text langid="eng"><s>3 new wooden chairs arrived.</s></text><text langid="mlg"><s>Tonga ny seza hazo vaovao 4.</s></text></align></unit>
        </data></file></dataset>"""
        data=bz2.compress(content)
        source=self.root/"globalvoices-cmu-en-mg@globalvoices-cmu.source";source.write_bytes(data)
        spec={"provider":"globalvoices-cmu","bytes":len(data),"sha256":hashlib.sha256(data).hexdigest(),
              "raw_pairs":3,"pairs":2,"documents":1,"revision":"fixture","license":"CC BY 2.5","domain":"news"}
        with patch.dict(p.SOURCES,{"en-mg@globalvoices-cmu":spec}):
            self.assertEqual(p.build("en-mg@globalvoices-cmu",self.root)["pairs"],2)
            rows=p.examples("en","mg","The blue wooden chairs arrived yesterday.",self.root)
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]["document"],"77")
            self.assertEqual(rows[0]["source_url"],"https://globalvoices.org/en-example")
            self.assertEqual(rows[0]["target_url"],"https://mg.globalvoices.org/example")
            self.assertEqual(rows[0]["license"],"CC BY 2.5")
            rev=p.examples("mg","en","Tonga omaly ny seza hazo manga.",self.root)
            self.assertEqual(rev[0]["source_url"],rows[0]["target_url"])
            self.assertFalse(p.examples("en","mg","Blue wooden chairs arrived.",self.root))

    def test_pgv_preserves_original_alignment_id_and_filters_bad_numbers(self):
        src=self.root/"pgv-en-swh@pgv.source"
        xml="""<tmx version="1.4b"><body>
        <tu tuid="4"><prop type="score">5.5</prop><tuv xml:lang="eng"><seg>Three wooden chairs arrived.</seg></tuv><tuv xml:lang="swa"><seg>Viti vitatu vya mbao vimefika.</seg></tuv></tu>
        <tu tuid="8"><prop type="score">4.0</prop><tuv xml:lang="eng"><seg>3 wooden blue chairs arrived.</seg></tuv><tuv xml:lang="swa"><seg>Viti 4 vya mbao vimefika.</seg></tuv></tu>
        <tu tuid="10"><prop type="score">2.0</prop><tuv xml:lang="eng"><seg>Three wooden chairs arrived.</seg></tuv><tuv xml:lang="swa"><seg>Viti vitatu vya mbao vimefika.</seg></tuv></tu>
        </body></tmx>"""
        with zipfile.ZipFile(src,"w") as archive:
            archive.writestr("pgv/README-eng-swa.md","Creative Commons Attribution-Only\nSegment alignments: 3\n")
            archive.writestr("pgv/eng-swa.tmx",xml)
        data=src.read_bytes()
        spec={"provider":"pgv","bytes":len(data),"sha256":hashlib.sha256(data).hexdigest(),
              "raw_pairs":3,"pairs":2,"empty":0,"oversize":0,"max_member_bytes":10000,
              "publisher_pair":"eng-swa","publisher_codes":["eng","swa"],"languages":["en","swh"],
              "revision":"test","license":"CC BY 4.0","domain":"news"}
        with patch.dict(p.SOURCES,{"en-swh@pgv":spec}):
            self.assertEqual(p.build("en-swh@pgv",self.root)["pairs"],2)
            rows=p.examples("en","sw","Those wooden chairs arrived yesterday.",self.root)
            self.assertEqual(rows[0]["unit"],"4")
            self.assertEqual(rows[0]["alignment_score"],5.5)
            self.assertEqual(rows[0]["publisher_pair"],"eng-swa")
            self.assertFalse(any(r["unit"]=="8" for r in rows))
            self.assertEqual(p.examples("sw","en","Viti vya mbao vimefika leo.",self.root)[0]["unit"],"4")

class ParallelGlobalVoicesCatalogueTests(unittest.TestCase):
    def test_complete_published_archive_catalogue(self):
        sources={k:v for k,v in p.SOURCES.items() if v.get("provider")=="pgv"}
        self.assertEqual(len(sources),756)
        self.assertEqual(len({c for v in sources.values() for c in v["publisher_codes"]}),41)
        self.assertEqual(sum(v["raw_pairs"] for v in sources.values()),8356943)
        self.assertEqual(sum(v["pairs"] for v in sources.values()),8301876)
        self.assertEqual(sum(v["bytes"] for v in sources.values()),1079826085)
        self.assertEqual(sources["en-mg@pgv"]["pairs"],259446)
        self.assertEqual(sources["en-swh@pgv"]["pairs"],32525)
        self.assertTrue(all(len(v["sha256"])==64 and v["license"]=="CC BY 4.0" for v in sources.values()))
