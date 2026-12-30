import hashlib,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch,MagicMock
from deepthort_local import translation_reference_navi as n
from deepthort_local import translation_reference_db as db,translation_reference_conlangs as c,book_translation as b

class NaviReferenceTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.root=Path(t.name);base,_=n._paths(self.root);base.mkdir()
        data="""{{NaviHW|v|h|awn|u|ipa=ˈhau̯.nu|src=.}}
:protect, shelter
:{{NaviSE|n|tìhawnu|ipa=tɪ.ˈhau̯.nu|src=.}} protection

{{NaviHW|n|pay|ipa=pai|this=Form of {{navi|water}}}}
:water, liquid

? {{NaviHW|n.pl|sa=sample|sampleword|src=?}} sample

{{NaviHW|intj|kaltxì!|ipa=kal.ˈtʼɪ|src=.}}
:hello!

{{NaviHW|phrase|fictional phrase|src=FE}}
:do not index this phrase
""".encode("utf-8")
        self.file=base/"fixture.source";self.file.write_bytes(data)
        self.spec={"fixture":(1,len(data),hashlib.sha256(data).hexdigest())}
        p=patch.object(n,"SOURCES",self.spec);p.start();self.addCleanup(p.stop)
        grammar=b"==Plural number==\nPlural nouns denote at least four entities in this language.\n==Notes==\nExcluded note material.\n"
        (base/"grammar-fixture.source").write_bytes(grammar)
        q=patch.object(n,"GRAMMAR_SOURCES",{"grammar-fixture":(2,len(grammar),hashlib.sha256(grammar).hexdigest())});q.start();self.addCleanup(q.stop)
        self.receipt=n.build(self.root,0)
    def test_source_count_and_form_lookup(self):
        self.assertEqual(self.receipt["lexical_records"],5)
        self.assertEqual(self.receipt["excluded_phrases"],1)
        row=n.lookup(n.CODE,"hawnu",self.root)[0]
        self.assertEqual(row["positional_fields"],["h","awn","u"])
        self.assertIn("protect",row["glosses"]["en"])
        self.assertEqual(n.lookup(n.CODE,"water",self.root,reverse=True)[0]["word"],"pay")
        self.assertEqual(n.lookup(n.CODE,"kaltxì",self.root)[0]["word"],"kaltxì!")
        self.assertFalse(n.lookup(n.CODE,"fictional phrase",self.root))
        self.assertTrue(n.lookup(n.CODE,"sampleword",self.root)[0]["uncertain_source_form"])
    def test_routing_and_metadata(self):
        self.assertEqual(c.named_language("Na’vi",self.root),("Na'vi",n.CODE))
        hint=c.hint(n.CODE,"hawnu pay",self.root)
        self.assertIn("protect",hint)
        self.assertIn("not a verified translation",hint.lower())
        q=db.reference_question('What does the Na’vi word "pay" mean?',self.root)
        self.assertIn("liquid",q)
        self.assertIn("CC BY-SA 4.0",q)
    def test_grammar_lookup(self):
        query=db.reference_question("Explain Na’vi grammar for plural number",self.root)
        self.assertIn("at least four",query)
        self.assertNotIn("Excluded note material",query)
        self.assertIn("source_revision",query)
        self.assertGreater(self.receipt["grammar_sections"],0)
    def test_acquire_batches_pinned_revisions(self):
        with tempfile.TemporaryDirectory() as temp:
            payload={"query":{"pages":[{"revisions":[{"revid":1,"slots":{"main":{"content":self.file.read_text("utf8")}}},{"revid":2,"slots":{"main":{"content":(self.file.parent/"grammar-fixture.source").read_text("utf8")}}}]}]}}
            opener=MagicMock()
            response=MagicMock()
            response.read.return_value=json.dumps(payload).encode()
            response.geturl.side_effect=lambda:opener.open.call_args.args[0].full_url
            opener.open.return_value.__enter__.return_value=response
            with patch.object(n.urllib.request,"build_opener",return_value=opener):
                n.acquire(Path(temp),0)
            self.assertEqual(opener.open.call_count,1)
            self.assertIn("revids=1%7C2",opener.open.call_args.args[0].full_url)
            self.assertEqual(n.build(Path(temp),0),self.receipt)
    def test_source_tampering_does_not_pass_verification(self):
        data=self.file.read_bytes();self.file.write_bytes(b"x"+data[1:])
        with self.assertRaises(ValueError):n.verify(self.root)
    def test_incomplete_template_fails_closed(self):
        with self.assertRaises(ValueError):list(n._records("{{NaviHW|n|abc","fixture",1))
