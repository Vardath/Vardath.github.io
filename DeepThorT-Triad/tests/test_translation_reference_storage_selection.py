"""Focused non-destructive setup selection, not native install or accuracy proof."""
import tempfile
import unittest
from pathlib import Path
from deepthort_local.multimedia_profile import reference_setup_selection, install_plan
from deepthort_local.translation_reference_db import PACK
from deepthort_local.translation_reference_full import PACK as FULL
from deepthort_local.translation_specialist_dialog import intent

class StorageChoices(unittest.TestCase):
    def test_defer_only_reference_stages(self):
        components=[
            ('download_model.py',('--role','receptionist'),'Core'),
            ('install_translation_specialist.py',('--pair','not-a-reference-stage'),'Translator'),
            ('install_translation_specialist.py',('--pair',PACK),'Broad'),
            ('install_translation_specialist.py',('--pair',FULL),'Full'),
            ('download_creative.py',(),'Creative')]
        self.assertEqual(reference_setup_selection(components,'full'),components)
        self.assertEqual(reference_setup_selection(components,'deferred'),[components[i] for i in (0,1,4)])
        self.assertEqual(len(components),5)

    def test_defer_retains_existing_files(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            p=root/'models'/'translation-reference'/'existing.sqlite'
            p.parent.mkdir(parents=True);p.write_bytes(b'existing verified data fixture')
            parts=install_plan(root,role_ok=lambda _:True,runtime_ok=True,media_ok=True,creative_ok=True,memory_ok=True,intelligence_ok=True,receptionist_ok=True,translator_ok=lambda _:True,include_large_references=True)
            self.assertEqual([x[1] for x in parts],[('--pair',PACK),('--pair',FULL)])
            self.assertEqual(reference_setup_selection(parts,'deferred'),[])
            self.assertEqual(p.read_bytes(),b'existing verified data fixture')

    def test_fresh_default_installs_translators_without_large_databases(self):
        with tempfile.TemporaryDirectory() as d:
            plan=install_plan(Path(d),role_ok=lambda _:True,runtime_ok=True,media_ok=True,creative_ok=True,memory_ok=True,intelligence_ok=True,receptionist_ok=True,translator_ok=lambda _:False)
        self.assertEqual([x[1] for x in plan],[('--pair','multilingual'),('--pair','hymt3'),('--pair','indic-specialist')])
    def test_verified_translators_reused_and_gated_not_scheduled(self):
        with tempfile.TemporaryDirectory() as d:
            plan=install_plan(Path(d),role_ok=lambda _:True,runtime_ok=True,media_ok=True,creative_ok=True,memory_ok=True,intelligence_ok=True,receptionist_ok=True,translator_ok=lambda x:x!='hymt3')
        self.assertEqual([x[1] for x in plan],[('--pair','hymt3')])
    def test_on_demand_chat_commands_remain(self):
        self.assertEqual(intent("Install translation reference library"),PACK)
        self.assertEqual(intent("Install full translation reference library"),FULL)

    def test_bad_mode_rejected(self):
        with self.assertRaises(ValueError):reference_setup_selection([],'other')

if __name__=='__main__':unittest.main()
