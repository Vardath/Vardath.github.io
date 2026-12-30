import hashlib, io, tarfile, tempfile, unittest
from pathlib import Path
from unittest.mock import patch, Mock
from deepthort_local import translation_reference_klingon as k, translation_reference_conlangs as c
from deepthort_local import translation_reference_db as db, book_translation as b

def entry(word,pos,gloss,extra=""):
    return ('<table name="mem"><column name="entry_name">'+word+'</column><column name="part_of_speech">'+pos+'</column><column name="definition">'+gloss+'</column>'+extra+'</table>').encode()

class KlingonReference(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
        archive,_=k._paths(self.root);archive.parent.mkdir()
        files={name:b"" for name in k.FILES[1:]}
        files[k.FILES[1]]=entry("baq","v:t","terminate, discontinue",'<column name="notes">excluded long note</column><column name="definition_de">beenden</column>')+entry("baQ","v","be fresh")
        files[k.FILES[-1]]=entry("x","n","extra")+entry("a long sentence","sen","excluded sentence")
        files["LICENSE"]=b"Apache License"
        with tarfile.open(archive,"w:gz") as tar:
            for name,data in files.items():
                info=tarfile.TarInfo("klingon-assistant-data-"+k.REVISION+"/"+name);info.size=len(data);tar.addfile(info,io.BytesIO(data))
        p=patch.object(k,"SOURCE",{"bytes":archive.stat().st_size,"sha256":hashlib.sha256(archive.read_bytes()).hexdigest()})
        p.start();self.addCleanup(p.stop)
    def test_case_and_provenance(self):
        self.assertIsNone(k.named_language("Klingon",self.root))
        self.assertEqual(k.build(self.root,0)["lexical_records"],3)
        self.assertTrue(k.ready(self.root))
        self.assertEqual(c.named_language("Klingon",self.root),("Klingon",k.CODE))
        self.assertEqual(k.lookup(k.CODE,"baq",self.root)[0]["glosses"]["en"],"terminate, discontinue")
        self.assertEqual(k.lookup(k.CODE,"baQ",self.root)[0]["glosses"]["en"],"be fresh")
        self.assertFalse(k.lookup(k.CODE,"BAQ",self.root))
        self.assertEqual(k.lookup(k.CODE,"beenden",self.root,True,gloss_language="de")[0]["word"],"baq")
        self.assertEqual(k.lookup(k.CODE,"terminate",self.root,True)[0]["word"],"baq")
        self.assertIn("mixed",k.lookup(k.CODE,"x",self.root)[0]["section"])
        self.assertNotIn("excluded",k.hint(k.CODE,"baq baQ",self.root))
        self.assertFalse(k.lookup(k.CODE,"a long sentence",self.root))
        self.assertIn("baQ",db.reference_question('What does "baQ" mean in Klingon?',self.root))
    def test_explicit_route(self):
        k.build(self.root,0)
        with patch.object(k,"named_language",side_effect=lambda name:("Klingon",k.CODE) if name.casefold()=="klingon" else None):
            self.assertEqual(b.inline_request("Translate from Klingon to English: baQ"),("English","baQ","Klingon"))
            self.assertEqual(b.inline_request("Translate from English to Klingon: fresh"),("Klingon","fresh","English"))
            client=Mock();client.chat.return_value='{"status":"draft","draft":"fresh","note":""}'
            with patch.object(k,"hint",return_value="KLINGON_FIXTURE"),patch.object(b,"_specialist_receipt") as neural,patch.object(b,"_protected_names",return_value=[]),patch.object(b,"_translation_lookup",return_value=None):
                status,draft,note=b._translate_fragment(client,"test","English","word","baQ",lambda:False,explicit_source="Klingon")
                self.assertEqual((status,draft),("uncertain","fresh"));neural.assert_not_called()
                self.assertIn("KLINGON_FIXTURE",client.chat.call_args.args[1])
    def test_tampered_archive(self):
        source,_=k._paths(self.root)
        source.write_bytes(source.read_bytes()+b"x")
        with self.assertRaises(ValueError):k.build(self.root,0)

if __name__=="__main__":unittest.main()
