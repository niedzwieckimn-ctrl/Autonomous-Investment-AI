"""Small public-data probe and live PAPER-only collection loop."""
import argparse
import json
import time

from intelligence import investigate, study
from ledger import Ledger
from market import SYMBOLS, events, get, now, observe
from replay import advance, freeze, inputs, mature, restore


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["probe", "paper", "verify", "backup"])
    parser.add_argument("--db", default="stage33.sqlite")
    parser.add_argument("--destination")
    parser.add_argument("--frames", type=int, default=3)
    args = parser.parse_args()
    ledger = Ledger(args.db)
    if args.command == "verify":
        rows = list(ledger.records())
        print(json.dumps({"records": len(rows), "tip": rows[-1][-1] if rows else None}))
        return
    if args.command == "backup":
        if not args.destination:
            parser.error("--destination required")
        list(ledger.records())
        ledger.backup(args.destination)
        return
    if args.command == "probe":
        snapshot = observe()
        at = snapshot["available"]
        ledger.add(at, "observation", snapshot)
        result = study(snapshot, "How did returns and buy share differ over 15 minutes?", 15)
        ledger.add(at, "diagnostic_study", result)
        print(json.dumps({"at": at, "quotes": {s: m["quote"] for s, m in snapshot["markets"].items()},
                          "candles": {s: {k: len(v) for k,v in m["candles"].items()}
                                      for s,m in snapshot["markets"].items()}, "study": result}))
        return
    state = restore(ledger)
    previous = None
    for _ in range(args.frames):
        snapshot = observe()
        at = snapshot["available"]
        quotes = {s: snapshot["markets"][s]["quote"] for s in SYMBOLS}
        # Fail closed if official funding cannot be retrieved before advancing open books.
        funding_rows = []
        if state["cursor"]:
            for symbol in SYMBOLS:
                rows, _ = get("/fapi/v1/fundingRate", symbol=symbol,
                              startTime=state["cursor"] + 1, endTime=at, limit=1000)
                if len(rows) >= 1000:
                    raise RuntimeError("funding window needs pagination")
                funding_rows.extend(dict(symbol=symbol, event=r["fundingTime"],
                                         rate=float(r["fundingRate"]), mark=float(r["markPrice"]))
                                    for r in rows)
        funding_rows.sort(key=lambda row: row["event"])
        state = advance(ledger, state, at, quotes, funding_rows)
        state = mature(ledger, state, at)
        reasons = events(previous, snapshot)
        if reasons:
            ledger.add(at, "observation", dict(snapshot=snapshot, triggers=reasons))
            result = {}
            start = time.monotonic()
            for arm in ("A", "B"):
                book, memory = inputs(ledger, state, arm, snapshot)
                def log(kind, payload):
                    ledger.add(now(), kind, dict(arm=arm, payload=payload))
                result[arm] = investigate(snapshot, book, memory, log)
            frozen_at = now()
            ledger.add(frozen_at, "latency", {"analysis_seconds": time.monotonic()-start})
            state = freeze(ledger, state, snapshot, result, frozen_at)
        previous = snapshot


if __name__ == "__main__":
    main()
