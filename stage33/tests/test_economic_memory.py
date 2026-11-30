import copy
import unittest

from economic_memory import describe, history, search
from ledger import Ledger
from test_stage33 import decision, snapshot
from replay import advance, freeze, initial, mature


class EconomicMemoryTest(unittest.TestCase):
    def test_strict_cutoff_and_empty_wait(self):
        ledger = Ledger(":memory:")
        t0 = 1_000_000
        data = snapshot(t0)
        for market in data["markets"].values():
            for bar in market["candles"]["1m"]:
                bar.update(h=101, l=98)
        state = freeze(ledger, initial(), data, {"B":decision("WAIT")}, t0,
                       manual={"arm":"B"})
        finished = t0+3_606_000
        state = advance(ledger,state,finished,{})
        mature(ledger,state,finished)
        self.assertEqual(list(history(ledger,finished)), [])
        pool = list(history(ledger,finished+1))
        self.assertEqual(pool[0]["wait_outcome"], "no plan executed")
        self.assertTrue(all(v is None for v in pool[0]["forecasts"].values()))
        context = {"snapshot":data, "mature_experiences":pool}
        result = search(context, ["BTCUSDT.buy_share","relative_return5"], 3, "Similar flow?")
        self.assertEqual(result["matches"][0]["distance"],0)
        self.assertEqual(result["net_dispersion"]["BTCUSDT LONG"]["n"],0)
        with self.assertRaises(ValueError):
            search(context, ["future.price"], 1, "Invalid future field")
        moved = copy.deepcopy(data)
        moved["markets"]["BTCUSDT"]["candles"]["1m"][-1]["c"] += 1
        self.assertNotEqual(describe(moved)["relative_return5"],0)
