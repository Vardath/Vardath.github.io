import unittest

from deepthort_local.timeline_experiments import Cycle, Observation, compare


class TimelineStudyTests(unittest.TestCase):
    def study(self, events, **kw):
        options = dict(start=0, split=20, stop=40, tolerance=2, calendar="fixture ordinal")
        options.update(kw)
        return compare(events, Cycle("proposed", 10, 0),
                       (Cycle("shifted", 10, 5), Cycle("dense", 5, 0)), **options)

    def test_good_early_fit_does_not_hide_held_out_failure(self):
        report = self.study([Observation(day, f"fixture/{day}") for day in (0, 10, 25, 35)])
        proposed, shifted, dense = report["schedules"]
        self.assertEqual(proposed["early"]["precision"], "1")
        self.assertEqual(proposed["held_out"]["hits"], 0)
        self.assertEqual(proposed["held_out"]["false_alarms"], [20, 30])
        self.assertEqual(proposed["held_out"]["misses"][0]["source"], "fixture/25")
        self.assertEqual(shifted["held_out"]["precision"], "1")
        self.assertEqual(dense["held_out"]["recall"], "1")
        self.assertEqual(dense["held_out"]["precision"], "1/2")
        self.assertFalse(report["verifies_history_or_causation"])

    def test_one_event_only_counts_once_and_nearest_prediction_wins(self):
        report = self.study([Observation(8, "fixture")], tolerance=9)
        result = report["schedules"][0]["early"]
        self.assertEqual(result["matches"], [{"predicted": 10, "observed": 8, "source": "fixture"}])
        self.assertEqual(result["false_alarms"], [0])
        self.assertIsNone(report["schedules"][0]["held_out"]["recall"])

    def test_holdout_never_borrows_an_early_event(self):
        report = self.study([Observation(19, "fixture")], tolerance=2)
        self.assertEqual(report["schedules"][0]["held_out"]["hits"], 0)

    def test_requires_explicit_distinct_controls_provenance_and_day_units(self):
        valid = [Observation(8, "fixture")]
        for change in (dict(calendar=""), dict(tolerance=True), dict(start=1.5),
                       dict(stop=20000), dict(split=0)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.study(valid, **change)
        for bad in ([Observation(8, "")], [Observation(8, "a"), Observation(8, "b")]):
            with self.assertRaises(ValueError):
                self.study(bad)
        with self.assertRaises(ValueError):
            compare(valid, Cycle("original", 10, 0), [Cycle("duplicate", 10, 10)],
                    calendar="fixture", start=0, split=20, stop=40, tolerance=1)

    def test_ordered_matching_agrees_with_exhaustive_small_cases(self):
        from itertools import combinations
        from deepthort_local.timeline_experiments import _pair

        schedules = [seq for size in range(4) for seq in combinations(range(5), size)]
        for pred in schedules:
            for actual in schedules:
                events = tuple(Observation(day, "fixture") for day in actual)
                for tolerance in range(3):
                    expected = (0, 0)
                    for size in range(1, min(len(pred), len(actual)) + 1):
                        for left in combinations(pred, size):
                            for right in combinations(actual, size):
                                gaps = [abs(x - y) for x, y in zip(left, right)]
                                if max(gaps) <= tolerance:
                                    expected = max(expected, (size, -sum(gaps)))
                    pairs = _pair(pred, events, tolerance)
                    self.assertEqual((len(pairs), -sum(abs(pred[i] - actual[j]) for i, j in pairs)), expected)
