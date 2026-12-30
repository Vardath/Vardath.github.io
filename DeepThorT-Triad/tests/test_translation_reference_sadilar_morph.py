import hashlib
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from deepthort_local import translation_reference_classical as c
from deepthort_local import translation_reference_sadilar_morph as m


class NCHLTReferenceTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.name="sadilar-morph-ts"
        base=self.root/"classical-lexica"/self.name
        base.mkdir(parents=True)
        records={
            "data_TRAIN.ts.txt":"<LINE 0001>\nXikongomelo\tkongomelo\txi[NPre7]-kongomelo[NRoot]\tN07\n<LINE >\nxana\txana\txana[Part]\tPART\nbad\tbad\tbad\t\tEXTRA\n",
            "data_TEST.ts.txt":"<LINE 0002>\nxivutiso\tvutiso\txi[NPre7]-vutiso[NRoot]\tN07\n",
            "README.txt":"Source licence CC BY 4.0 fixture"
        }
        files={}
        for f,txt in records.items():
            data=txt.encode("utf8");(base/f).write_bytes(data)
            files[f]={"bytes":len(data),"sha256":hashlib.sha256(data).hexdigest()}
        spec={"language":"ts","format":"sadilar-morph","license":"CC BY 4.0","revision":"fixture","files":files,
              "counts":{"data_TRAIN.ts.txt":3,"data_TEST.ts.txt":1},"expected_unusable_rows":1,"expected_missing_document_line":2}
        p=patch.object(c,"sources",return_value={self.name:spec});p.start();self.addCleanup(p.stop)

    def test_full_index_and_partition_provenance(self):
        self.assertEqual(c.build(self.name,self.root,reserve_bytes=0)["entries"],4)
        row=m.lookup("itsonga","Xikongomelo",self.root) # Unknown label stays unknown
        self.assertEqual(row,[])
        row=m.lookup("Tsonga","xikongomelo",self.root)[0]
        self.assertEqual((row["lemma"],row["pos"],row["partition"],row["document_line"]),("kongomelo","N07","train","0001"))
        self.assertEqual(m.lookup("ts","xana",self.root)[0]["document_line"],None)
        self.assertEqual(m.lookup("ts","bad",self.root),[])
        self.assertEqual(m.lookup("ts","xivutiso",self.root,include_test=False),[])
        self.assertEqual(m.lookup("ts","xivutiso",self.root)[0]["partition"],"test")
        self.assertEqual(c.lookup("ts","Xikongomelo",self.root),[]) # not ordinary bilingual evidence

    def test_context_hint_excludes_test_and_is_bounded(self):
        c.build(self.name,self.root,reserve_bytes=0)
        hint=m.hint("ts","Xikongomelo xivutiso",self.root,max_chars=400)
        self.assertIn("kongomelo",hint)
        self.assertNotIn("xivutiso",hint)
        self.assertEqual(m.hint("ts","Xikongomelo",self.root,max_chars=25),"")
        self.assertEqual(m.hint("fr","Xikongomelo",self.root),"")

    def test_book_translation_wiring(self):
        from deepthort_local.book_translation import _lexical_review_hint
        with patch.object(m,"hint",return_value="NCHLT_HINT") as h:
            result=_lexical_review_hint("Xikongomelo xa website.",{"source_language":"ts"},target="English")
            self.assertIn("NCHLT_HINT",result)
            self.assertEqual(h.call_args.args[0],"ts")
