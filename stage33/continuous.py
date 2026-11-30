"""Independent public USDⓈ-M quote/trade capture and chronological PAPER replay."""
import argparse
import asyncio
from itertools import groupby
import json
from pathlib import Path
import sqlite3

from ledger import Ledger
from market import SYMBOLS, get, now
from replay import advance, mature, restore

URL = "wss://fstream.binance.com"
SCHEMA = """CREATE TABLE IF NOT EXISTS events (
 id INTEGER PRIMARY KEY, received INTEGER NOT NULL, kind TEXT NOT NULL, symbol TEXT, body TEXT NOT NULL)"""


def database(path):
    db = sqlite3.connect(path, timeout=15)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute(SCHEMA)
    db.execute("CREATE INDEX IF NOT EXISTS events_time ON events(received,kind)")
    return db


def normalize(row, received):
    symbol = row["s"]
    if symbol not in SYMBOLS:
        return None
    if row["e"] == "bookTicker":
        body = dict(event=row["T"], exchange_event=row["E"], received=received, update_id=row["u"],
                    bid=float(row["b"]), ask=float(row["a"]),
                    bid_qty=float(row["B"]), ask_qty=float(row["A"]))
        return received, "quote", symbol, json.dumps(body)
    if row["e"] == "aggTrade":
        body = dict(event=row["T"], exchange_event=row["E"], received=received,
                    price=float(row["p"]), qty=float(row["q"]), buy=not row["m"], trade_id=row["a"])
        return received, "trade", symbol, json.dumps(body)
    return None


async def capture(path, seconds):
    from websockets.asyncio.client import connect

    db = database(path)
    loop = asyncio.get_running_loop()
    deadline = loop.time() + seconds

    async def writer(queue):
        while loop.time() < deadline or not queue.empty():
            await asyncio.sleep(.2)
            batch = []
            while not queue.empty():
                batch.append(queue.get_nowait())
            if batch:
                with db:
                    db.executemany("INSERT INTO events(received,kind,symbol,body) VALUES (?,?,?,?)", batch)

    async def receiver(route, stream, queue):
        names = "/".join(s.lower() + "@" + stream for s in SYMBOLS)
        while loop.time() < deadline:
            try:
                async with connect(f"{URL}/{route}/stream?streams={names}",
                                   open_timeout=8, close_timeout=1) as socket:
                    queue.put_nowait((now(), "connected", None, json.dumps({"stream":stream})))
                    while loop.time() < deadline:
                        raw = await asyncio.wait_for(socket.recv(), min(10, max(.01, deadline-loop.time())))
                        event = normalize(json.loads(raw)["data"], now())
                        if event:
                            queue.put_nowait(event)
            except Exception as error:
                if loop.time() < deadline:
                    queue.put_nowait((now(), "gap", None, json.dumps(
                        {"stream": stream, "error": str(error), "type": type(error).__name__})))
                    await asyncio.sleep(1)

    queue = asyncio.Queue()
    try:
        # Keep the writer alive through receiver shutdown, then flush any final events.
        task = asyncio.create_task(writer(queue))
        await asyncio.gather(receiver("public", "bookTicker", queue),
                             receiver("market", "aggTrade", queue))
        await task
        with db:
            while not queue.empty():
                db.execute("INSERT INTO events(received,kind,symbol,body) VALUES (?,?,?,?)",
                           queue.get_nowait())
    finally:
        db.close()


def before(db, at):
    quotes = {}
    flow = {}
    for symbol in SYMBOLS:
        row = db.execute("""SELECT body FROM events WHERE kind='quote' AND symbol=?
                         AND received BETWEEN ? AND ? ORDER BY received DESC,id DESC LIMIT 1""",
                         (symbol, at-5000, at)).fetchone()
        if row:
            quotes[symbol] = json.loads(row[0])
        trades = [json.loads(r[0]) for r in db.execute(
            "SELECT body FROM events WHERE kind='trade' AND symbol=? AND received BETWEEN ? AND ?",
            (symbol, at-60_000, at))]
        flow[symbol] = dict(trades=len(trades), buy_base=sum(t["qty"] for t in trades if t["buy"]),
                            sell_base=sum(t["qty"] for t in trades if not t["buy"]))
    return quotes, flow


def pump(ledger, db, through):
    state = restore(ledger)
    if not state["cases"]:
        return state
    start = max(state["cursor"], min(c["observed"] for c in state["cases"].values()) - 1)
    if through <= start:
        return state
    funding = []
    for symbol in SYMBOLS:
        entries, _ = get("/fapi/v1/fundingRate", symbol=symbol,
                         startTime=start+1, endTime=through, limit=1000)
        if len(entries) >= 1000:
            raise ValueError("unpaginated funding window")
        funding.extend(dict(event=r["fundingTime"], symbol=symbol, rate=float(r["fundingRate"]),
                            mark=float(r["markPrice"])) for r in entries)
    events = db.execute(
        "SELECT received,symbol,body FROM events WHERE kind='quote' AND received>? AND received<=? ORDER BY received,id",
        (start, through))
    funding.sort(key=lambda f: f["event"])
    index = 0
    # Process one receive timestamp atomically for both symbols.
    for at, group in groupby(events, key=lambda row: row[0]):
        quotes = {symbol: json.loads(body) for _, symbol, body in group}
        rows = []
        while index < len(funding) and funding[index]["event"] <= at:
            rows.append(funding[index])
            index += 1
        for row in rows:
            symbol = row["symbol"]
            if symbol in quotes and quotes[symbol]["event"] < row["event"]:
                del quotes[symbol]
        state = advance(None, state, at, quotes, rows)
    return mature(ledger, state, state["cursor"], journal_at=now())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["capture", "pump"])
    parser.add_argument("--feed", required=True, type=Path)
    parser.add_argument("--ledger", type=Path)
    parser.add_argument("--seconds", type=int, default=3900)
    args = parser.parse_args()
    if args.command == "capture":
        asyncio.run(capture(args.feed, args.seconds))
    else:
        with database(args.feed) as db:
            # Give the writer time to commit quotes with earlier receive timestamps.
            state = pump(Ledger(args.ledger), db, now()-1000)
        print(json.dumps({k: {"marks": c["marks"], "arms": c["arms"]}
                          for k, c in state["cases"].items()}))


if __name__ == "__main__":
    main()
