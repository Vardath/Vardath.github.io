import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import zipfile
from deepthort_local import translation_reference_scripts as s

class ScriptReference(TestCase):
    def test_script_metadata_distinct_from_han_readings(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp); d=root/'unicode17';d.mkdir()
            (d/'Scripts.txt').write_text('05D0 ; Hebrew\n6C34 ; Han\n',encoding='utf8')
            (d/'UnicodeData.txt').write_text('05D0;HEBREW LETTER ALEF;Lo\n6C34;CJK UNIFIED IDEOGRAPH-6C34;Lo\n',encoding='utf8')
            (d/'LICENSE.txt').write_text('fixture licence',encoding='utf8')
            with zipfile.ZipFile(d/'Unihan.zip','w') as z:
                z.writestr('Unihan_Readings.txt','U+6C34\tkMandarin\tshuǐ\nU+6C34\tkDefinition\twater\n')
                z.writestr('Unihan_Variants.txt','')
                z.writestr('Unihan_NumericValues.txt','')
            files={p.name:(p.stat().st_size,hashlib.sha256(p.read_bytes()).hexdigest()) for p in d.iterdir()}
            with patch.object(s,'FILES',files),patch.object(s,'META','fixture'):
                self.assertEqual(s.build(d,root),{'scripts':2,'han_characters':1,'han_properties':2})
                water,alef=s.lookup('水א',root)
                self.assertEqual(water['documented_han_readings_and_values']['kMandarin'],'shuǐ')
                self.assertEqual(alef['script'],'Hebrew')
                self.assertNotIn('documented_han_readings_and_values',alef)
                (d/'Scripts.txt').write_text('invalid')
                with self.assertRaises(ValueError):s.verify(root,d)
