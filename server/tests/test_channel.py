import tempfile
import unittest
from pathlib import Path

from hambird_server.channel import Channel

NOW = 1_800_000_000.0        # a full hour


class ChannelTest(unittest.TestCase):
    def test_carrier_and_peak_level_per_bin(self):
        c = Channel()
        for i in range(10):                                  # 20 s: carrier for the first 10
            c.sample(NOW - 20 + 2 * i, i < 5, -30.0 if i < 5 else -80.0, 2)
        b = c.bins(NOW - 3600, 1, None)
        self.assertEqual((b["step"], len(b["busy"]), len(b["level"])), (10, 360, 360))
        self.assertEqual((b["busy"][-2], b["busy"][-1]), (1.0, 0.0))
        self.assertEqual((b["level"][-2], b["level"][-1]), (-30.0, -80.0))
        self.assertIsNone(b["busy"][0])                      # nothing observed there
        self.assertIsNone(b["level"][0])

    def test_unknown_carrier_is_not_counted_as_quiet(self):
        c = Channel()
        c.sample(NOW - 5, None, -40.0, 2)
        b = c.bins(NOW - 3600, 1, None)
        self.assertEqual((b["busy"][-1], b["level"][-1]), (None, -40.0))

    def test_a_short_range_far_back_shows_the_hours(self):
        c = Channel()
        for i in range(900):                                 # half an hour of carrier, two days ago
            c.sample(NOW - 2 * 86400 + 2 * i, True, -20.0, 2)
        c.sample(NOW - 2 * 86400 + 1800, False, -70.0, 1800)
        c.slots.clear()                                      # the fine slots of that day are gone by now
        b = c.bins(NOW - 2 * 86400, 1, None, NOW)
        self.assertEqual((b["step"], set(b["busy"]), set(b["level"])), (10, {0.5}, {-20.0}))
        self.assertEqual(set(c.bins(NOW - 3600, 1, None, NOW)["busy"]), {None})     # the last hour is not filled from hours

    def test_long_ranges_come_from_the_hours(self):
        c = Channel()
        for i in range(900):                                 # half an hour of carrier, two days ago
            c.sample(NOW - 2 * 86400 + 2 * i, True, -20.0, 2)
        c.sample(NOW - 2 * 86400 + 1800, False, -70.0, 1800)
        week = c.bins(NOW - 7 * 86400, 7 * 24, 3600)
        i = 5 * 24
        self.assertEqual((len(week["busy"]), week["busy"][i], week["level"][i]), (168, 0.5, -20.0))
        year = c.bins(NOW - 365 * 86400, 365 * 24, 86400)
        self.assertEqual(sum(1 for x in year["busy"] if x), 1)

    def test_it_survives_a_restart_and_forgets_what_is_old(self):
        data = Path(tempfile.mkdtemp())
        c = Channel()
        c.load(data, NOW)
        c.sample(NOW - 30 * 3600, True, -25.0, 2)            # older than the fine slots are kept
        c.sample(NOW - 60, True, -35.0, 2)
        c.save(NOW)
        again = Channel()
        again.load(data, NOW)
        self.assertEqual(len(again.slots), 1)
        self.assertEqual(len(again.hours), 2)                # the hour of yesterday stays for the long ranges
        self.assertEqual(again.bins(NOW - 3600, 1, None)["level"][-6], -35.0)
        late = Channel()
        late.load(data, NOW + 400 * 86400)
        self.assertEqual((late.slots, late.hours), ({}, {}))


if __name__ == "__main__":
    unittest.main()
