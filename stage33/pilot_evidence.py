"""Export bounded evidence from an immutable backup of a continuous pilot."""
import argparse
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

from diagnostics import cases, report
from feed_metrics import measure
from ledger import Ledger, canonical


def write(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")


def export(directory, source, feed):
    ledger = Ledger(source)
    result = report(ledger)
    requests = {digest: payload for _,kind,payload,digest in ledger.records() if kind == "bridge_request"}
    write(directory/"scores.json", result)
    attempts = {digest: index for index,digest in enumerate(requests, 1)}
    entries = []
    with closing(sqlite3.connect(feed.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        for index, case in enumerate(cases(ledger), 1):
            manual = case["manual"]
            response = manual["response"]
            digest = sha256(canonical(response["decision"]).encode()).hexdigest()
            if digest != manual["decision_sha256"]:
                raise ValueError("decision digest mismatch")
            request = requests[manual["bridge_request"]]
            analyses = measure(db, response["analysis_start"], response["analysis_end"])
            first = {}
            drift = {}
            for symbol, market in request["snapshot"]["markets"].items():
                row = db.execute("""SELECT received,body FROM events WHERE
                   kind='quote' AND symbol=? AND received>? ORDER BY received,id LIMIT 1""",
                   (symbol,manual["accepted_at"])).fetchone()
                if row:
                    first[symbol] = {"received": row[0], "quote": json.loads(row[1])}
                row = db.execute("""SELECT body FROM events WHERE kind='quote' AND symbol=?
                   AND received<=? ORDER BY received DESC,id DESC LIMIT 1""",
                   (symbol,response["analysis_end"])).fetchone()
                if row:
                    q, old = json.loads(row[0]), market["quote"]
                    drift[symbol] = (q["bid"]+q["ask"])/(old["bid"]+old["ask"])-1
            attempt = attempts[manual["bridge_request"]]
            write(directory/f"decision-{attempt:02}.json", dict(
                response=response, context_sha256=manual["bridge_request"],
                decision_sha256=digest, instruments=list(request["snapshot"]["markets"]),
                memory_cases=len(request["mature_experiences"]),
                accepted_at=manual["accepted_at"], earliest_fill=manual["earliest_fill"]))
            entries.append(dict(index=index, attempt=attempt, T0=case["observed"], T1=response["analysis_end"],
                                analysis_start=response["analysis_start"],
                                accepted=manual["accepted_at"], T2=manual["earliest_fill"],
                                first_received=first, drift=drift, capture=analyses,
                                decision_sha256=digest))
    write(directory/"latency.json", entries)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("ledger", type=Path)
    parser.add_argument("feed", type=Path)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    args.directory.mkdir(parents=True, exist_ok=True)
    export(args.directory,args.ledger,args.feed)
