import unittest
import numpy as np
from scripts.mnq_band_zones import setups, replay, exit_trade


class BandTests(unittest.TestCase):
    def setUp(self):
        self.x=np.tile([100.,101.,99.,100.],(35,1))
        self.x[19]=[100,100,94,95]
        self.x[20]=[95,111,95,110]
        self.x[21]=[110,116,108,115]
        self.x[22:]=[115,125,109,120]

    def test_confirm_and_stop(self):
        sig=setups(self.x,2,"same")
        self.assertEqual(sig[0],(20,1,101,19))
        _,t=replay({"d":(self.x,None)},{"d":sig},10,False)
        self.assertEqual(t.initial_stop.iloc[0],107.75)
        self.assertEqual(t.net.iloc[0],17)
        self.x[21]=[110,111,98,100]
        self.assertNotIn((20,1,101,19),setups(self.x,2,"same"))

    def test_short(self):
        x=200-self.x[:,[0,2,1,3]]
        self.assertEqual(setups(x,2,"same")[0],(20,-1,99,19))

    def test_budget(self):
        self.x[21,2]=50
        _,t=replay({"d":(self.x,None)},{"d":[(20,1,101,19)]},10,False,budget=True)
        self.assertTrue(t.empty)

    def test_trailing_stop_effective_next_bar(self):
        self.x[23]=[115,120,105,110]
        self.assertEqual(exit_trade(self.x,22,1,100,50,True),(23,108.75,"stop"))

    def test_both_hit(self):
        self.assertEqual(exit_trade(self.x,22,1,110,10,False),(22,110,"stop"))
