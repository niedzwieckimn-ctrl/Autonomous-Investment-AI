"""Manual Codex MODEL bridge. The operator attests model provenance."""
import argparse
import hashlib
import json
from pathlib import Path
import time

from intelligence import PROMPT, check, study
from ledger import Ledger, canonical
from market import SYMBOLS, get, now, observe
from replay import advance, freeze, inputs, mature, restore

MAX_AGE = 240_000


def export(ledger, arm, feed=None, *, learning=False, seed=None, legacy=None):
    state = restore(ledger)
    if feed is None and (state["cases"] or any(book["positions"] for book in state["books"].values())):
        raise ValueError("finish collecting the active pilot before exporting a new observation")
    snapshot = observe()
    if feed is not None:
        previous = max((c["observed"] for c in state["cases"].values()), default=0)
        if snapshot["available"] < previous + 60_000:
            raise ValueError("pilot decision cadence is one minute or slower")
        from continuous import before, pump
        quotes, flow = before(feed, snapshot["available"]-500)
        if set(quotes) != set(SYMBOLS) or any(
            not q["event"] <= q["received"] <= snapshot["available"] or snapshot["available"]-q["event"] > 5000
            for q in quotes.values()
        ):
            raise ValueError("missing fresh stream quote")
        state = pump(ledger, feed, snapshot["available"]-500)
        snapshot["recent_stream_flow"] = flow
        for symbol, quote in quotes.items():
            snapshot["markets"][symbol]["quote"] = quote
    portfolio, memory = inputs(ledger, state, arm, snapshot)
    instructions = PROMPT + " Each forecast also needs confirmation (text)."
    if learning:
        if feed is None:
            raise ValueError("learning requires recorded Futures quotes")
        if state["cases"]:
            raise ValueError("previous episode has not matured")
        from economic_memory import SCALES, history
        memory = []
        if arm == "B":
            if legacy is not None:
                memory.extend(history(legacy, snapshot["available"], "A"))
            if seed is not None:
                memory.extend(history(seed, snapshot["available"]))
            recent = list(history(ledger, snapshot["available"]))
            if recent and any(v is None for v in recent[-1]["forecasts"].values()):
                raise ValueError("previous episode has missing forecast labels")
            sequence = next((p["id"] for _, kind, p, _ in reversed(list(ledger.records()))
                             if kind == "sequence_start"), None)
            if sequence == "33C-PROSPECTIVE-R2":
                recent = [case for case in recent if all(f is not None for f in case["forecasts"].values())]
                memory = [case for case in memory if all(f is not None for f in case["forecasts"].values())]
            memory.extend(recent)
            memory = list({case["id"]: case for case in memory}.values())
        instructions += (" Use at least two competing hypotheses. When memory is available, choose query features "
                         "with economic_memory.py; discuss sample size, dispersion, differences, economic results, "
                         "and whether they changed the assessment. Record cited evidence in memory_review.")
    return dict(arm=arm, continuous=feed is not None, learning=learning, snapshot=snapshot, portfolio=portfolio,
                mature_experiences=memory, instructions=instructions,
                memory_fields=list(SCALES) if learning and arm=="B" else [])


def submit(ledger, response):
    records = list(ledger.records())
    request, digest = next((p, d) for _, k, p, d in reversed(records) if k == "bridge_request")
    if response["request_sha256"] != digest or any(
        p.get("bridge_request") == digest or
        any(c.get("manual", {}).get("bridge_request") == digest for c in p.get("cases", {}).values())
        for _, _, p, _ in records
    ):
        raise ValueError("request mismatch or response already consumed")
    at = now()
    snapshot = request["snapshot"]
    if not snapshot["available"] <= response["analysis_start"] <= response["analysis_end"] <= at:
        raise ValueError("analysis chronology")
    if at > snapshot["available"] + MAX_AGE:
        raise ValueError("snapshot expired")
    decision = response["decision"]
    check(decision)
    if not all(isinstance(f.get("confirmation"), str) and f["confirmation"].strip()
               for f in decision["forecasts"].values()):
        raise ValueError("missing confirmation level")
    studies = [p["result"] for _, kind, p, _ in records
               if kind == "bridge_study" and p["request"] == digest]
    if not response["model"] or not studies or response["studies"] != studies:
        raise ValueError("model attribution and logged investigations required")
    if request.get("continuous"):
        if len(decision["hypotheses"]) < 2 or not decision.get("falsification") or not decision.get("observation"):
            raise ValueError("competing hypotheses, observation and falsification required")
        if any(a["plan"]["notional"] != 100 or a["plan"]["hold_ms"] > 180000
               or a["plan"]["entry_ms"] > 20000 for a in decision["alternatives"].values()):
            raise ValueError("pilot plan bounds")
    if request.get("learning") and request["mature_experiences"]:
        queries = [p["result"] for _, kind, p, _ in records
                   if kind == "memory_search" and p["request"] == digest]
        allowed = {match["experience"]["id"] for q in queries for match in q["matches"]}
        reviews = decision.get("memory_review", [])
        fields = ("similarity", "difference", "economic_outcome", "effect")
        if not reviews or any(r["id"] not in allowed or not all(r.get(k) for k in fields) for r in reviews):
            raise ValueError("model must review at least one retrieved experience")
    metadata = dict(continuous=request.get("continuous", False), arm=request["arm"], bridge_request=digest, response=response,
                    decision_sha256=hashlib.sha256(canonical(decision).encode()).hexdigest(),
                    accepted_at=at, earliest_fill=at+1)
    freeze(ledger, restore(ledger), snapshot, {request["arm"]: decision}, at, manual=metadata)
    return {k: v for k,v in metadata.items() if k != "response"}


