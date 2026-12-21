import json
import unittest

from tests.scene_blind_review import comparison, correlate

def report(a,b,c="a"*64,**extra):
    return json.dumps(dict(schema="cobble-scene-options-v1",draft_only=True,canon_changed=False,
              canon_sha256=c,options=[{"prose":a},{"prose":b}],model="secret-model-label",**extra))

class BlindReview(unittest.TestCase):
    def setUp(self):
        self.reports = [report("Harbour froze.","The keeper lied."),report("Fog clung.","She cut the rope.")]

    def test_blinds_model_and_balances_labels(self):
        p,k = comparison("Common brief",self.reports)
        other,opp = comparison("Common brief",self.reports,swap=True)
        self.assertEqual(p["candidates"]["A"],other["candidates"]["B"])
        self.assertNotIn("secret-model-label",json.dumps(p))
        self.assertEqual(k["reports"]["A"],opp["reports"]["B"])
        self.assertFalse(p["automatic_quality_score"])

    def test_changed_revision_or_cosmetic_reorder_fail(self):
        for new in (report("Fog clung.","She cut the rope.","b"*64),
                    report("The keeper lied.","Harbour froze.",extra_label="different")):
            with self.assertRaises(ValueError):
                comparison("Common brief",[self.reports[0],new])

    def test_correlation_does_not_score_or_allow_altered_packet(self):
        p,k = comparison("Common brief",self.reports)
        self.assertEqual(correlate(p,k,["A","tie","B","B"])[1],None)
        p["candidates"]["A"][0] = "Tampered"
        with self.assertRaisesRegex(ValueError,"not for"):
            correlate(p,k,["A","tie","B","B"])

    def test_incomplete_ballot_refused(self):
        p,k = comparison("Common brief",self.reports)
        with self.assertRaises(ValueError):
            correlate(p,k,["A"])
