import unittest
import pandas as pd
from api.repair import development_context


class DevelopmentContext(unittest.TestCase):
    def test_denominator_excludes_other_blocks(self):
        counts = dict(entries_executed=10, blocked_size=254, blocked_session=92)
        out, notes = development_context(dict(metrics=dict(signal_diagnostics=counts)), None)
        self.assertEqual(out['size_checked'], 264)
        self.assertIn('96.2%', notes[0])

    def test_entry_sign_and_causality(self):
        bars = pd.DataFrame(dict(close=list(range(100, 121)) + [100]))
        trades = pd.DataFrame(dict(signal_time=[20,20,20,20],direction=['long','short']*2,
            entry_price=[121,121,120,121],stop_distance=[10,10,10,0],pnl=[-1,2,3,4]))
        part = dict(metrics={},trades=trades)
        a,_ = development_context(part,bars)
        self.assertEqual(a['entry_gap']['worse']['net'], -1)
        self.assertEqual(a['entry_gap']['better']['net'], 2)
        self.assertEqual(a['entry_gap']['unknown']['net'], 4)
        self.assertEqual(a['entry_gap']['near']['net'], 3)
        self.assertEqual(a['market_path']['directional']['trades'], 4)
        bars.loc[21,'close'] = 1e6
        self.assertEqual(a, development_context(part,bars)[0])

    def test_flat_and_insufficient_history(self):
        bars = pd.DataFrame(dict(close=[10]*21))
        trades = pd.DataFrame(dict(signal_time=[0,20],direction='long',
            entry_price=10,stop_distance=1,pnl=[2.,-3.]))
        out,_ = development_context(dict(metrics={},trades=trades),bars)
        self.assertTrue(out['market_path']['unknown']['small_sample'])
        self.assertEqual(out['market_path']['choppy']['mean_net'], -3)
