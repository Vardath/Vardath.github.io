import unittest
from deepthort_local.translation_calendar_evidence import conflict, review_hint
class RestrictiveScopeTests(unittest.TestCase):
    def test_explicit_object_focus(self):
        source='古い書類だけを机に置いてください。'
        self.assertTrue(conflict(source,'Put the old papers on the desk.','English',{'pair':'ja-en'}))
        self.assertFalse(conflict(source,'Put only the old papers on the desk.','English',{'pair':'ja-en'}))
        self.assertIn('だけを', review_hint(source,'English',{'pair':'ja-en'}))
    def test_object_focus_must_not_shift_to_destination(self):
        source='赤い箱だけを倉庫に運んでください。'
        receipt={'pair':'ja-en'}
        self.assertTrue(conflict(source,'Please carry the red box only to the warehouse.','English',receipt))
        self.assertFalse(conflict(source,'Please carry only the red box to the warehouse.','English',receipt))
        self.assertFalse(conflict(source,'Please carry the red box alone to the warehouse.','English',receipt))
        self.assertFalse(conflict('倉庫だけに箱を運んでください。','Carry the box only to the warehouse.','English',receipt))
    def test_extent_is_not_object_focus(self):
        self.assertFalse(conflict('できるだけ早く帰ります。','I will return as soon as possible.','English',{'pair':'ja-en'}))
        self.assertFalse(conflict('この本だけでなく、新聞も読んだ。','I read this book and the newspaper.','English',{'pair':'ja-en'}))
    def test_scandinavian_time_restriction(self):
        for src,code in [('Toget går først klokken otte.','da'),('Toget går først klokka åtte.','nb'),('Tåget går först klockan åtta.','sv')]:
            with self.subTest(code=code):
                self.assertTrue(conflict(src,'The train leaves first at eight.','English',{'pair':code+'-en'}))
                self.assertFalse(conflict(src,'The train does not leave until eight.','English',{'pair':code+'-en'}))
                self.assertFalse(conflict(src,'The train leaves no earlier than eight.','English',{'pair':code+'-en'}))
    def test_first_is_not_always_temporal_restriction(self):
        self.assertFalse(conflict('Først spiser vi, så går vi.','First we eat, then we leave.','English',{'pair':'da-en'}))
