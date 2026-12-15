import unittest
import numpy as np
from scripts.mnq_sessions import execute, run, trade, FROZEN, drawdown


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.bars=np.tile([101.,103.,100.,102.],(24,1))
        self.bars[0]=[101,103,99,102]
        self.bars[1]=[102,105,101,104]
        self.levels={"Asia":(100,190),"US":(102,110)}

    def test_wait_for_confirmation(self):
        self.bars[1,3]=103
        self.assertEqual(trade("day",self.levels,self.bars,*FROZEN),[])

    def test_next_open_and_cost(self):
        self.bars[2]=[110,185,109,170]
        t=trade("day",self.levels,self.bars,*FROZEN)[0]
        self.assertEqual((t["entry_ET"],t["entry"],t["net"]),("10:10",110,147))

    def test_stop_first(self):
        self.bars[2]=[110,190,50,100]
        self.assertEqual(execute(self.bars,1,2,50,75),(2,-50,"stop"))

    def test_short_gap(self):
        self.bars[3]=[160,180,159,165]
        self.assertEqual(execute(self.bars,-1,2,50,75),(3,-59,"gap stop"))

    def test_no_late_entry(self):
        self.bars=np.roll(self.bars,-2,axis=0)
        self.assertFalse(trade("day",self.levels,self.bars,*FROZEN))

    def test_idle_denominator(self):
        log,d=run({"A":(self.levels,self.bars),"B":({"US":(100,190)},self.bars)},FROZEN)
        self.assertEqual(len(log),1)
        self.assertEqual(d.net.mean(),-.5)

    def test_peak_to_trough(self):
        self.assertEqual(drawdown([-103,147,-103,-103]),206)
