import tempfile
import unittest
from pathlib import Path

from intelligence import ACTIONS, HORIZONS, check, study
from ledger import Ledger
from market import SYMBOLS
from paper import close, funding, open_position, portfolio
from replay import advance, freeze, initial, inputs, mature, restore


def snapshot(at):
    return {"available": at, "markets": {s: {
        "quote": quote(at, 100), "candles": {"1m": [
            dict(c=99+i/10, aggressive_buy=6, volume=10, event=at-(6-i)*60000,
                 received=at) for i in range(6)]}}
        for s in SYMBOLS}}


def quote(at, mid):
    return dict(event=at, received=at, bid=mid-.01, ask=mid+.01, bid_qty=10, ask_qty=10)


def plan(key):
    symbol, side = key.split()
    levels = (101, 98, 102, 99) if side == "LONG" else (99, 102, 98, 101)
    return dict(symbol=symbol, side=side, notional=100, hold_ms=60_000, entry_ms=10_000,
                **dict(zip(("entry", "stop", "target", "invalidate"), levels)))


def decision(action):
    return dict(action=action, hypotheses=["test"], evidence=["test"], uncertainty="test",
                rationale="fixture", forecasts={f"{s}/{h}": dict(
                    up=.4, down=.3, flat=.3, expected=.001, lower=-.01, upper=.01,
                    volatility=.005, invalidation="test") for s in SYMBOLS for h in HORIZONS},
                alternatives={k: dict(p_profit=.6, expected_net=.5, downside=1.,
                                      lower_net=-1., upper_net=1., plan=plan(k)) for k in ACTIONS})


class Stage33(unittest.TestCase):
    def test_round_trip(self):
        for side, exit_mid in [("LONG", 102), ("SHORT", 98)]:
            book = portfolio()
            open_position(book, plan("BTCUSDT " + side), quote(2, 100), 2, 1)
            funding(book, "BTCUSDT", .001, 100, 3)
            first = close(book, "BTCUSDT", quote(4, exit_mid), 4, .25, "REDUCE")
            second = close(book, "BTCUSDT", quote(5, exit_mid), 5)
            self.assertGreater(first["net"], 0)
            self.assertAlmostEqual(book["cash"] - 1000, first["net"] + second["net"])
            self.assertFalse(book["positions"])

    def test_stale_thin_and_same_tick_rejected(self):
        book, order = portfolio(), plan(ACTIONS[0])
        for observation, time, frozen in [(quote(1, 100), 6002, 0), (quote(2, 100), 2, 2),
                                         ({**quote(2, 100), "ask_qty": .01}, 2, 1)]:
            with self.assertRaises(ValueError):
                open_position(book, order, observation, time, frozen)
        self.assertEqual(book, portfolio())

    def test_checkpoint_alternatives_and_memory(self):
        at = 1_000_000
        with tempfile.TemporaryDirectory() as dirname:
            path = Path(dirname)
            ledger = Ledger(path / "journal")
            obs = snapshot(at)
            state = freeze(ledger, initial(), obs,
                           {"A": decision("WAIT"), "B": decision(ACTIONS[0])}, at)
            tick = at + 1000
            state = advance(ledger, state, tick, {s: quote(tick, 100) for s in SYMBOLS})
            self.assertEqual(state, restore(ledger))
            self.assertFalse(state["books"]["A"]["positions"])
            self.assertEqual(inputs(ledger, state, "B", obs)[1], [])
            tick = at + 63_000
            state = advance(ledger, state, tick, {s: quote(tick, 102.1) for s in SYMBOLS})
            state = mature(ledger, state, at+3_606_000)
            later = snapshot(at+3_607_000)
            memory = inputs(ledger, state, "B", later)[1]
            self.assertEqual(inputs(ledger, state, "A", later)[1], [])
            self.assertEqual(len(memory), 1)
            outcomes = memory[0]["experience"]["outcomes"]["alternatives"]
            self.assertGreater(outcomes[ACTIONS[0]]["book"]["fills"][-1]["net"], 0)
            self.assertLess(outcomes[ACTIONS[1]]["book"]["fills"][-1]["net"], 0)
            ledger.backup(path / "copy")
            self.assertEqual(list(ledger.records()), list(Ledger(path / "copy").records()))
            self.assertEqual(restore(ledger), state)
            ledger.db.execute("UPDATE journal SET payload = '{}' WHERE seq = 1")
            with self.assertRaises(ValueError):
                restore(ledger)

    def test_forecast_validation_and_study(self):
        item = decision("WAIT")
        check(item)
        item["forecasts"]["BTCUSDT/1"]["up"] = .9
        with self.assertRaises(ValueError):
            check(item)
        self.assertEqual(study(snapshot(1_000_000), "relative move?", 5)["paired_bars"], 5)


if __name__ == "__main__":
    unittest.main()
