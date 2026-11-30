import copy
import unittest
from unittest.mock import patch

from bridge import submit
from ledger import Ledger
from market import SYMBOLS
from replay import advance, inputs, mature, restore
from test_stage33 import decision, quote, snapshot


class BridgeTest(unittest.TestCase):
    def setUp(self):
        self.ledger = Ledger(":memory:")
        self.at = 1_000_000
        request = {"snapshot": snapshot(self.at), "arm": "A"}
        digest = self.ledger.add(self.at, "bridge_request", request)
        study = {"question": "fixture"}
        self.ledger.add(self.at + 1, "bridge_study", {"request": digest, "result": study})
        self.response = dict(request_sha256=digest, model="test fixture",
                             analysis_start=self.at+1, analysis_end=self.at+2,
                             studies=[study], decision=decision("WAIT"))
        for forecast in self.response["decision"]["forecasts"].values():
            forecast["confirmation"] = "fixture"

    def test_submit_integrity_and_single_arm_maturity(self):
        changed = copy.deepcopy(self.response)
        changed["studies"][0]["question"] = "not in ledger"
        with patch("bridge.now", return_value=self.at+3):
            with self.assertRaisesRegex(ValueError, "logged investigations"):
                submit(self.ledger, changed)
            accepted = submit(self.ledger, self.response)
            self.assertEqual(accepted["earliest_fill"], self.at+4)
            with self.assertRaisesRegex(ValueError, "already consumed"):
                submit(self.ledger, self.response)
        state = restore(self.ledger)
        self.assertEqual(set(state["cases"][str(self.at+3)]["arms"]), {"A"})
        tick = self.at+3_606_000
        state = advance(self.ledger, state, tick, {s: quote(tick, 100) for s in SYMBOLS})
        state = mature(self.ledger, state, tick)
        self.assertFalse(state["cases"])
        self.assertEqual(inputs(self.ledger, state, "B", snapshot(tick+1))[1], [])

    def test_stale_response_is_rejected(self):
        with patch("bridge.now", return_value=self.at+240_001):
            with self.assertRaisesRegex(ValueError, "snapshot expired"):
                submit(self.ledger, self.response)
