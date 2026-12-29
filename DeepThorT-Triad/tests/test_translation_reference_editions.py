from contextlib import closing
import gzip
import hashlib
import json
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from deepthort_local import translation_reference_editions as ed
from deepthort_local import translation_reference_full as full
from deepthort_local import translation_reference_db as ref

class NativeEditions(TestCase):
    def test_full_native_archive_install_lookup_verify(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            target=root/'wiktionary-edition-fr'
            target.mkdir()
            source=target/'full-reference.source.gz'
            with gzip.open(source,'wt',encoding='utf8') as f:
                f.write(json.dumps({"word":"chat","lang_code":"fr","lang":"French","senses":[{"glosses":["animal domestique"]}],"forms":[{"form":"chats"}],"sounds":[{"ipa":"/ʃa/"}]})+"\n")
                f.write(json.dumps({"title":"kat","redirect":"cat","pos":"hard-redirect"})+"\n")
                f.write(json.dumps({"word":"cat","lang_code":"en","lang":"English","senses":[{"glosses":["chat"]}]})+"\n")
            meta=dict(edition="fr",gloss_language="fr",url="https://kaikki.org/dictionary/downloads/fr/fr-extract.jsonl.gz",
                      revision="test",license="test",attribution="test",bytes=source.stat().st_size,
                      sha256=hashlib.sha256(source.read_bytes()).hexdigest(),records=3)
            with patch.object(ed,"sources",return_value={"fr":meta}):
                self.assertFalse(ed.coverage(root)[0]["installed"])
                self.assertEqual(ed.install_all(root,reserve_bytes=0),{"fr":3})
                ed.verify_all(root)
                entries=ed.lookup("fr","chats",root)
                self.assertEqual(entries[0]["definition_language"],"fr")
                self.assertEqual(entries[0]["data"]["senses"][0]["glosses"],["animal domestique"])
                self.assertEqual(ed.lookup("en","cat",root),[])
                self.assertEqual(ed.lookup("en","cat",root,all_editions=True)[0]["definition_language"],"fr")
                self.assertEqual(ed.lookup("en","kat",root,all_editions=True)[0]["redirect_from"],"kat")
                self.assertFalse(ed.lookup("fr","kat",root))
                self.assertTrue(any(e.get("definition_language")=="fr" for e in ref.lookup("fr","chat",root,category="sounds")))
                self.assertEqual(ed.coverage(root)[0]["language_codes"],2)
                with closing(sqlite3.connect(target/'full-reference.sqlite')) as db:
                    self.assertEqual(db.execute("SELECT COUNT(*) FROM reverse_gloss").fetchone()[0],0)
                source.write_bytes(b"changed")
                with self.assertRaises(ValueError):ed.verify_all(root)
