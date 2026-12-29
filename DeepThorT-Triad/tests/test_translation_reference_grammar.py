import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from deepthort_local import translation_reference_grammar as grammar

class GrammarReference(TestCase):
    def test_pin_language_and_feature_scope(self):
        with TemporaryDirectory() as temp:
            root=Path(temp); directory=root/"grammar-wals";directory.mkdir()
            sources={
                "languages.csv":"ID,Name,Glottocode,ISO639P3code\nxx,Example,exam1234,xxx\nyy,Other,othe1234,yyy\n",
                "parameters.csv":"ID,Name\np,Order of Subject, Object and Verb\n".replace("Order of Subject, Object and Verb",'"Order of Subject, Object and Verb"'),
                "codes.csv":"ID,Name\nx,SOV\ny,VSO\n",
                "values.csv":"ID,Language_ID,Parameter_ID,Code_ID,Source,Example_ID\n1,xx,p,x,Example-2020,\n2,yy,p,y,Other-2021,\n",
                "examples.csv":"ID,Primary_Text,Analyzed_Word,Gloss,Translated_Text\n",
                "sources.bib":"fixture only\n",
            }
            pins={}
            for n,s in sources.items():
                data=s.encode();(directory/n).write_bytes(data)
                pins[n]=(len(data),hashlib.sha1(("blob %d\0"%len(data)).encode()+data).hexdigest())
            with patch.object(grammar,"FILES",pins),patch.object(grammar,"META",{"fixture":pins}):
                self.assertEqual(grammar.build(directory,root)["observations"],2)
                self.assertEqual(grammar.lookup("Example","order of subject",root)[0]["observed_value"],"SOV")
                self.assertEqual(grammar.lookup("yyy","order of subject",root)[0]["observed_value"],"VSO")
                self.assertEqual(grammar.lookup("Unknown","order of subject",root),[])
                self.assertIn("SOV",grammar.question("Explain Example word order",root))
                self.assertNotIn("VSO",grammar.question("Explain Example word order",root))
                from deepthort_local import translation_reference_db
                with patch.object(translation_reference_db,"packs",return_value={"fixture":{"code":"xxx","name":"Example"}}):
                    hint=grammar.translation_hint("xxx",root,target=True)
                    self.assertIn("target-language",hint)
                    self.assertIn("SOV",hint)
                    self.assertNotIn("VSO",hint)
                    self.assertIn("source-language",grammar.translation_hint("xxx",root))
                (directory/"values.csv").write_text("corrupt")
                with self.assertRaises(ValueError):grammar.verify(root,directory)
