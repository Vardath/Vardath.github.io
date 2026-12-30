import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock,patch
from deepthort_local import translation_reference_eldamo as e
from deepthort_local import book_translation as b
from deepthort_local import translation_reference_db as db

FIXTURE="""<word-data>
<language-cat id="late"><language name="Quenya" id="q"/><language name="Sindarin" id="s"/><language name="Khuzdul" id="kh"/><language name="Tengwar" id="teng"/></language-cat>
<language-cat id="neo"><language name="Neo-Quenya" id="nq"/></language-cat>
<word l="q" v="alda" gloss="tree" speech="n"><ref source="Example/1"/><related l="q" v="orne"/><notes>Not a lexical gloss.</notes></word>
<word l="s" v="galadh" gloss="tree" speech="n"/>
<word l="kh" v="aglâb" gloss="language" speech="n"/>
<word l="nq" v="neo-word" gloss="new meaning" neo-version="1" mark="!"/>
<word l="q" v="long phrase" gloss="not a dictionary entry" speech="phrase"/>
</word-data>""".encode("utf8")
# The fixture is synthetic, not source material from the publisher.
class EldamoTests(unittest.TestCase):
    def setUp(self):
        t=TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
        source,_=e._paths(self.root);source.parent.mkdir()
        source.write_bytes(FIXTURE)
        patcher=patch.object(e,"SOURCE",{"bytes":len(FIXTURE),"sha256":hashlib.sha256(FIXTURE).hexdigest()})
        patcher.start();self.addCleanup(patcher.stop)
    def test_installed_and_separate_stages(self):
        self.assertIsNone(e.named_language("Quenya",self.root))
        self.assertEqual(e.build(self.root,0),{"language_stages":5,"lexical_records":4})
        self.assertTrue(e.ready(self.root));self.assertEqual(e.named_language("Quenya",self.root),("Quenya","eldamo:q"))
        self.assertEqual(e.named_language("Dwarvish",self.root),("Khuzdul","eldamo:kh"))
        self.assertIsNone(e.named_language("Elvish",self.root));self.assertIsNone(e.named_language("Tengwar",self.root))
        self.assertEqual(e.lookup("Quenya","tree",self.root,reverse=True)[0]["word"],"alda")
        self.assertEqual(e.lookup("Sindarin","tree",self.root,reverse=True)[0]["word"],"galadh")
        self.assertFalse(e.lookup("Quenya","galadh",self.root))
        self.assertFalse(e.lookup("Quenya","long phrase",self.root))
        self.assertIn("not canon",e.lookup("Neo-Quenya","neo-word",self.root)[0]["status"])
        self.assertNotIn("Not a lexical gloss",e.hint("Quenya","alda",self.root))
        self.assertEqual(e.lookup("Quenya","alda",self.root)[0]["relations"][0]["relation"],"related")
        self.assertIn("orne",e.question('What is the etymology of "alda" in Quenya?',self.root))
        self.assertIn("alda",db.reference_question('What does "alda" mean in Quenya?',self.root))
        self.assertIn("galadh",e.question('Give the word for "tree" in Sindarin',self.root))
        self.assertIn("no matching",e.question('What does "galadh" mean in Quenya?',self.root).lower())
    def test_modified_source_rejected(self):
        source,_=e._paths(self.root);source.write_bytes(FIXTURE+b"x")
        with self.assertRaises(ValueError):e.build(self.root,0)
    def test_explicit_target_and_source_routing(self):
        e.build(self.root,0)
        with patch.object(e,"named_language",side_effect=lambda name:e_lookup(name)):
            self.assertEqual(b.inline_request('Translate into Quenya: a tree'),('Quenya','a tree'))
            self.assertEqual(b.inline_request('Translate from Quenya to English: alda'),('English','alda','Quenya'))
            self.assertEqual(b.inline_request('Translate from English to Quenya: tree'),('Quenya','tree','English'))
            self.assertIsNone(b.inline_request('Translate into Elvish: a tree'))
    def test_explicit_source_skips_unrelated_models_and_labels_uncertain(self):
        e.build(self.root,0)
        client=Mock();client.chat.return_value='{"status":"draft","draft":"tree","note":""}'
        with patch.object(e,"named_language",side_effect=lambda name:e_lookup(name)),patch.object(e,"hint",return_value=" ELDAMO_FIXTURE "),patch.object(b,"_specialist_receipt") as neural,patch.object(b,"_protected_names",return_value=[]),patch.object(b,"_translation_lookup",return_value=None):
            status,draft,note=b._translate_fragment(client,'test','English','word','alda',lambda:False,explicit_source='Quenya')
            self.assertEqual((status,draft),('uncertain','tree'));neural.assert_not_called()
            self.assertIn("Explicit source language is Quenya",client.chat.call_args.args[1])
            self.assertIn("ELDAMO_FIXTURE",client.chat.call_args.args[1])
def e_lookup(name):
    return {"quenya":("Quenya","eldamo:q"),"sindarin":("Sindarin","eldamo:s")}.get(name.casefold())
if __name__=="__main__":unittest.main()
