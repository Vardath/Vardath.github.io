import hashlib,unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from deepthort_local import translation_reference_classical as c

class ClassicalReferenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.spec={}
        p=patch.object(c,"sources",return_value=self.spec);p.start();self.addCleanup(p.stop)
        self.make("greek","grc","tei",'<root><entryFree key="lo/gos"><orth>lo/gos</orth><sense><tr>word, account</tr></sense></entryFree><entryFree key="a)/lfa"><orth>a)/lfa</orth><sense>alpha</sense></entryFree></root>',2)
        self.make("sanskrit","sa","slp1",'<L>1<k1>agni<k2>agni\nfire\n<LEND>\n<L>2<k1>kAla<k2>kAla\ntime\n<LEND>\n<L>3<k1>kala<k2>kala\npart\n<LEND>\n',3)
    def make(self,name,code,fmt,raw,count):
        data=raw.encode()
        self.spec[name]={"repo":"test/reference","revision":"test","language":code,"format":fmt,"license":"CC BY 4.0","citation":"Test dictionary","files":{"data":{"bytes":len(data),"sha256":hashlib.sha256(data).hexdigest()}},"counts":{"data":count}}
        d=c._dir(name,self.root);d.mkdir(parents=True);(d/"data").write_bytes(data)
    def test_wolff_full_source_articles_and_grammar(self):
        raw='<div id="intro" class="div1 introduction"><p>A pronoun example.</p></div><div id="abbr" class="div1 abbreviations"><table><tr><td>n</td><td>noun</td></tr></table></div><div id="letter.a" class="div1 letter"><p><b lang="ceb">ábal<sub>1</sub></b> n. sample <b lang="ceb">abálan</b> subentry.</p><p><span class="pagenum">1</span></p></div><div id="letter.y" class="div1 letter"><p><b>y</b> letter Y.</p></div><div id="addenda" class="div1"><p>Introductory note.</p><p><b lang="ceb">bálay</b> n. house.</p></div>'
        self.make("wolff-cebuano","ceb","wolff-cebuano",raw,5)
        self.spec['wolff-cebuano'].update(expected_lexical_entries=3,expected_grammar_records=2)
        result=c.build("wolff-cebuano",self.root,0)
        self.assertEqual(result["lexical_entries"],3)
        self.assertEqual(result["grammar_records"],2)
        self.assertEqual(c.lookup("ceb","abal",self.root)[0]["head"],"ábal")
        self.assertEqual(c.lookup("ceb","abalan",self.root)[0]["head"],"ábal")
        self.assertEqual(c.lookup("ceb","balay",self.root)[0]["head"],"bálay")
        self.assertTrue(c.wolff_grammar_lookup("pronoun",self.root))
        self.assertFalse(c.lookup("ceb","pronoun",self.root))
        self.assertTrue(c.translation_hint("cebuano","balay",self.root))
    def test_transient_server_error_retries_but_integrity_and_denial_do_not(self):
        import io,urllib.error
        name='greek';path=c._dir(name,self.root)/'data';payload=path.read_bytes();path.unlink()
        url='https://raw.githubusercontent.com/test/reference/test/data'
        class Response(io.BytesIO):
            def geturl(self):return url
        transient=urllib.error.HTTPError(url,500,'temporary',None,None)
        with patch.object(c.urllib.request,'build_opener') as opener,patch.object(c.time,'sleep') as delay:
            opener.return_value.open.side_effect=[transient,Response(payload)]
            c.acquire(name,self.root,0)
            self.assertEqual(opener.return_value.open.call_count,2)
            delay.assert_called_once_with(2)
            self.assertEqual(path.read_bytes(),payload)
        with patch.object(c.urllib.request,'build_opener') as opener:
            c.acquire(name,self.root,0);opener.return_value.open.assert_not_called()
        path.unlink()
        with patch.object(c.urllib.request,'build_opener') as opener,patch.object(c.time,'sleep') as delay:
            opener.return_value.open.side_effect=urllib.error.HTTPError(url,403,'denied',None,None)
            with self.assertRaises(urllib.error.HTTPError):c.acquire(name,self.root,0)
            opener.return_value.open.assert_called_once();delay.assert_not_called()
        with patch.object(c.urllib.request,'build_opener') as opener,patch.object(c.time,'sleep') as delay:
            opener.return_value.open.return_value=Response(b'bad')
            with self.assertRaisesRegex(ValueError,'hash mismatch'):c.acquire(name,self.root,0)
            opener.return_value.open.assert_called_once();delay.assert_not_called();self.assertFalse(path.exists())

    def test_full_original_and_lookup(self):
        self.assertEqual(c.build("greek",self.root,0)["entries"],2)
        self.assertEqual(c.build("sanskrit",self.root,0)["entries"],3)
        self.assertTrue(c.ready(self.root))
        self.assertIn("word",c.lookup("Ancient Greek","λόγος",self.root)[0]["glosses"][0])
        self.assertIn("fire",c.lookup("Sanskrit","अग्नि",self.root)[0]["glosses"][0])
        self.assertEqual(c.lookup("Sanskrit","kāla",self.root)[0]["glosses"],["time"])
        self.assertEqual(c.lookup("Sanskrit","kala",self.root)[0]["glosses"],["part"])
        self.assertFalse(c.lookup("Latin","λόγος",self.root))
        self.assertIn("not contextual translation",c.hint("grc","λόγος",self.root))
        self.assertEqual(c.verify_all(self.root)["greek"]["entries"],2)
    def test_attested_synonym_groups_do_not_cross_verse(self):
        self.make("thesaurus","sa","slp1-thesaurus","<L>1<pc>1\n<eid><s>1</s><syns><s>agni-puM,pAvaka-puM</s>\n<eid>2<syns><s>jala-klI,toya-klI</s>\n<LEND>\n",1)
        c.build("thesaurus",self.root,0)
        result=c.lookup("sa","agni",self.root)[0]
        self.assertEqual(result["match"],"explicit source synonym-group member, not a headword")
        self.assertEqual([m["word"] for m in result["synonym_groups"][0]["members"]],["agni","pāvaka"])
        self.assertEqual(len(result["synonym_groups"]),1)
        self.assertNotIn("jala",c.hint("sa","agni",self.root,1800,category="synonyms"))
    def test_explicit_publisher_redirect(self):
        path=self.root/"lrv.txt";path.write_text("<L>1<k1>agni\nfire\n<LEND>\n<L>2<k1>pAvaka\n{{Lbody=1}}\n<LEND>\n",encoding="utf8")
        entries=list(c._entries(path,"slp1","sa"))
        self.assertEqual(entries[1][2]["glosses"],["fire"])
        self.assertEqual(entries[1][2]["resolved_source_entry"],"1")
        self.assertIn(b"{{Lbody=1}}",entries[1][3])
    def test_pali_rules_do_not_become_lexical_meanings(self):
        root=c._dir("pali-nlp-grammar",self.root) if "pali-nlp-grammar" in self.spec else self.root/"classical-lexica"/"pali-nlp-grammar"
        root.mkdir(parents=True)
        data={"fullGrammar5.xml":'<paradigms><paradigm type="noun"><number type="singular"><case type="genitive"><ending>assa</ending></case></number></paradigm><paradigm type="verb"><tense type="present"><ending>ti</ending></tense><tense type="future"><ending>hati</ending></tense></paradigm></paradigms>',"irregularNoun.txt":"gāvassa{paradigm=noun, case=genitive}\n=\n","irregularVerbBases.txt":"root\tbase\ngam\tgaccha\n"}
        self.spec["pali-nlp-grammar"]={"repo":"test/reference","revision":"test","language":"pi","format":"pali-grammar","license":"GPL-2.0","citation":"Test grammar","files":{},"counts":{}}
        for file,raw in data.items():
            b=raw.encode();(root/file).write_bytes(b);self.spec["pali-nlp-grammar"]["files"][file]={"bytes":len(b),"sha256":hashlib.sha256(b).hexdigest()}; self.spec["pali-nlp-grammar"]["counts"][file]=3 if file=="fullGrammar5.xml" else 1
        self.assertEqual(c.build("pali-nlp-grammar",self.root,0)["entries"],5)
        evidence=c.pali_grammar_hint("Pāli","gāvassa",self.root,2000)
        self.assertIn('"record":"exact"',evidence)
        self.assertNotIn('"record":"suffix"',evidence)
        self.assertFalse(c.pali_grammar_hint("Pāli","unknownassa",self.root,2000))
        self.assertIn("standalone suffix",c.pali_grammar_hint("Pāli","assa",self.root,2000,allow_unattached_endings=True))
        self.assertIn("genitive",evidence)
        self.assertIn("possible endings",evidence)
        self.assertFalse(c.pali_grammar_hint("French","gāvassa",self.root))
        self.assertFalse(c.lookup("Pali","gāvassa",self.root))
        self.assertFalse(c.lookup("Pali","assa",self.root))
        verb=c.pali_grammar_hint("Pāli","gacchati",self.root,2000)
        self.assertIn("present",verb)
        self.assertIn("gaccha",verb)
        self.assertNotIn("future",verb)


    def test_egyptian_dictionary_language_and_reverse_evidence(self):
        self.make("aed-egyptian","egy","aed-lexicon", """<root>
            <entry xml:id="tla1"><form><orth>ḥw.t-kꜣ</orth></form><gramGrp><term>substantive</term></gramGrp>
            <sense><cit type="translation" xml:lang="en"><quote>ka-house; chapel</quote></cit>
            <cit type="translation" xml:lang="de"><quote>Haus des Ka</quote></cit></sense>
            <xr type="root"><ref target="tla2"/></xr></entry>
            <entry xml:id="tla2"><form><orth>ꜣ</orth></form><sense>
            <cit type="translation" xml:lang="de"><quote>Geier</quote></cit></sense></entry></root>""",2)
        self.assertEqual(c.build("aed-egyptian",self.root,0)["entries"],2)
        hit=c.lookup("Ancient Egyptian","ḥw.t-kꜣ",self.root)[0]
        self.assertEqual(hit["lemma_id"],"tla1")
        self.assertEqual(hit["definition_language"],"en")
        self.assertEqual(hit["translations_by_language"]["de"],["Haus des Ka"])
        self.assertEqual(hit["source_relationships"],[{"relation":"root","target":"tla2"}])
        self.assertEqual(c.lookup("egy","ꜣ",self.root)[0]["definition_language"],"de")
        self.assertIn("ka-house",c.translation_hint("egy","m ḥw.t-kꜣ",self.root,2000))
        self.assertEqual(c.egyptian_reverse(["chapel"],"en",self.root)["chapel"][0]["target_form"],"ḥw.t-kꜣ")
        german=c.egyptian_reverse(["Geier"],"de",self.root)["geier"][0]
        self.assertEqual(german["source_gloss"],"geier")
        self.assertNotIn("english_gloss",german)
        self.assertFalse(c.egyptian_reverse(["Geier"],"en",self.root))
        self.assertFalse(c.egyptian_reverse(["Haus"],"de",self.root))
        from deepthort_local.translation_reference_db import reverse_lookup, target_reference_code
        self.assertEqual(target_reference_code("Ancient Egyptian"),"egy")
        self.assertEqual(reverse_lookup("egy","chapel",self.root)[0]["target_form"],"ḥw.t-kꜣ")
        from deepthort_local.classical_lexicon import language,evidence
        self.assertEqual(language("Translate ancient Egyptian into English"),"ancient egyptian")
        self.assertIsNone(language("Translate English into Ancient Egyptian"))
        self.assertEqual(evidence("Translate Ancient Egyptian",[],self.root,download=False),[])
    def test_egyptian_context_preserves_original_annotation_and_case(self):
        import json
        from deepthort_local import translation_reference_egyptian_context as aes
        data={
            "s1":{"text":"T1","owner":"Editor","date":"NK","sentence_translation":"Veröffentlicht",
                  "token":[{"_id":"w1","written_form":"ꜣ","mdc":"A","lemmaID":"100","cotext_translation":"Vogel","hiero_unicode":"&#x13000;","hiero":"A1","pos":"noun"},
                           {"_id":"w2","written_form":"[...]", "hiero_inventar":"B1"}]},
            "s2":{"text":"T2","owner":"Other","sentence_translation":"Anderes",
                  "token":[{"_id":"w3","written_form":"ꜥ","mdc":"a", "lemmaID":"200", "cotext_translation":"Arm"}]}
        }
        self.make(aes.NAME,"egy","aes-context",json.dumps(data,ensure_ascii=False),2)
        self.assertEqual(c.build(aes.NAME,self.root,0)["entries"],2)
        self.assertEqual(aes.lookup("A",self.root)[0]["sentence_id"],"s1")
        self.assertEqual(aes.lookup("a",self.root)[0]["sentence_id"],"s2")
        self.assertEqual(aes.lookup("𓀀",self.root)[0]["record"],data["s1"])
        self.assertEqual(aes.lookup("100",self.root)[0]["matched_tokens"][0]["cotext_translation"],"Vogel")
        self.assertFalse(aes.lookup("B1",self.root)) # inventory isn't a complete reading
        self.assertFalse(c.lookup("egy","ꜣ",self.root)) # contextual witness isn't a dictionary
        self.assertFalse(aes.hint("egy","ꜣ [...]",self.root,1500)) # not an unseen example
        self.assertIn("editor_translation_excerpt",aes.hint("egy","ꜣ",self.root,1500))
        self.assertFalse(aes.hint("French","ꜣ",self.root,1500))
        self.assertEqual(c.verify(aes.NAME,self.root)["entries"],2)

    def test_sumerian_attestations_distinguish_evidence_origin(self):
        import io,tarfile
        from deepthort_local import translation_reference_sumerian as sux
        root=self.root/"classical-lexica"/sux.NAME
        root.mkdir(parents=True)
        path=root/"source.tar.gz"
        with tarfile.open(path,"w:gz") as archive:
            for group,contents in (
                ("external","#new_text=P1\nl.1\tdumu-ni\tdumu[child]\tN.ERG\t_\t_\tE\n"),
                ("to_dict","#new_text=P2\nl.1\tdumu-ni\tdumu[child]-ani\tN.3-SG-H-POSS\t_\t_\t_\nl.2\tda-da\tda-da[3]\tPN\t_\t_\t_\nl.3\tlugal\tlugal[king]\tN\t_\t_\t_\n"),
                ("to_annotate","#new_text=P3\nl.1\tunknownform\n")):
                b=contents.encode()
                member=tarfile.TarInfo("source/morph/"+group+"/test.conll")
                member.size=len(b);archive.addfile(member,io.BytesIO(b))
        self.spec[sux.NAME]={"repo":"test/reference","revision":"test","language":"sux","format":"mtaac-archive","license":"CC0-1.0","citation":"Test morphology","files":{"source.tar.gz":{"bytes":path.stat().st_size,"sha256":hashlib.sha256(path.read_bytes()).hexdigest()}},"counts":{"source.tar.gz":5}}
        self.assertEqual(c.build(sux.NAME,self.root,0)["entries"],5)
        result=sux.lookup("dumu-ni",self.root)
        self.assertEqual([r["annotation_origin"] for r in result],["MTAAC manual annotation","ETCSRI projected annotation"])
        self.assertIn("N.3-SG-H-POSS",result[0]["xpostag"])
        self.assertFalse(sux.lookup("unknownform",self.root))
        self.assertFalse(sux.lookup("da",self.root)) # not a false isolated proper-name fragment
        self.assertEqual(sux.lookup("da-da",self.root)[0]["segmentation"],"da-da[3]")
        self.assertFalse(c.lookup("sux","dumu-ni",self.root))
        self.assertIn("lugal",sux.hint("Sumerian","dumu-ni lugal",self.root,1200))
        self.assertFalse(sux.hint("Sumerian","unknownform",self.root,1200))
        self.assertFalse(sux.hint("French","lugal",self.root,1200))

    def test_vedic_corpus_preserves_script_and_source_context(self):
        import zipfile,xml.etree.ElementTree as E
        from deepthort_local import translation_reference_vedic_context as vedic
        root=self.root/"classical-lexica"/vedic.NAME;root.mkdir(parents=True)
        path=root/"source.xlsx"
        shared=E.Element(vedic._NS+"sst");worksheet=E.Element(vedic._NS+"worksheet");data=E.SubElement(worksheet,vedic._NS+"sheetData")
        rows=[dict(zip(vedic._COLUMNS,vedic._COLUMNS)),
              {"VERS_NR":"01.001.01","PADA_NR":"a","TOKEN_NR_VERS":"1.0","FORM":"agním","LEMMA_ZÜRICH":"agní-","LEMMA_ZÜRICH_BEDEUTUNG":"Feuer","KASUS":"Akk.","LEMMA_GRASSMANN_ID":"agni_79"},
              {"VERS_NR":"01.001.01","PADA_NR":"a","TOKEN_NR_VERS":"1.0","FORM":"agnim","LEMMA_ZÜRICH":"agni-","LEMMA_ZÜRICH_BEDEUTUNG":"Gott","KASUS":"Akk."},
              {"VERS_NR":"01.001.02","PADA_NR":"b","TOKEN_NR_VERS":"2.0","FORM":"āgnim","LEMMA_ZÜRICH":"āgni-","LEMMA_ZÜRICH_BEDEUTUNG":"Anderer","KASUS":"Gen."}]
        ix=0
        for rownum,record in enumerate(rows,1):
            row=E.SubElement(data,vedic._NS+"row",r=str(rownum))
            for col,key in enumerate(vedic._COLUMNS,1):
                if key not in record:continue
                cell=E.SubElement(row,vedic._NS+"c",r=vedic._column(col)+str(rownum),t="s")
                E.SubElement(cell,vedic._NS+"v").text=str(ix);ix+=1
                E.SubElement(E.SubElement(shared,vedic._NS+"si"),vedic._NS+"t").text=record[key]
        with zipfile.ZipFile(path,"w") as z:
            z.writestr("xl/sharedStrings.xml",E.tostring(shared));z.writestr("xl/worksheets/sheet1.xml",E.tostring(worksheet))
        self.spec[vedic.NAME]={"repo":"test/reference","revision":"test","language":"sa","format":"vedaweb-context","license":"CC BY 4.0","citation":"Test VedaWeb","files":{"source.xlsx":{"bytes":path.stat().st_size,"sha256":hashlib.sha256(path.read_bytes()).hexdigest()}},"counts":{"source.xlsx":3}}
        self.assertEqual(c.build(vedic.NAME,self.root,0)["entries"],3)
        hits=vedic.lookup("agním",self.root)
        self.assertEqual(hits[0]["match"],"surface")
        self.assertEqual(hits[0]["definition_language"],"de")
        self.assertEqual(hits[0]["grassmann_id"],"agni_79")
        self.assertEqual(hits[0]["verse"],"01.001.01")
        self.assertEqual({h["worksheet_row"] for h in hits},{2,3})
        self.assertNotIn("Anderer",str(hits))
        self.assertFalse(c.lookup("sa","agním",self.root))
        self.assertIn("German glosses",vedic.hint("Sanskrit","agním",self.root,1500))
        self.assertFalse(vedic.hint("French","agním",self.root,1500))
        self.assertEqual(vedic.accentless("āgním"),"āgnim")

    def test_corrupt_source_refused(self):
        path=c._dir("greek",self.root)/"data";path.write_bytes(path.read_bytes()+b"corrupt")
        with self.assertRaises(ValueError):c.build("greek",self.root,0)
        self.assertFalse(c.ready(self.root))


    def test_oshb_context_retains_variants_languages_and_actual_lemma(self):
        from deepthort_local import translation_reference_oshb as oshb
        import zipfile
        self.make("oshb-context","he-arc","oshb-context","placeholder",4)
        path=c._dir("oshb-context",self.root)/"data"
        with zipfile.ZipFile(path,"w") as z:
            z.writestr("morphhb-"+"a"*40+"/wlc/Gen.xml",'''<osis xmlns="http://www.bibletechnologies.net/2003/OSIS/namespace"><verse osisID="Gen.1.1">
                <w id="word1" lemma="b/7225" morph="HR/Ncfsa">בְּ/רֵאשִׁ֖ית</w>
                <w id="word2" lemma="4430" morph="HNcmsa" type="x-ketiv">מלך</w>
                <note type="variant"><w id="word3" lemma="4430" morph="HNcmsa">מֶלֶךְ</w></note>
                </verse><verse osisID="Dan.2.4"><w id="word4" lemma="4430" morph="ANcmsd/Td">מַלְכָּ/א֙</w></verse></osis>''')
        data=path.read_bytes()
        self.spec["oshb-context"]["files"]["data"]={"bytes":len(data),"sha256":hashlib.sha256(data).hexdigest()}
        v=c.build("oshb-context",self.root,0)
        self.assertEqual((v["entries"],v["verses"],v["hebrew_tokens"],v["aramaic_tokens"],v["read_alternatives"]),(4,2,3,1,1))
        hits=oshb.lookup("hebrew","בְּרֵאשִׁית",self.root)
        self.assertEqual((hits[0]["source_id"],hits[0]["match"]),("word1","pointed"))
        hits=oshb.lookup("hebrew","מלך",self.root)
        self.assertEqual({(x["reading"],x["position"]) for x in hits},{("written",2),("read-alternative",2)})
        self.assertEqual(oshb.lookup("aramaic","4430",self.root)[0]["source_id"],"word4")
        self.assertFalse(oshb.lookup("aramaic","בראשית",self.root))
        self.assertFalse(c.lookup("Hebrew","בראשית",self.root))
        self.assertIn("not consecutive",oshb.hint("hebrew","מלך",self.root,1500))

    def test_oshb_lexical_article_is_not_automatically_hebrew(self):
        from deepthort_local import translation_reference_oshb as oshb
        self.make("oshb-lexicon","he-arc","oshb-lexicon","placeholder",3)
        base=c._dir("oshb-lexicon",self.root);(base/"data").unlink()
        raw=b'''<lexicon xmlns="http://openscriptures.github.com/morphhb/namespace"><entry id="H1"><w xml:lang="heb" pron="father">&#1488;&#1489;</w><source>historical root</source><meaning><def>father</def></meaning><usage>parent</usage></entry><entry id="H2"><w xml:lang="arc">&#1488;&#1489;</w><usage>father</usage></entry><entry id="H3"><w xml:lang="x-pn">&#1488;&#1489;</w><usage>a name</usage></entry></lexicon>'''
        (base/"HebrewStrong.xml").write_bytes(raw)
        self.spec["oshb-lexicon"]["files"]={"HebrewStrong.xml":{"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}}
        self.spec["oshb-lexicon"]["counts"]={"HebrewStrong.xml":3}
        self.assertEqual(c.build("oshb-lexicon",self.root,0)["entries"],3)
        self.assertEqual({x["entry_language"] for x in oshb.lexical_lookup("hebrew","אב",self.root)},{"he","name-unspecified"})
        self.assertEqual({x["entry_language"] for x in oshb.lexical_lookup("aramaic","אב",self.root)},{"arc","name-unspecified"})
        self.assertEqual(oshb.lexical_lookup("hebrew","H1",self.root)[0]["source_origin"],"historical root")
        self.assertIn("historical root",oshb.lexical_hint("hebrew","אב",self.root,1500,category="etymology_text"))

    def test_oshb_explicit_lexicon_link_retrieves_differently_spelled_bdb(self):
        from deepthort_local import translation_reference_oshb as oshb
        self.make("oshb-lexicon","he-arc","oshb-lexicon","placeholder",2)
        base=c._dir("oshb-lexicon",self.root);(base/"data").unlink()
        files={
            "LexicalIndex.xml": '<lexicon xmlns="http://openscriptures.github.com/morphhb/namespace"><part xml:lang="heb"><entry id="abc"><w>אב</w><xref strong="1" bdb="a.bb.cc"/></entry></part></lexicon>',
            "BrownDriverBriggs.xml": '<lexicon xmlns="http://openscriptures.github.com/morphhb/namespace"><part xml:lang="heb"><entry id="a.bb.cc"><w>אבי</w><sense><def>father</def></sense></entry></part></lexicon>'}
        self.spec["oshb-lexicon"]["files"]={};self.spec["oshb-lexicon"]["counts"]={}
        for name,raw in files.items():
            b=raw.encode();(base/name).write_bytes(b)
            self.spec["oshb-lexicon"]["files"][name]={"bytes":len(b),"sha256":hashlib.sha256(b).hexdigest()}
            self.spec["oshb-lexicon"]["counts"][name]=1
        c.build("oshb-lexicon",self.root,0)
        hits=oshb.lexical_lookup("hebrew","1",self.root,4)
        self.assertEqual(hits[1]["match"],"bdb explicit cross-reference")
        self.assertEqual(hits[1]["glosses"],["father"])
        self.assertFalse(oshb.lexical_lookup("aramaic","1",self.root))

    def test_hellwig_merged_incomplete_is_retained_not_retrieved(self):
        from deepthort_local import translation_reference_hellwig as h
        self.make(h.NAME,"sa","hellwig-rigveda","placeholder",3)
        base=c._dir(h.NAME,self.root);(base/"data").unlink()
        original=["1","1","1","1","1","agnim","1","agnim","agni","","","5705","4374367","0","NOUN","3","1","1","_","_",""]
        complete=["1","1","1","1","1","agnim","1","agnim","agni","","","5705","4374367","0","NOUN","3","1","1","_","_","","i1","Akk","m","ob","heu","0","0"]
        raw={"rigveda.csv":"#".join(h.ORIGINAL)+"\n"+"#".join(original)+"\n",
             "merged.csv":"$".join(h.MERGED)+"\n"+"$".join(complete)+"\n"+"$".join(complete[:13])}
        self.spec[h.NAME]["files"]={};self.spec[h.NAME]["counts"]={}
        for name,data in raw.items():
            b=data.encode();(base/name).write_bytes(b)
            self.spec[h.NAME]["files"][name]={"bytes":len(b),"sha256":hashlib.sha256(b).hexdigest()}
            self.spec[h.NAME]["counts"][name]=1 if name=="rigveda.csv" else 2
        verify=c.build(h.NAME,self.root,0)
        self.assertEqual(verify["incomplete_rows"],1)
        self.assertEqual(verify["annotation_layers"],{"merged":2,"morpho-lexical":1})
        hits=h.lookup("agnim",self.root)
        self.assertEqual({x["source_row"] for x in hits},{2})
        self.assertIn("heu",h.hint("Sanskrit","agnim",self.root,2000))
        self.assertFalse(any(x.get("annotation_layer") for x in c.lookup("Sanskrit","agnim",self.root)))
        self.assertFalse(h.hint("French","agnim",self.root,2000))


    def test_historical_source_numbering_does_not_fabricate_passages(self):
        import json
        from deepthort_local import translation_reference_historical as h
        self.make(h.ASV,"en","historical-asv",json.dumps({
            "translation":"ASV: American Standard Version (1901)","books":[{"name":"Genesis","chapters":[{"chapter":1,"verses":[{"verse":1,"text":"First verse."},{"verse":2,"text":""}]}]}]}),2)
        self.make(h.GRIFFITH,"en","historical-griffith","MANDALA 1\nHYMN 1\n1. First stanza.\n2. Repeated anchor A.\n2. Repeated anchor B.\n",3)
        self.assertEqual(c.build(h.ASV,self.root,0)["empty_source_placeholders"],1)
        self.assertEqual(c.build(h.GRIFFITH,self.root,0)["ambiguous_source_numbering"],2)
        self.assertEqual(h.passage(h.ASV,"Genesis 1:1",self.root)["published_text"],"First verse.")
        self.assertIsNone(h.passage(h.ASV,"Genesis 1:2",self.root))
        self.assertEqual(h.passage(h.GRIFFITH,"1.1.1",self.root)["published_text"],"First stanza.")
        self.assertIsNone(h.passage(h.GRIFFITH,"1.1.2",self.root))
        self.assertFalse(c.lookup("en","First",self.root))

    def test_historical_pali_exact_verse_and_uncombined_reference(self):
        import json
        from deepthort_local import translation_reference_historical as h
        numbers=[str(i)+". Witness "+str(i) for i in range(1,424) if i not in (58,59)]
        numbers.insert(57,"58, 59. Combined witness")
        self.make(h.MULLER,"en","historical-muller","\nDHAMMAPADA\nChapter I. Example\n"+"\n".join(numbers)+"\n*** END OF",422)
        raw=json.dumps({"dhp1:1":"Mano pubbaṅgamā dhammā,","dhp1:2":"manoseṭṭhā manomayā.","dhp58:1":"Example verse fifty-eight.","dhp59:1":"Example verse fifty-nine.","dhp60:1":"Gap first.","dhp60:3":"Gap third."})
        self.make(h.PALI,"pi","pali-dhammapada-root",raw,4)
        root=c._dir(h.PALI,self.root)
        filename="dhp1-60_root-pli-ms.json"
        (root/"data").rename(root/filename)
        self.spec[h.PALI]["files"][filename]=self.spec[h.PALI]["files"].pop("data")
        self.spec[h.PALI]["counts"]={filename:4}
        self.assertEqual(c.build(h.PALI,self.root,0)["source_numbering_gaps"],1)
        self.assertEqual(c.build(h.MULLER,self.root,0)["entries"],422)
        self.assertTrue(h.pali_ready(self.root))
        full="Mano pubbaṅgamā dhammā, manoseṭṭhā manomayā."
        evidence=h.pali_evidence(full,self.root)
        self.assertEqual(evidence["published_reference_translation"]["quoted_published_translation"],"Witness 1")
        self.assertIn("Witness 1",h.pali_hint(full,self.root))
        self.assertFalse(h.pali_hint(full,self.root,10))
        self.assertIsNone(h.pali_evidence("Mano pubbaṅgamā dhammā,",self.root))
        self.assertIsNone(h.pali_evidence(full,self.root,2))
        self.assertNotIn("published_reference_translation",h.pali_evidence("Example verse fifty-eight.",self.root))
        self.assertIsNone(h.pali_evidence("Gap first. Gap third.",self.root))
        self.assertIsNone(h.passage(h.PALI,"60",self.root))
        (root/filename).write_text("corruption")
        self.assertFalse(h.pali_ready(self.root))
        self.assertIsNone(h.pali_evidence(full,self.root))

    def test_sinitic_separate_readings_and_definitions(self):
        from deepthort_local import translation_reference_sinitic as sinitic
        self.make(sinitic.MANDARIN,"zh","cedict","圖書館 图书馆 [tu2 shu1 guan3] /library/CL:家[jia1]/\n",1)
        self.make(sinitic.CANTONESE,"yue","canto","唔該 唔该 [wu2 gai1] {m4 goi1} /please/thank you/ # source comment\n",1)
        self.make(sinitic.READINGS,"yue","canto-readings","圖書館 图书馆 [tu2 shu1 guan3] {tou4 syu1 gun2}\n",1)
        for n in (sinitic.MANDARIN,sinitic.CANTONESE,sinitic.READINGS):
            self.assertEqual(c.build(n,self.root,0)["entries"],1)
        self.assertEqual(sinitic.lookup("Mandarin","图书馆",self.root)[0]["glosses"][0],"library")
        self.assertFalse(sinitic.lookup("Mandarin","唔該",self.root))
        self.assertEqual(sinitic.lookup("Cantonese","唔該",self.root)[0]["jyutping"],"m4 goi1")
        readings=sinitic.lookup("Cantonese","圖書館",self.root)[0]
        self.assertTrue(readings["reading_only"])
        self.assertNotIn("glosses",readings)
        self.assertNotIn("definition_language",readings)
        self.assertFalse(sinitic.lookup("Cantonese","圖書館",self.root,reading_evidence=False))
        self.assertFalse(sinitic.hint("Cantonese","圖書館",self.root))
        self.assertIn("tou4 syu1 gun2",sinitic.hint("Cantonese","圖書館",self.root,category="sounds"))
        self.assertIn("library",sinitic.hint("Mandarin","我去圖書館。",self.root,1200))
        self.assertEqual(sinitic.reverse("Chinese","library",self.root)[0]["simplified"],"图书馆")
        self.assertFalse(sinitic.reverse("Chinese","CL:家[jia1]",self.root))
        self.assertFalse(sinitic.reverse("Cantonese","library",self.root))
        self.assertFalse(sinitic.reverse("Chinese","lib",self.root))
        from deepthort_local.translation_reference_db import reverse_lookup
        self.assertEqual(reverse_lookup("zh","library",self.root)[0]["target_form"],"圖書館")

    def test_african_wordnet_does_not_invent_cross_language_alignments(self):
        import io,zipfile
        from deepthort_local import translation_reference_african_wordnet as a
        data=io.BytesIO()
        with zipfile.ZipFile(data,"w") as z:
            for lex,lang in a.LEXICONS.items():
                # Deliberately repeat the suffix across all languages. That
                # must NEVER turn a local synonym into a bilingual match.
                entries=f'<LexicalEntry id="{lex}-ent-1"><Lemma writtenForm="{lang}word" partOfSpeech="n"/><Sense synset="{lex}-syn-test"><Example>{lang} example</Example></Sense></LexicalEntry>'
                if lang=="zu":
                    entries+=f'<LexicalEntry id="{lex}-ent-2"><Lemma writtenForm="local synonym" partOfSpeech="n"/><Sense synset="{lex}-syn-test"/></LexicalEntry><Synset id="{lex}-syn-test" ili="in" partOfSpeech="n"><Definition>local definition</Definition></Synset>'
                z.writestr(lex+".xml",f'<LexicalResource><Lexicon id="{lex}" language="{lang}">{entries}</Lexicon></LexicalResource>')
        self.make(a.NAME,"mul","african-wordnet","placeholder",12)
        base=c._dir(a.NAME,self.root);raw=data.getvalue()
        (base/"data").write_bytes(raw)
        self.spec[a.NAME]["files"]["data"]={"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}
        self.assertEqual(c.build(a.NAME,self.root,0)["entries"],12)
        hits=a.lookup("Zulu","zuword",self.root)
        self.assertEqual(hits[0]["synonyms"],["local synonym"])
        self.assertEqual(hits[0]["source_definitions"],["local definition"])
        self.assertNotIn("enword",str(hits))
        self.assertEqual(a.lookup("Ndebele","nrword",self.root)[0]["synonyms"],[])
        self.assertFalse(a.lookup("French","zuword",self.root))
        self.assertFalse(a.lookup("Zulu","enword",self.root))
        self.assertIn("same-language",a.hint("Zulu","zuword",self.root))
        self.assertFalse(c.lookup("mul","zu:zuword",self.root))

    def test_alt_exact_unique_identifiers_and_script_aware_source(self):
        import io,zipfile
        from deepthort_local import translation_reference_alt as a
        data=io.BytesIO()
        with zipfile.ZipFile(data,"w") as z:
            for name,body in {a.PREFIX:"",a.PREFIX+"README.txt":"Creative Commons Attribution 4.0 and Creative Commons Attribution 2.5",
                a.PREFIX+"URL.txt":"URL.100\thttps://example.invalid/article\n",
                a.PREFIX+"ChangeLog.txt":"fixture",a.PREFIX+"ALT-O-COCOSDA.pdf":"fixture"}.items():z.writestr(name,body)
            for file in a.FILES:
                # Keep IDs in different order, with one malformed and one
                # duplicate in Thai. No fallback to positional alignment.
                body="SNT.100.1\tFirst blue chair.\nSNT.100.2\tDifferent green chair.\n"
                if file=="my":body="SNT.100.2\tဒုတိယ ကုလားထိုင်\nSNT.100.1\tပထမ ကုလားထိုင်\n"
                if file=="th":body="SNT.100.1\tผิดหนึ่ง\nSNT.100.1\tผิดสอง\n"
                z.writestr(a.PREFIX+"data_"+file+".txt",body)
        self.make(a.NAME,"mul","alt-parallel","placeholder",28)
        raw=data.getvalue();base=c._dir(a.NAME,self.root);(base/"data").write_bytes(raw)
        self.spec[a.NAME]["files"]["data"]={"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}
        result=c.build(a.NAME,self.root,0)
        self.assertEqual(result["entries"],28)
        self.assertEqual(result["usable_rows"]["en-tokenized"],0)
        self.assertEqual(result["usable_rows"]["th"],0)
        rows=a.examples("en","my","Please bring the first blue chair.",self.root)
        self.assertEqual(rows[0]["source_id"],"SNT.100.1")
        self.assertEqual(rows[0]["target"],"ပထမ ကုလားထိုင်")
        self.assertFalse(a.examples("en","th","Please bring the first blue chair.",self.root))
        self.assertFalse(a.examples("en","my","First blue chair.",self.root))
        self.assertTrue(a._tokens("ကုလားထိုင်","my"))
        self.assertFalse(c.lookup("mul","en:first",self.root))

    def test_talpco_alignment_and_interpersonal_annotations(self):
        import io,zipfile,json
        from deepthort_local import translation_reference_talpco as t
        data=io.BytesIO()
        sentences="1001\tThe teacher reads a blue book.\n1002\tThe gardener drinks water.\n"
        with zipfile.ZipFile(data,"w") as z:
            z.writestr(t.PREFIX+"readme.md","Creative Commons Attribution 4.0 International (CC BY 4.0)")
            for file,lang in t.FILES.items():
                stem=t.PREFIX+("eng" if file=="eng-US" else file)+"/data_"+file
                text=sentences if lang!="th" else "1002\tคนสวนดื่มน้ำ\n1001\tครูอ่านหนังสือครับ\n"
                z.writestr(stem+".txt",text)
                if lang=="th":
                    z.writestr(stem+"-IPSpkr.csv","1001,male,,,,,,,,\n1002,,,,,,,,,\n")
                    z.writestr(stem+"-IPLex.csv","1001,,,,,,,,,,\n0,ครับ,male,,,,,,,,\n<EOS>,,,,,,,,,,\n1002,,,,,,,,,,\n<EOS>,,,,,,,,,,\n")
                if lang=="jv":
                    z.writestr(stem+"-prosub.jsonl",'{"id":0,"text":"1001\\tThe teacher reads a "blue" book.","label":[]}\n'+json.dumps({"id":1,"text":"1002\tThe gardener drinks water.","label":[]})+"\n")
        self.make(t.NAME,"mul","talpco","placeholder",20)
        raw=data.getvalue();base=c._dir(t.NAME,self.root);(base/"data").write_bytes(raw)
        self.spec[t.NAME]["files"]["data"]={"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}
        result=c.build(t.NAME,self.root,0)
        self.assertEqual(result["entries"],20)
        self.assertEqual(result["annotation_gaps"],{"pronoun_malformed_json":1,"pronoun_text_mismatch":0})
        rows=t.examples("en","th","The teacher reads a different blue book.",self.root)
        self.assertEqual(rows[0]["source_id"],"1001")
        self.assertEqual(rows[0]["target"],"ครูอ่านหนังสือครับ")
        self.assertEqual(rows[0]["target_context"]["speaker"],{"gender":"male"})
        self.assertFalse(t.examples("en","th","The teacher reads a blue book.",self.root))
        self.assertFalse(c.lookup("mul","en:teacher",self.root))

    def test_salt_full_partitions_and_translation_hints(self):
        import json
        from deepthort_local import translation_reference_salt as salt
        name=salt.NAME
        self.make(name,"mul","salt-parallel","placeholder",3)
        base=c._dir(name,self.root);(base/"data").unlink()
        def row(english,luganda):
            return {"text":{"eng":english,"lug":luganda,"ach":"Atye ki peko.","lgg":"Ma vu azo.","teo":"Aja eong.","nyn":"Niinye."}}
        files={};counts={}
        for split,records in {"train":[row("I have a high fever today.","Nina omusujja."),row("I have a high fever tomorrow.","")],
                              "dev":[row("I have a high fever now.","Dev answer.")],
                              "test":[row("I have a high fever this morning.","Test answer.")]}.items():
            filename="salt-"+split+"-v1.2.jsonl"
            data="".join(json.dumps(r)+"\n" for r in records).encode()
            (base/filename).write_bytes(data)
            files[filename]={"bytes":len(data),"sha256":hashlib.sha256(data).hexdigest()}
            counts[filename]=len(records)
        self.spec[name].update(files=files,counts=counts,license="CC BY-SA 4.0",expected_empty_cells=1)
        result=c.build(name,self.root,0)
        self.assertEqual((result["entries"],result["empty_cells"]),(4,1))
        rows=salt.examples("en","lg","I have a high fever and nausea.",self.root)
        self.assertEqual([r["target"] for r in rows],["Nina omusujja."])
        self.assertTrue(all(r["source_group"]=="train" for r in rows))
        self.assertEqual(salt.examples("en","lg","I have a high fever today.",self.root),[])
        self.assertEqual(c.lookup("en","fever",self.root),[]) # not a bilingual dictionary

    def test_mwspc_register_examples_preserve_source_and_exclude_exact(self):
        from deepthort_local import translation_reference_mwspc as mw
        raw=("spoken_style,written_style\n"
             "သူစာအုပ်ဖတ်တယ်။,သူစာအုပ်ဖတ်သည်။\n"
             "သူစာအုပ်ကိုဖတ်တယ်။,သူစာအုပ်ကိုဖတ်သည်။\n")
        self.make(mw.NAME,"my","mwspc-register",raw,2)
        c.build(mw.NAME,self.root,0)
        rows=mw.lookup("my","သူစာအုပ်ဖတ်တယ်။",self.root)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["spoken_style"],"သူစာအုပ်ကိုဖတ်တယ်။")
        self.assertEqual(rows[0]["source_row"],3)
        self.assertTrue(rows[0]["advisory_only"])
        self.assertIn("not independently verified",mw.hint("my","သူစာအုပ်ဖတ်တယ်။",self.root,max_chars=1000))
        self.assertEqual(mw.lookup("en","သူစာအုပ်ဖတ်တယ်။",self.root),[])

    def test_mow_exact_and_context_semantic_groups(self):
        from deepthort_local import translation_reference_mow as mow
        raw="## MOW 0.1.3\tmya\tCC BY 4.0\n00007846-n\tmya:lemma\tလူ\n00007846-n\tmya:lemma\tပုဂ္ဂိုလ်\n00007846-n\tmya:lemma\tလူ\n00007847-n\tmya:lemma\tလူ\n"
        self.make(mow.NAME,"my","mow-semantic",raw,2)
        self.spec[mow.NAME]["expected_source_rows"]=4
        result=c.build(mow.NAME,self.root,0)
        self.assertEqual((result["entries"],result["forms"],result["source_rows"]),(2,3,4))
        rows=mow.lookup("my","လူ",self.root)
        self.assertEqual(rows[0]["members"],["လူ","ပုဂ္ဂိုလ်"])
        self.assertEqual(rows[0]["source_lines"],[2,3,4])
        self.assertEqual(len(rows),2)
        self.assertEqual(mow.lookup("en","လူ",self.root),[])
        self.assertIn("substring candidate",mow.hint("my","လူများ",self.root,substring=True))
        self.assertEqual(c.lookup("my","လူ",self.root),[]) # not bilingual lexical glosses

    def test_historical_ocr_page_and_exact_headword_candidate(self):
        from deepthort_local import translation_reference_historical_ocr as ocr
        raw='<DjVuXML><BODY><OBJECT usemap="swahilienglishdi00madauoft_0001.djvu"><HIDDENTEXT><LINE><WORD>Angalia,</WORD><WORD>v.</WORD><WORD>observe.</WORD></LINE><LINE><WORD>Additional</WORD><WORD>example.</WORD></LINE><LINE><WORD>Anguka,</WORD><WORD>v.</WORD><WORD>fall.</WORD></LINE></HIDDENTEXT></OBJECT><OBJECT usemap="swahilienglishdi00madauoft_0002.djvu"><HIDDENTEXT/></OBJECT></BODY></DjVuXML>'
        self.make(ocr.NAME,"sw","historical-ocr",raw,2)
        self.spec[ocr.NAME]["expected_word_count"]=8
        result=c.build(ocr.NAME,self.root,0)
        self.assertEqual((result["entries"],result["word_count"]),(2,8))
        rows=ocr.lookup("sw","angalia",self.root)
        self.assertTrue(rows[0]["ocr_unverified"])
        self.assertEqual((rows[0]["ocr_line"],rows[0]["excerpt"]),(1,"Angalia, v. observe. Additional example."))
        self.assertEqual(ocr.lookup("sw","observe",self.root),[])
        self.assertEqual(c.lookup("sw","angalia",self.root),[])

    def test_steere_complete_pages_direction_and_advisory_context(self):
        from deepthort_local import translation_reference_steere as steere
        raw='<DjVuXML><BODY><OBJECT usemap="handbookswahili00stee_0051.djvu"><LINE><WORD>Anchor,</WORD><WORD>nanga.</WORD></LINE></OBJECT><OBJECT usemap="handbookswahili00stee_0275.djvu"><LINE><WORD>Ahidi</WORD><WORD>ku-,</WORD><WORD>to</WORD><WORD>promise.</WORD></LINE></OBJECT><OBJECT usemap="handbookswahili00stee_0027.djvu"><LINE><WORD>Plural</WORD><WORD>forms.</WORD></LINE></OBJECT></BODY></DjVuXML>'
        self.make(steere.NAME,"sw","historical-steere",raw,3)
        self.spec[steere.NAME].update(expected_word_count=8,expected_headword_candidates={"en-sw":1,"sw-en":1,"grammar-context":0})
        result=c.build(steere.NAME,self.root,0)
        self.assertEqual(result["entries"],3)
        self.assertEqual(steere.lookup("en","anchor",self.root)[0]["direction"],"en-sw")
        self.assertIn("promise",steere.lookup("sw","ahidi",self.root)[0]["excerpt"])
        self.assertEqual(steere.lookup("sw","anchor",self.root),[])
        self.assertTrue(steere.lookup("sw","plural",self.root,grammar=True)[0]["ocr_unverified"])
        self.assertEqual(c.lookup("sw","ahidi",self.root),[])
        self.assertIn("uncertain",steere.translation_hint("sw","en","Ahidi jambo",self.root))
        self.assertEqual(steere.translation_hint("sw","fr","Ahidi",self.root),"")
        self.assertEqual(steere.hint("sw","ahidi",self.root,max_chars=10),"")

    def test_complete_native_myanmar_dictionary_preserves_senses_and_nulls(self):
        from deepthort_local import translation_reference_my_wiktionary as m
        import json
        rows=[{"word":"လူ","mlcts":"/lu/","ipa":None,"pos":"နာမ်","definitions":["လူတစ်ယောက်"],"classifier":None},
              {"word":"လူ","mlcts":"/lu/","ipa":None,"pos":"ကြိယာ","definitions":None,"classifier":None}]
        raw="\n".join(json.dumps(x,ensure_ascii=False) for x in rows)+"\n"
        self.make(m.NAME,"my","my-wiktionary-native",raw,2)
        self.spec[m.NAME].update(expected_headwords=1,expected_definitions=1,expected_romanizations=2,expected_ipa=0,expected_classifiers=0)
        result=c.build(m.NAME,self.root,0)
        self.assertEqual((result['entries'],result['headwords'],result['definitions']),(2,1,1))
        hits=m.lookup('my','လူ',self.root)
        self.assertEqual(len(hits),2)
        self.assertEqual(hits[0]['match'],'exact')
        self.assertIsNone(hits[1]['definitions'])
        self.assertIn('CC BY-SA',hits[0]['license'])
        self.assertIn('https://my.wiktionary.org/wiki/',hits[0]['source_page'])
        self.assertEqual(m.lookup('my','သူသည်လူတစ်ယောက်',self.root)[0]['match'],'substring candidate')
        self.assertEqual(c.lookup('my','လူ',self.root),[])
        from unittest.mock import patch
        from deepthort_local.book_translation import _target_native_lexical_hint
        with patch('deepthort_local.translation_reference_db.ROOT',self.root):
            hint=_target_native_lexical_hint('Burmese','လူ','သူသည်လူတစ်ယောက်')
            self.assertIn('Target candidate A only',hint)
            self.assertIn('Target candidate B only',hint)
            self.assertIn('not evidence that the source was translated accurately',hint)
            self.assertEqual(_target_native_lexical_hint('English','လူ'),'')

    def test_bundled_complete_judson_grammar(self):
        from deepthort_local import translation_reference_judson_grammar as j
        c=j.coverage()
        self.assertEqual((c['pages'],c['characters']),(48,75182))
        self.assertIn('Wikisource contributors',c['attribution'])
        self.assertEqual(c['proofread_levels'],[3,4])
        self.assertIn('1883',j.page(5)['text'])
        self.assertIn('Notes',j.page(52)['text'])
        self.assertIsNone(j.page(53))
        rows=j.lookup('my','လူတို့',2)
        self.assertEqual(rows[0]['scan_page'],17)
        self.assertTrue(rows[0]['historical'])
        self.assertIn('plural',rows[0]['excerpt'])
        self.assertEqual(j.lookup('en','လူတို့'),[])
        self.assertLessEqual(len(j.hint('my','လူတို့',max_chars=400)),400)
        self.assertIn('Historical',j.hint('my','လူတို့'))

    def test_icelandic_idiom_licensed_full_record_and_context(self):
        from deepthort_local import translation_reference_icelandic as i
        import io,zipfile
        b=io.BytesIO()
        with zipfile.ZipFile(b,"w") as z:
            z.writestr("Idiomatic_expressions.tsv","\t".join(i.IDIOM_FIELDS)+"\n"+"\t".join(["<NP> gefa upp andann","<NP> give up the ghost","<NP> deyja","<NP> die","Sigurður gaf upp andann","Sigurður gave up the ghost","Sigurður dó","Sigurður died","andi"])+"\n")
        raw=b.getvalue()
        self.spec[i.IDIOMS]={"repo":"test","revision":"test","language":"is","format":"is-idioms","license":"CC BY 4.0","citation":"Synthetic fixture","files":{"idioms.zip":{"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}},"counts":{"idioms.zip":1}}
        d=c._dir(i.IDIOMS,self.root);d.mkdir(parents=True);(d/"idioms.zip").write_bytes(raw)
        self.assertEqual(c.build(i.IDIOMS,self.root,0)["entries"],1)
        result=i.lookup("is","Sigurður gaf upp andann",self.root)
        self.assertEqual(result[0]["fields"]["Target sense"],"<NP> die")
        self.assertEqual(i.lookup("is","andi",self.root),[])
        self.assertTrue(i.lookup("is","andi",self.root,keywords=True))
        self.assertTrue(i.lookup("en","Sigurður gave up the ghost",self.root))
        self.assertIn("contextual candidates",i.hint("is","Sigurður gaf upp andann",self.root))
        self.assertEqual(c.lookup("is","gefa upp andann",self.root),[])

    def test_wordweb_duplicate_rdf_ids_and_typed_relation(self):
        from deepthort_local import translation_reference_wordweb as w
        import io,zipfile
        rdf='<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns:o="http://www.w3.org/ns/lemon/ontolex#" xmlns:v="http://www.w3.org/ns/lemon/vartrans#" xmlns:s="http://www.w3.org/2004/02/skos/core#" xmlns:r="http://www.w3.org/2000/01/rdf-schema#">'
        def node(i,t,p):return '<rdf:Description rdf:about="'+i+'"><rdf:type rdf:resource="'+t+'"/>'+p+'</rdf:Description>'
        def ref(t,i):return '<'+t+' rdf:resource="'+i+'"/>'
        ns="http://www.w3.org/ns/lemon/ontolex#"
        for value in ("hundur","hundi"):
            rdf+=node("f1",ns+"Form",'<o:writtenRep>'+value+'</o:writtenRep>')
        rdf+=node("f2",ns+"Form","<o:writtenRep>seppi</o:writtenRep>")
        rdf+=node("entry1",ns+"Word",ref("o:canonicalForm","f1"))
        rdf+=node("entry2",ns+"Word",ref("o:canonicalForm","f2"))
        rdf+=node("s1",ns+"LexicalSense",ref("o:isSenseOf","entry1")+ref("o:reference","c1"))
        rdf+=node("s2",ns+"LexicalSense",ref("o:isSenseOf","entry2")+ref("o:reference","c2"))
        rdf+=node("c1","http://www.w3.org/2004/02/skos/core#Concept","<r:label>Hundur</r:label>")
        rdf+=node("rel","http://www.w3.org/ns/lemon/vartrans#SenseRelation",ref("v:source","s1")+ref("v:target","s2")+ref("v:category","http://www.lexinfo.net/ontology/2.0/lexinfo#synonym"))
        rdf+='</rdf:RDF>'
        b=io.BytesIO()
        with zipfile.ZipFile(b,"w") as z:z.writestr("ordanet.rdf",rdf)
        raw=b.getvalue()
        self.spec[w.NAME]={"repo":"test","revision":"test","language":"is","format":"is-wordweb","license":"CC BY 4.0","citation":"Synthetic fixture","files":{"wordweb.zip":{"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}},"counts":{"wordweb.zip":9},"expected_audit":{"types":{"Form":3,"Word":2,"LexicalSense":2,"Concept":1,"SenseRelation":1},"written_representations":3,"grammar_links":0}}
        d=c._dir(w.NAME,self.root);d.mkdir(parents=True);(d/"wordweb.zip").write_bytes(raw)
        self.assertEqual(c.build(w.NAME,self.root,0)["entries"],9)
        hit=w.lookup("is","hundi",self.root,"synonyms")[0]
        self.assertEqual(set(hit["lemmas"]),{"hundur","hundi"})
        self.assertEqual(hit["senses"][0]["concept_labels"],["Hundur"])
        self.assertEqual(hit["senses"][0]["relations"][0]["related_lemmas"],["seppi"])
        self.assertEqual(w.lookup("is","hundi",self.root,"antonyms"),[])
        self.assertEqual(c.lookup("is","hundur",self.root),[])

    def test_volubilis_complete_rows_and_scoped_bilingual_evidence(self):
        from deepthort_local import translation_reference_volubilis as v
        import io,zipfile,xml.etree.ElementTree as ET
        root=ET.Element(v.NS+"worksheet");data=ET.SubElement(root,v.NS+"sheetData")
        def addrow(n,cells,formula=False):
            row=ET.SubElement(data,v.NS+"row",r=str(n))
            for index,value in enumerate(cells):
                if value is None:continue
                letter=chr(65+index) if index<26 else "A"+chr(65+index-26)
                cell=ET.SubElement(row,v.NS+"c",r=letter+str(n),t="inlineStr")
                if formula:ET.SubElement(cell,v.NS+"f").text="1+1"
                ET.SubElement(ET.SubElement(cell,v.NS+"is"),v.NS+"t").text=value
        addrow(1,["VOLUBILIS Mundo",None,"v. 26.3 (Nov. 2026)"])
        addrow(2,v.HEADERS)
        row=[None]*35
        for k,value in {"th":"แมว","en":"cat; feline","fr":"chat","type":"n.","thaiphon":"maeo","synonyms":"วิฬาร์","lo":"ແມວ"}.items():row[v.COLUMNS.index(k)]=value
        addrow(3,row)
        def archive():
            b=io.BytesIO()
            with zipfile.ZipFile(b,"w") as z:
                z.writestr("xl/sharedStrings.xml",'<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"/>')
                z.writestr("xl/worksheets/sheet1.xml",ET.tostring(root))
            return b.getvalue()
        raw=archive()
        self.spec[v.NAME]={"repo":"test","revision":"test","language":"th","format":"th-volubilis","license":"CC BY-SA 4.0","citation":"Synthetic fixture","files":{"mundo.xlsx":{"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}},"counts":{"mundo.xlsx":1},"expected_audit":{"rows":1,"columns":{k:1 for k in ("th","en","fr","type","thaiphon","synonyms","lo")},"links":{"th":1,"en":3,"fr":1,"lo":1}}}
        d=c._dir(v.NAME,self.root);d.mkdir(parents=True);(d/"mundo.xlsx").write_bytes(raw)
        self.assertEqual(c.build(v.NAME,self.root,0)["entries"],1)
        self.assertEqual(v.lookup("en","feline",self.root)[0]["data"]["en"],"cat; feline")
        self.assertIn("แมว",v.translation_hint("en","th","The cat",self.root))
        self.assertIn("chat",v.translation_hint("th","fr","แมว",self.root))
        from deepthort_local import translation_reference_thai_runtime as rt
        with patch.object(rt,"tokenize",return_value=None):
            self.assertEqual(v.translation_hint("th","en","ขแมว",self.root),"")
        with patch.object(rt,"tokenize",return_value=["อย่า","แมว"]):
            self.assertIn("cat",v.translation_hint("th","en","อย่าแมว",self.root))
        with patch.object(rt,"version",side_effect=rt.PackageNotFoundError("pythainlp")):
            self.assertIsNone(rt.tokenize("แมว"))
            self.assertEqual(rt.grammar_hint("th","แมว"),"")
            self.assertEqual(rt.lexical_hint("th","แมว","synonyms"),"")

        self.assertEqual(v.translation_hint("en","fr","cat",self.root),"")
        self.assertEqual(v.hint("en","cat",self.root,category="sounds"),"")
        self.assertIn("maeo",v.hint("th","แมว",self.root,category="sounds"))
        self.assertIn("วิฬาร์",v.hint("th","แมว",self.root,category="synonyms"))
        self.assertFalse(c.lookup("th","แมว",self.root))
        self.assertEqual(c.verify(v.NAME,self.root)["rows"],1)
        addrow(4,row,formula=True)
        broken=self.root/"broken.xlsx";broken.write_bytes(archive())
        with self.assertRaisesRegex(ValueError,"formula"):list(v.entries(broken))

if __name__=="__main__":unittest.main()


class WrightDialectTests(unittest.TestCase):
    def test_full_ocr_blocks_and_explicit_dialect_lookup(self):
        from deepthort_local import translation_reference_edd as e
        from deepthort_local.translation_reference_db import reference_question
        with TemporaryDirectory() as directory:
            root=Path(directory)
            name="englishdialectdi01wrig_djvu.txt"
            raw=("front matter\n"*31+"BAIRN, sb. Sc. A child.\n"
                 "Dialect examples include wee bairns and dreich weather.\n"
                 "BIDE, v. To wait.\n").encode()
            spec={e.NAME:{"repo":"test","revision":"test","language":"en","format":"historical-edd","license":"Public domain","citation":"Wright","files":{name:{"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),"url":e.source_url(name)}},"counts":{name:2},"expected_ocr_lines":34,"expected_headword_candidates":2}}
            base=root/"classical-lexica"/e.NAME
            base.mkdir(parents=True);(base/name).write_bytes(raw)
            with patch.object(c,"sources",return_value=spec):
                audit=c.build(e.NAME,root,0)
                self.assertEqual(audit["ocr_lines"],34)
                self.assertEqual(audit["headword_candidates"],2)
                hit=e.lookup("bairn",root)[0]
                self.assertEqual(hit["ocr_line"],32)
                self.assertEqual(hit["volume"],1)
                self.assertIn("dreich weather",hit["excerpt"])
                self.assertNotIn("BIDE",hit["excerpt"])
                self.assertIn("text occurrence",e.lookup("dreich",root)[0]["match"])
                self.assertEqual(e.lookup("notaword",root),[])
                self.assertIn("A child",reference_question('What does "bairn" mean in Scots?',root))
                self.assertEqual(e.question('What does "bairn" mean in French?',root),"")
                self.assertEqual(e.question('What does "bairn" mean in Scots?',root,20),"")
                self.assertEqual(c.lookup("en","bairn",root),[])
            with self.assertRaises(ValueError):e.source_url("../../untrusted")


class WikiDIRDialectTests(unittest.TestCase):
    def test_title_variant_direction_and_scope(self):
        import json
        from deepthort_local import translation_reference_wikidir as w
        from deepthort_local.translation_reference_db import reference_question
        with TemporaryDirectory() as directory:
            root=Path(directory);rel="dictionaries/als.jsonl";name="wikidir-gsw"
            rows=[{"de_id":"3215","de_title":"Zürich","dial_id":"12","dial_title":"Züri","variants":["Züry"]}]
            raw=("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows)).encode()
            spec={name:{"repo":"rlitschk/wikidir","revision":w.REVISION,"language":"gsw","format":"wikidir-variants","license":"Apache-2.0","citation":"WikiDIR","files":{rel:{"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),"url":w.source_url(rel)}},"counts":{rel:1},"expected_variants":1}}
            base=root/"classical-lexica"/name
            (base/"dictionaries").mkdir(parents=True);(base/rel).write_bytes(raw)
            with patch.object(c,"sources",return_value=spec):
                self.assertEqual(c.build(name,root,0)["variants"],1)
                self.assertIn("Zürich",w.lookup("gsw","Züry",root)[0]["standard_title"])
                self.assertIn("not Swiss-only",w.lookup("Swiss German","Züry",root)[0]["dialect_scope"])
                self.assertEqual(w.lookup("als","Züry",root),[])
                self.assertEqual(w.lookup("gsw","Zürich",root),[])
                self.assertEqual(w.lookup("gsw","Züry",root,direction="standard"),[])
                self.assertIn("Züri",w.hint("de","gsw","Ich gehe nach Zürich",root))
                self.assertIn("Zürich",w.hint("gsw","en","Züry",root))
                self.assertIn("unverified",w.hint("gsw","en","Züry",root))
                self.assertEqual(w.hint("en","en","Züry",root),"")
                self.assertIn("WikiDIR",reference_question('What does "Züry" mean in Swiss German?',root))
                self.assertEqual(c.lookup("gsw","Züry",root),[])
            with self.assertRaises(ValueError):w.source_url("../unknown.jsonl")


class BosworthTollerTests(unittest.TestCase):
    def test_complete_source_includes_deleted_but_excludes_from_lookup(self):
        import csv
        import io
        from deepthort_local import translation_reference_bosworth as b
        from deepthort_local.translation_reference_classical import translation_hint
        with TemporaryDirectory() as directory:
            root=Path(directory)
            stream=io.StringIO(newline="")
            w=csv.writer(stream,delimiter=";")
            w.writerow(["id","headword","body"])
            w.writerow(["1","cýning",'<entry id="000001" delete="0"><checked>1</checked><form><orth>cýning</orth><search>cýning</search></form><gramGrp><pos>noun</pos></gramGrp><column><def><equiv lang="eng">king</equiv><equiv lang="lat">rex</equiv></def><etym>Historical note</etym><examples><ex><oe>se cyning</oe><trans lang="eng">the king</trans><references>ref</references></ex></examples></column></entry>'])
            w.writerow(["2","deleted",'<entry id="000002" delete="1"><checked>0</checked><form><orth>deleted</orth><search>deleted</search></form><gramGrp/><column><def>do not show</def></column></entry>'])
            raw=stream.getvalue().encode()
            spec={b.NAME:{"repo":"test","revision":"test","language":"ang","format":"bosworth-toller","license":"CC BY 4.0","citation":"Bosworth–Toller fixture","files":{b.FILENAME:{"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),"url":b.URL}},"counts":{b.FILENAME:2},"expected_deleted":1,"expected_checked":1,"expected_definitions":2}}
            base=root/"classical-lexica"/b.NAME
            base.mkdir(parents=True);(base/b.FILENAME).write_bytes(raw)
            with patch.object(c,"sources",return_value=spec):
                self.assertEqual(c.build(b.NAME,root,0)["entries"],2)
                hit=c.lookup("Old English","cyning",root)[0]
                self.assertIn("king",hit["glosses"])
                self.assertTrue(hit["editor_checked"])
                self.assertEqual(hit["equivalents_by_source_language"]["lat"],["rex"])
                self.assertEqual(hit["attested_examples"][0]["translations"][0]["text"],"the king")
                self.assertEqual(c.lookup("ang","deleted",root),[])
                self.assertEqual(c.lookup("en","cyning",root),[])
                self.assertIn("king",translation_hint("ang","cyning",root,max_chars=1000))
                self.assertIn("Historical note",c.hint("ang","cyning",root,max_chars=1200,category="etymology_text"))
            with self.assertRaises(ValueError):b.source_url("../arbitrary")

class PetersonAvestanTests(unittest.TestCase):
    def test_index_surface_annotations_without_inventing_senses(self):
        from deepthort_local import translation_reference_avestan as a
        raw = b"""<DL><DT>illustration<DD>not a record</DL>
<H3>Avestan dictionary - A</H3><DL COMPACT>
<DT>a&ecirc;sma [-]<DD>n. firewood, fuel
<DT>... a&ecirc;sman&atilde;m<DD>11 (plG)
<DT>ahura [-]<DD>79 (IV, duNA) Ahura; the Lord, God
<DT><DD>second source annotation
<DT>uz- [us-]
<DT>[d&acirc;ta]<DD>given, dedicated
</DL>"""
        with TemporaryDirectory() as directory:
            root=Path(directory)
            spec={a.NAME:{"repo":"test","revision":"test","language":"ae","format":"avestan-peterson","license":"CC BY 4.0","citation":"Peterson fixture","files":{a.FILENAME:{"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),"url":a.URL}},"counts":{a.FILENAME:5},"expected_variants":1,"expected_continuations":1,"expected_missing_annotations":1,"expected_reference_only":1}}
            base=root/"classical-lexica"/a.NAME
            base.mkdir(parents=True)
            (base/a.FILENAME).write_bytes(raw)
            with patch.object(c,"sources",return_value=spec):
                self.assertEqual(c.build(a.NAME,root,0)["entries"],5)
                hit=c.lookup("Avestan","aêsmanãm",root)[0]
                self.assertEqual(hit["source_annotations"],["11 (plG)"])
                self.assertEqual(hit["glosses"],[])
                self.assertNotIn("firewood",c.translation_hint("ave","aêsmanãm",root))
                self.assertIn("11 (plG)",c.translation_hint("ave","aêsmanãm",root))
                self.assertEqual(c.lookup("ae","ahura",root)[0]["source_annotations"][1],"second source annotation")
                self.assertEqual(c.lookup("ae","us-",root),[])
                self.assertIn("bracketed",c.lookup("ae","dâta",root)[0]["match"])
                self.assertEqual(c.lookup("en","ahura",root),[])
                self.assertEqual(c.lookup("ae","illustration",root),[])
            with self.assertRaises(ValueError):
                a.source_url("arbitrary")
