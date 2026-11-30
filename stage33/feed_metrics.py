"""Summarize market capture without exporting raw market data."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3

from market import SYMBOLS


def measure(db, start, end):
    rows = db.execute("""SELECT kind,symbol,count(*),min(received),max(received)
                         FROM events WHERE received BETWEEN ? AND ? GROUP BY kind,symbol""",
                      (start,end)).fetchall()
    quotes = {}
    for symbol in SYMBOLS:
        previous = start
        maximum = fresh = count = 0
        for received, body in db.execute("""SELECT received,body FROM events
                WHERE kind='quote' AND symbol=? AND received BETWEEN ? AND ?
                ORDER BY received,id""", (symbol,start,end)):
            maximum = max(maximum, received-previous)
            previous = received
            count += 1
            q = json.loads(body)
            fresh += 0 <= received-q["event"] <= 5000
        quotes[symbol] = dict(count=count, fresh=fresh, max_gap_ms=max(maximum, end-previous))
    return dict(start=start, end=end, counts=rows, quotes=quotes)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("database", type=Path)
    parser.add_argument("start", type=int)
    parser.add_argument("end", type=int)
    args = parser.parse_args()
    with closing(sqlite3.connect(args.database.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        print(json.dumps(measure(db,args.start,args.end), indent=2))


if __name__ == "__main__":
    main()
