import unittest

from continuous import normalize
from paper import portfolio
from replay import try_entry
from test_stage33 import plan, quote


class ContinuousTest(unittest.TestCase):
    def test_reject_stale_or_preapproval_quote(self):
        order = plan("BTCUSDT LONG")
        reason = {}
        self.assertEqual(try_entry(portfolio(), order, {"BTCUSDT":quote(20,100)},
                                  22, 21, guard=quote(19,100), status_log=reason), "pending")
        self.assertEqual(reason["last_rejection"]["reason"], "quote chronology")

    def test_reject_moved_market_or_insufficient_reward(self):
        order = plan("BTCUSDT LONG")
        reason = {}
        book = portfolio()
        self.assertEqual(try_entry(book, order, {"BTCUSDT":quote(22,100.3)}, 22, 21,
                                   guard=quote(19,100), status_log=reason), "unfilled")
        self.assertEqual(reason["reason"], "mid drift exceeded 20 bps")
        order["entry"], order["target"] = 100.05, 100.08
        self.assertEqual(try_entry(book, order, {"BTCUSDT":quote(22,100)}, 22, 21,
                                   guard=quote(19,100), status_log=reason), "unfilled")
        self.assertEqual(reason["reason"], "target cannot cover friction")
        self.assertFalse(book["positions"])

    def test_normalize_trade_aggressor(self):
        trade = {"s":"BTCUSDT","e":"aggTrade","T":5,"E":6,"a":8,"p":"100","q":"2","m":True}
        self.assertIn('"buy": false', normalize(trade, 9)[3])
