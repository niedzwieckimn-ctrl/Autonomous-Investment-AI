"""Portable SQLite backups and SHA-256 manifest for an offline pilot checkpoint."""
import argparse
from contextlib import closing
from hashlib import file_digest
import json
from pathlib import Path
import sqlite3

from ledger import Ledger
from replay import restore


def backup(source, target):
    if target.exists():
        raise FileExistsError(target)
    with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as origin:
        with closing(sqlite3.connect(target)) as destination:
            origin.backup(destination)
            if destination.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise ValueError(f"invalid SQLite backup: {target}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("ledger", type=Path)
    parser.add_argument("feed", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    args.destination.mkdir(parents=True, exist_ok=False)
    ledger = args.destination / "pilot.sqlite"
    feed = args.destination / "feed.sqlite"
    backup(args.ledger, ledger)
    backup(args.feed, feed)
    journal = Ledger(ledger)
    state = restore(journal)
    records = list(journal.records())
    with closing(sqlite3.connect(feed)) as db:
        latest = db.execute("SELECT max(received) FROM events").fetchone()[0]
    if latest is None or latest < state["cursor"]:
        raise ValueError("feed backup does not cover ledger cursor")
    lines = []
    for path in (ledger, feed):
        with path.open("rb") as source:
            lines.append(f"{file_digest(source, 'sha256').hexdigest()}  {path.name}")
    (args.destination/"SHA256SUMS").write_text("\n".join(lines)+"\n")
    (args.destination/"checkpoint.json").write_text(json.dumps(
        dict(cursor=state["cursor"], latest_feed=latest,
             records=len(records), journal_tip=records[-1][-1] if records else None), indent=2)+"\n")


if __name__ == "__main__":
    main()
