import unittest

import pandas as pd

from scripts.validate_v5 import matched


class IntradayAlignment(unittest.TestCase):
    def setUp(self):
        self.raw = []
        for minutes in (5, 15):
            index = pd.date_range("2026-11-27 14:30", periods=210//minutes,
                                  freq=f"{minutes}min", tz="UTC")
            self.raw.append(pd.DataFrame(dict(open=10., high=12., low=8., close=11.), index=index))

    def test_short_session_split(self):
        a,b = matched(self.raw, "2026-11-27", "2026-11-27")
        self.assertEqual((len(a),len(b)), (30,10))
        self.assertEqual(a.index[21], b.index[7])

    def test_missing_bar(self):
        self.raw[0] = self.raw[0].iloc[1:]
        with self.assertRaises(ValueError):
            matched(self.raw, "2026-11-27", "2026-11-27")

    def test_invalid_bar(self):
        self.raw[0].iloc[-1,1] = 9
        with self.assertRaises(ValueError):
            matched(self.raw, "2026-11-27", "2026-11-27")

    def test_different_quotes(self):
        self.raw[1].iloc[-1,1] = 13
        with self.assertRaises(AssertionError):
            matched(self.raw, "2026-11-27", "2026-11-27")
