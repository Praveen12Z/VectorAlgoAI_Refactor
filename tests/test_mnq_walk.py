import unittest
import numpy as np
import pandas as pd

from scripts.mnq_walk import signals,events,walk,BRACKETS


class WalkTests(unittest.TestCase):
    def setUp(self):
        self.bars=np.tile([105.,110.,100.,105.],(30,1))
        self.levels={s:(80,120) for s in ("Asia","Europe","London")}
        self.bars[3]=[105,111,101,108]
        self.bars[4]=[107,109,91,92]

    def test_signal_uses_closed_opening_range(self):
        first=list(signals(self.levels,self.bars))[0]
        self.assertEqual(first[:3],("fade",3,-1))
        self.bars[4:]+=500
        self.assertEqual(first,list(signals(self.levels,self.bars))[0])

    def test_conflict(self):
        self.bars[3,2]=99
        self.bars[4:]=self.bars[0]
        self.assertFalse(list(signals(self.levels,self.bars)))

    def test_net_targets(self):
        self.bars[4]=[107,109,30,40]
        df=events({"d":(self.levels,self.bars)})
        self.assertEqual(df[df.kind=="fade"].net.tolist(),[90,100,110,147]*2)
        self.assertEqual(len(BRACKETS),8)

    def test_future_outcomes_cannot_change_same_block_selection(self):
        df=events({str(i):(self.levels,self.bars) for i in range(52)})
        before=walk(df,52)
        df.loc[df.n>=40,"net"]=-5000
        after=walk(df,52)
        cols=["n","policy","kind","signal","b","forecast"]
        pd.testing.assert_frame_equal(before[cols],after[cols])
        self.assertFalse(before.duplicated(["n","policy"]).any())
