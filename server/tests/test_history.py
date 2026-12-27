import json
import tempfile
import unittest
from pathlib import Path

from hambird_server.history import KEEP_DAYS, History

NOW = 1_800_000_000.0


class HistoryTest(unittest.TestCase):
    def setUp(self):
        self.data = Path(tempfile.mkdtemp())

    def test_recognitions_survive_a_restart(self):
        h = History()
        h.load(self.data, NOW)
        h.add_recognition({"ts": NOW - 100, "call": "DJ0SH", "conf": .9, "valid": True, "name": "A", "city": ""})
        h.add_recognition({"ts": NOW - 50, "call": "DL1ABC", "conf": .8, "valid": False, "name": "", "city": ""})
        again = History()
        stored = again.load(self.data, NOW)
        self.assertEqual([r["call"] for r in stored], ["DJ0SH", "DL1ABC"])
        t = again.timeline(1, NOW)
        self.assertEqual([(r["call"], r["valid"]) for r in t["recs"]], [("DJ0SH", True), ("DL1ABC", False)])

    def test_cleared_lists_stay_empty_after_a_restart(self):
        (self.data / "calls.jsonl").write_text(json.dumps({"ts": NOW - 10, "target": "DJ0SH", "source": "DO1YM"}) + "\n")
        h = History()
        h.load(self.data, NOW)
        h.add_recognition({"ts": NOW - 100, "call": "DJ0SH", "conf": .9, "valid": True, "name": "A", "city": ""})
        self.assertEqual((len(h.recs), len(h.calls)), (1, 1))
        h.clear_recognitions()
        self.assertEqual((len(h.recs), len(h.calls)), (0, 1))       # one list at a time
        h.clear_calls()
        again = History()
        self.assertEqual(again.load(self.data, NOW), [])
        t = again.timeline(1, NOW)
        self.assertEqual((t["recs"], t["calls"]), ([], []))
        again.add_recognition({"ts": NOW, "call": "DL1ABC", "conf": .8, "valid": True, "name": "", "city": ""})
        self.assertEqual([r["call"] for r in History().load(self.data, NOW)], ["DL1ABC"])     # still writable

    def test_a_running_server_drops_old_recognitions_once_a_day(self):
        h = History()
        h.load(self.data, NOW)
        h.add_recognition({"ts": NOW, "call": "DL0OLD", "conf": .9, "valid": True, "name": "", "city": ""})
        h.add_recognition({"ts": NOW + 3 * 86400, "call": "DL1MID", "conf": .9, "valid": True, "name": "", "city": ""})
        h.add_recognition({"ts": NOW + (KEEP_DAYS + 1) * 86400, "call": "DL2NEW", "conf": .9, "valid": True, "name": "", "city": ""})
        self.assertEqual([r[1] for r in h.recs], ["DL1MID", "DL2NEW"])
        lines = (self.data / "recognitions.jsonl").read_text().splitlines()
        self.assertEqual([json.loads(x)["call"] for x in lines], ["DL1MID", "DL2NEW"])

    def test_the_counts_outlive_the_recognitions(self):
        h = History()
        h.load(self.data, NOW)
        h.add_recognition({"ts": NOW - 1800, "call": "DL1ABC"})
        h.add_recognition({"ts": NOW - 1700, "call": "DJ0SH"})
        h.clear_recognitions()                                   # the list is deleted ...
        again = History()
        self.assertEqual(again.load(self.data, NOW + 20 * 86400), [])
        self.assertEqual(sum(again.timeline(30 * 24, NOW + 20 * 86400)["rec_bins"]), 2)     # ... the count stays
        self.assertNotIn("DL1ABC", (self.data / "timeline.json").read_text())             # and names nobody
        late = History()
        late.load(self.data, NOW + 400 * 86400)
        self.assertEqual(late.hours, {})                         # but not for more than a year

    def test_counts_are_rebuilt_from_the_list_after_a_crash(self):
        h = History()
        h.load(self.data, NOW)
        for i in range(3):
            h.add_recognition({"ts": NOW - 1800 + i, "call": "DL1ABC"})    # within a minute: not all written yet
        again = History()
        again.load(self.data, NOW)
        self.assertEqual(sum(again.timeline(7 * 24, NOW)["rec_bins"]), 3)

    def test_calls_are_kept_for_a_week_and_counted_for_a_year(self):
        calls = [{"ts": NOW - 400 * 86400, "target": "DJ0SH", "source": "DL0OLD"},
                 {"ts": NOW - 20 * 86400, "target": "DJ0SH", "source": "DL1MID"},
                 {"ts": NOW - 86400, "target": "DJ0SH", "source": "DL2NEW"}]
        (self.data / "calls.jsonl").write_text("".join(json.dumps(c) + "\n" for c in calls))
        h = History()
        h.load(self.data, NOW)
        self.assertEqual([c[2] for c in h.calls], ["DL2NEW"])
        self.assertEqual((self.data / "calls.jsonl").read_text().count("\n"), 1)
        self.assertEqual(sum(h.timeline(365 * 24, NOW)["call_bins"]), 2)       # the one of last month still counts
        self.assertEqual(sum(h.timeline(7 * 24, NOW)["call_bins"]), 1)
        again = History()
        again.load(self.data, NOW)                                             # and after the file was cut
        self.assertEqual(sum(again.timeline(365 * 24, NOW)["call_bins"]), 2)
        self.assertNotIn("DL1MID", (self.data / "timeline.json").read_text())

    def test_a_running_server_drops_old_calls(self):
        h = History()
        h.load(self.data, NOW)
        (self.data / "calls.jsonl").write_text(json.dumps({"ts": NOW, "target": "DJ0SH", "source": "DO1YM"}) + "\n")
        h.add_call(NOW, "DJ0SH", "DO1YM")
        h.add_recognition({"ts": NOW + (KEEP_DAYS + 1) * 86400, "call": "DL2NEW"})
        self.assertEqual(h.calls, [])
        self.assertEqual((self.data / "calls.jsonl").read_text(), "")
        self.assertEqual(sum(h.timeline(30 * 24, NOW + (KEEP_DAYS + 1) * 86400)["call_bins"]), 1)

    def test_the_time_kept_can_be_set(self):
        h = History()
        h.keep_days = 30
        lines = [{"ts": NOW - 40 * 86400, "call": "DL0OLD"}, {"ts": NOW - 20 * 86400, "call": "DL1MID"}, {"ts": NOW - 3600, "call": "DL2NEW"}]
        (self.data / "recognitions.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines))
        self.assertEqual([r["call"] for r in h.load(self.data, NOW)], ["DL1MID", "DL2NEW"])
        h.keep_days = 1                              # shortened in the dashboard: older entries go at once
        h.prune(NOW)
        self.assertEqual([r[1] for r in h.recs], ["DL2NEW"])
        self.assertEqual((self.data / "recognitions.jsonl").read_text().count("\n"), 1)
        self.assertEqual(sum(h.timeline(365 * 24, NOW)["rec_bins"]), 2)      # the counts are not touched

    def test_old_entries_are_dropped_from_the_file(self):
        lines = [{"ts": NOW - (KEEP_DAYS + 5) * 86400, "call": "DL0OLD"}, {"ts": NOW - 86400, "call": "DL1NEW"}]
        (self.data / "recognitions.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines) + "broken line\n")
        h = History()
        self.assertEqual([r["call"] for r in h.load(self.data, NOW)], ["DL1NEW"])
        self.assertEqual((self.data / "recognitions.jsonl").read_text().count("\n"), 1)

    def test_marks_only_inside_the_hours_asked_for(self):
        h = History()
        h.load(self.data, NOW)
        for age in (30, 3000, 5000, 30000):
            h.add_recognition({"ts": NOW - age, "call": "DL1ABC"})
        h.add_call(NOW - 3000, "DJ0SH", "DL1ABC")
        h.recs.sort(key=lambda r: r[0])
        self.assertEqual(len(h.timeline(1, NOW)["recs"]), 2)
        self.assertEqual(len(h.timeline(6, NOW)["recs"]), 3)
        self.assertEqual(h.timeline(1, NOW)["calls"], [{"ts": NOW - 3000, "target": "DJ0SH", "source": "DL1ABC"}])

    def test_week_and_month_are_counted_per_interval(self):
        h = History()
        h.load(self.data, NOW)
        for age_h in (0.5, 0.6, 30.5, 24 * 20):
            h.add_recognition({"ts": NOW - age_h * 3600, "call": "DL1ABC"})
        h.recs.sort(key=lambda r: r[0])
        h.add_call(NOW - 1800, "DJ0SH", "DL1ABC")
        week = h.timeline(7 * 24, NOW)
        self.assertEqual((len(week["rec_bins"]), week["step"]), (168, 3600))
        self.assertEqual((week["rec_bins"][-1], week["rec_bins"][-31], sum(week["rec_bins"])), (2, 1, 3))
        self.assertEqual(week["call_bins"][-1], 1)
        month = h.timeline(30 * 24, NOW)
        self.assertEqual((len(month["rec_bins"]), sum(month["rec_bins"])), (120, 4))
        self.assertEqual(len(h.timeline(365 * 24, NOW)["rec_bins"]), 365)


class Frequency(unittest.TestCase):
    def test_frequency_as_the_key_of_the_relay_table(self):
        from hambird_server.app import FREQUENCY_RE, mhz
        self.assertEqual(mhz(439425000), "439.425")
        self.assertEqual(mhz(439412500), "439.4125")
        self.assertEqual(mhz(145600000), "145.600")
        self.assertTrue(FREQUENCY_RE.match("439.425") and FREQUENCY_RE.match("1298.4125"))
        self.assertFalse(FREQUENCY_RE.match("439,425") or FREQUENCY_RE.match("439"))


if __name__ == "__main__":
    unittest.main()



class MovedRangeTest(unittest.TestCase):
    def test_a_range_moved_back_ends_where_asked(self):
        h = History()
        h.load(Path(tempfile.mkdtemp()), NOW)
        for age in (30, 3000, 5000, 30000):
            h.add_recognition({"ts": NOW - age, "call": "DL1ABC"})
        h.add_call(NOW - 3000, "DJ0SH", "DL1ABC")
        h.recs.sort(key=lambda r: r[0])
        t = h.timeline(1, NOW, NOW - 4000)
        self.assertEqual((t["to"], t["from"], t["live"]), (NOW - 4000, NOW - 7600, False))
        self.assertEqual(([r["ts"] for r in t["recs"]], t["calls"], t["total"]), ([NOW - 5000], [], 1))
        self.assertEqual(t["oldest"], NOW - KEEP_DAYS * 86400)          # as far back as the marks are kept
        live = h.timeline(1, NOW, NOW + 60)                             # an end ahead of the clock is now
        self.assertEqual((live["to"], live["live"], len(live["recs"])), (NOW, True, 2))
        week = h.timeline(7 * 24, NOW, NOW - 86400)                     # the counts move as well
        self.assertEqual((sum(week["rec_bins"]), sum(h.timeline(7 * 24, NOW)["rec_bins"])), (0, 4))
        self.assertEqual(week["oldest"], NOW - 365 * 86400)