def frame(ledger, state):
    quotes = {}
    for symbol in SYMBOLS:
        row, received = get("/fapi/v1/ticker/bookTicker", symbol=symbol)
        quotes[symbol] = dict(event=row["time"], received=received, bid=float(row["bidPrice"]),
            ask=float(row["askPrice"]), bid_qty=float(row["bidQty"]), ask_qty=float(row["askQty"]))
    rows = []
    at = now()
    if state["cursor"]:
        for symbol in SYMBOLS:
            funding, _ = get("/fapi/v1/fundingRate", symbol=symbol,
                             startTime=state["cursor"]+1, endTime=at, limit=1000)
            if len(funding) >= 1000:
                raise ValueError("funding window needs pagination")
            rows.extend(dict(symbol=symbol, event=r["fundingTime"], rate=float(r["fundingRate"]),
                             mark=float(r["markPrice"])) for r in funding)
    rows.sort(key=lambda r: r["event"])
    ledger.add(at, "bridge_quotes", quotes)
    if rows:
        ledger.add(at, "bridge_funding", rows)
    return mature(ledger, advance(ledger, state, at, quotes, rows), at)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["export", "study", "submit", "collect"])
    parser.add_argument("--db", required=True)
    parser.add_argument("--feed")
    parser.add_argument("--learning", action="store_true")
    parser.add_argument("--seed-db")
    parser.add_argument("--legacy-a-db")
    parser.add_argument("--file")
    parser.add_argument("--arm", choices=["A","B"], default="A")
    parser.add_argument("--question", default="Compare the closed one-minute bars.")
    parser.add_argument("--bars", type=int, default=15)
    parser.add_argument("--seconds", type=int, default=75)
    args = parser.parse_args()
    ledger = Ledger(args.db)
    if args.command == "export":
        if args.feed:
            from contextlib import closing
            from continuous import database
            with closing(database(args.feed)) as feed:
                seed = Ledger(args.seed_db) if args.seed_db else None
                legacy = Ledger(args.legacy_a_db) if args.legacy_a_db else None
                request = export(ledger, args.arm, feed, learning=args.learning, seed=seed, legacy=legacy)
        else:
            request = export(ledger, args.arm, learning=args.learning)
        digest = ledger.add(now(), "bridge_request", request)
        Path(args.file).write_text(canonical({**request, "request_sha256": digest}) + "\n")
        print(digest)
    elif args.command == "study":
        data = json.loads(Path(args.file).read_text())
        digest = data.pop("request_sha256")
        if not any(k == "bridge_request" and d == digest and p == data
                   for _, k, p, d in ledger.records()):
            raise ValueError("study context differs from frozen observation")
        result = study(data["snapshot"], args.question, args.bars)
        ledger.add(now(), "bridge_study", dict(request=digest, result=result))
        print(canonical(result))
    elif args.command == "submit":
        print(canonical(submit(ledger, json.loads(Path(args.file).read_text()))))
    else:
        state = restore(ledger)
        end = time.monotonic() + args.seconds
        while state["cases"] and time.monotonic() < end:
            started = time.monotonic()
            state = frame(ledger, state)
            time.sleep(max(0., 1.5-(time.monotonic()-started)))
        print(canonical({"books": state["books"], "cases": {
            k: {"marks": c["marks"], "arms": c["arms"]} for k,c in state["cases"].items()}}))


if __name__ == "__main__":
    main()
