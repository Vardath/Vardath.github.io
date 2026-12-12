from pathlib import Path
import unittest

from cobble.theme_repair import contrast, repair

SOURCE=Path(__file__).resolve().parents[1]/'cobble'/'ui'/'chat_interface.py'


class ScopedRepair(unittest.TestCase):
    def test_only_two_dark_literals_change_and_light_theme_remains(self):
        source=SOURCE.read_bytes()
        candidate,report=repair(source)
        self.assertEqual(candidate,source.replace(report['before'].encode(),report['after'].encode()))
        self.assertLess(contrast(report['before'],report['background']),3)
        self.assertGreaterEqual(contrast(report['after'],report['background']),3)
        self.assertFalse(report['native_window_tested'])

    def test_prior_good_or_inconsistent_palettes_stop_without_changes(self):
        source=SOURCE.read_bytes()
        candidate,_=repair(source)
        with self.assertRaisesRegex(ValueError,'already meets'):
            repair(candidate)
        with self.assertRaisesRegex(ValueError,'palettes|styles disagree'):
            repair(source.replace(b'#4c566a',b'#556677',1))
