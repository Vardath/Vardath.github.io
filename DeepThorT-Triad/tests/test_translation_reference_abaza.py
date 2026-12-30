"""Tapanta Abaza corpus must retain annotation language and provenance."""
import csv
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from deepthort_local import translation_reference_abaza as abaza
from deepthort_local import translation_reference_classical as classical

class AbazaCorpus(TestCase):
    def test_context_only_and_missing_annotations(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            base=root/"classical-lexica"/abaza.NAME
            base.mkdir(parents=True)
            path=base/abaza.FILENAME
            row=dict.fromkeys(abaza.COLUMNS,"")
            row.update(filename="fixture",sentence_id="1",language="abaz1241",text="example",translation="текст",
                       word_forms="ахча",morphonology="ахчА",gloss="деньги")
            with path.open("w",encoding="utf8",newline="") as out:
                writer=csv.DictWriter(out,fieldnames=abaza.COLUMNS)
                writer.writeheader()
                writer.writerows([row,{**row,"word_forms":"другое","gloss":"NA","morphonology":"NA"}])
            spec=dict(classical.sources()[abaza.NAME])
            spec.update(files={abaza.FILENAME:{"bytes":path.stat().st_size,"sha256":hashlib.sha256(path.read_bytes()).hexdigest()}},
                        counts={abaza.FILENAME:2},expected_usable=1,expected_sentences=1)
            with patch.object(classical,"sources",return_value={abaza.NAME:spec}):
                self.assertEqual(classical.build(abaza.NAME,root,reserve_bytes=0)["usable"],1)
                rows=abaza.lookup("ахча",root)
                self.assertEqual(rows[0]["source_gloss"],"деньги")
                self.assertEqual(rows[0]["gloss_language"],"ru")
                self.assertEqual(rows[0]["glosses"],[])
                self.assertEqual(classical.lookup("abq","ахча",root),[])
                self.assertEqual(abaza.lookup("другое",root),[])
                self.assertIn("Russian annotations",abaza.hint("abq","ахча",root))
                self.assertEqual(abaza.hint("ab","ахча",root),"")
