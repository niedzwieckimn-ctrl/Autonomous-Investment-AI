"""Portable, independently verifiable checkpoints for the prospective R2 worker."""

import argparse
from contextlib import closing
from hashlib import file_digest, sha256
import json
from pathlib import Path
import sqlite3
import tempfile
import sys
import time
from zipfile import ZIP_DEFLATED, ZipFile

from economic_memory import history
from ledger import Ledger, canonical
from market import SYMBOLS
from replay import restore
from restore_recovery import reconstruct

DATABASES = ("pilot.sqlite", "feed.sqlite")
MEMBERS = (*DATABASES, "SHA256SUMS", "checkpoint.json", "RESUME.md")


def digest(path):
    with path.open("rb") as source:
        return file_digest(source, "sha256").hexdigest()


def read_only(path):
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)


def snapshot(source, target):
    with closing(read_only(source)) as db, closing(sqlite3.connect(target)) as copy:
        db.backup(copy)
        copy.execute("PRAGMA journal_mode=DELETE")


def inspect(directory):
    for name in DATABASES:
        with closing(read_only(directory / name)) as db:
            if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError(f"{name} failed SQLite integrity check")
    ledger = Ledger(directory / "pilot.sqlite")
    with closing(ledger.db):
        records = list(ledger.records())
        state = restore(ledger)
        boundary, marker = next((at, row) for at, kind, row, _ in reversed(records)
                                if kind == "sequence_start")
        if marker["id"] not in ("33C-PROSPECTIVE-R2", "33C-R2-TECHNICAL"):
            raise ValueError("unexpected sequence boundary")
        mature = list(history(ledger, 2**63 - 1, complete_only=True))
    with closing(read_only(directory / "feed.sqlite")) as feed:
        count, last_id, first, latest = feed.execute(
            "SELECT count(*), max(id), min(received), max(received) FROM events").fetchone()
        if not count or count != last_id or latest < max(boundary, state["cursor"]):
            raise ValueError("feed is empty, truncated, or behind the replay cursor")
        unordered = feed.execute(
            "SELECT 1 FROM events a JOIN events b ON b.id=a.id+1 WHERE b.received<a.received LIMIT 1"
        ).fetchone()
        if unordered:
            raise ValueError("feed receive clock reversed")
        cases = list(state["cases"].values()) + [
            case for at, kind, row, _ in records if kind == "checkpoint" and at >= boundary
            for case in row.get("matured", [])]
        for case in cases:
            manual = case["manual"]
            decision = case["decisions"][manual["arm"]]
            if not boundary <= case["observed"] <= case["frozen_at"] == manual["accepted_at"]:
                raise ValueError("frozen decision chronology mismatch")
            if sha256(canonical(decision).encode()).hexdigest() != manual["decision_sha256"]:
                raise ValueError("frozen decision digest mismatch")
            if set(case["marks"]) != set(case.get("mark_quotes", {})):
                raise ValueError("checkpoint mark lacks quote provenance")
            for symbol in SYMBOLS:
                quote = case["snapshot"]["markets"][symbol]["quote"]
                verify_quote(feed, symbol, quote, case["observed"] - 5000, case["observed"])
            for key, quote in case.get("mark_quotes", {}).items():
                symbol, horizon = key.split("/")
                target = case["observed"] + int(horizon) * 60_000
                verify_quote(feed, symbol, quote, max(target, case["frozen_at"] + 1), target + 5000)
                old = case["snapshot"]["markets"][symbol]["quote"]
                if case["marks"][key] != (quote["bid"] + quote["ask"]) / (old["bid"] + old["ask"]) - 1:
                    raise ValueError("checkpoint mark differs from original quote")
        gaps = [dict(received=at, **json.loads(body)) for at, body in feed.execute(
            "SELECT received,body FROM events WHERE kind='gap' ORDER BY id")]
        streams = {f"{symbol}/{kind}": dict(count=n, first=earliest, last=last)
                   for symbol, kind, n, earliest, last in feed.execute(
                       "SELECT symbol,kind,count(*),min(received),max(received) FROM events "
                       "WHERE kind IN ('quote','trade') GROUP BY symbol,kind")}
    if set(streams) != {f"{symbol}/{kind}" for symbol in SYMBOLS for kind in ("quote", "trade")}:
        raise ValueError("paired quote and trade streams required")
    return dict(campaign=marker["id"], journal_tip=records[-1][-1], cursor=state["cursor"],
                feed=dict(events=count, first=first, latest=latest, streams=streams, gaps=gaps),
                mature_cases=len(mature), open_cases={
                    key: dict(marked=sorted(case["marks"]), observed=case["observed"],
                              frozen_at=case["frozen_at"],
                              alternatives={label: value["status"]
                                            for label, value in case["arms"]["B"]["alternatives"].items()})
                    for key, case in state["cases"].items()},
                positions={arm: sorted(book["positions"]) for arm, book in state["books"].items()})


def verify_quote(feed, symbol, quote, earliest, latest):
    if not earliest <= quote["event"] <= quote["received"] <= latest:
        raise ValueError("quote outside sealed window")
    rows = feed.execute("SELECT body FROM events WHERE kind='quote' AND symbol=? AND received=?",
                        (symbol, quote["received"]))
    if not any(json.loads(row[0]) == quote for row in rows):
        raise ValueError("original recorded quote missing")


def create(ledger, feed, archive, branch, episode, previous):
    with tempfile.TemporaryDirectory(dir=archive.parent) as temp:
        directory = Path(temp)
        # Read the journal first so committed replay frames already exist in the feed snapshot.
        started = time.monotonic()
        snapshot(ledger, directory / "pilot.sqlite")
        snapshot(feed, directory / "feed.sqlite")
        backed_up = time.monotonic()
        result = inspect(directory)
        verified = time.monotonic()
        result.update(backup_branch=branch, episode=episode, previous=previous)
        (directory / "checkpoint.json").write_text(json.dumps(result, indent=2) + "\n")
        (directory / "RESUME.md").write_text(
            f"# {result['campaign']}\n\nEpisode: {episode}\n\n"
            f"Private backup branch: `{branch}`\n\nPrevious verified commit: `{previous}`\n\n"
            f"Journal tip: `{result['journal_tip']}`\n\n"
            f"Mature cases: {result['mature_cases']}\n\n"
            f"Open forecasts and alternatives: `{canonical(result['open_cases'])}`\n\n"
            f"Open PAPER positions: `{canonical(result['positions'])}`\n\n"
            "Clone the private backup branch into a fresh directory, pin its commit and SHA-256, "
            "then run `python stage33/checkpoint_r2.py restore BACKUP NEW_DIRECTORY SHA256` "
            "from the R2 source checkout. Read the recorded stream gaps and last receive times "
            "before pumping original feed rows on a working copy. A disconnected interval cannot be backfilled.\n")
        (directory / "SHA256SUMS").write_text("".join(
            f"{digest(directory / name)}  {name}\n" for name in MEMBERS if name != "SHA256SUMS"))
        with ZipFile(archive, "x", ZIP_DEFLATED, compresslevel=3) as target:
            for name in MEMBERS:
                target.write(directory / name, name)
        print(json.dumps(dict(type="r2_archive_metrics", utc_ms=time.time_ns()//1_000_000,
                              sqlite_backup_ms=round((backed_up-started)*1000),
                              inspect_ms=round((verified-backed_up)*1000),
                              zip_ms=round((time.monotonic()-verified)*1000))),file=sys.stderr,flush=True)
    return dict(**result, sha256=digest(archive))


def recover(checkout, directory, expected):
    directory.mkdir(parents=True, exist_ok=False)
    archive = reconstruct(checkout, directory) if checkout.is_dir() else checkout
    if digest(archive) != expected:
        raise ValueError("archive differs from pinned SHA-256")
    with ZipFile(archive) as source:
        if sorted(source.namelist()) != sorted(MEMBERS):
            raise ValueError("unexpected archive members")
        source.extractall(directory)
    expected_sums = "".join(f"{digest(directory / name)}  {name}\n"
                            for name in MEMBERS if name != "SHA256SUMS")
    if (directory / "SHA256SUMS").read_text() != expected_sums:
        raise ValueError("checkpoint member SHA-256 mismatch")
    recorded = json.loads((directory / "checkpoint.json").read_text())
    measured = inspect(directory)
    if any(recorded.get(key) != value for key, value in measured.items()):
        raise ValueError("checkpoint manifest differs from restored databases")
    return dict(**recorded, sha256=expected, verified=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    pack = commands.add_parser("create")
    for field in ("ledger", "feed", "archive"):
        pack.add_argument(field, type=Path)
    for field in ("branch", "episode", "previous"):
        pack.add_argument(field)
    unpack = commands.add_parser("restore")
    unpack.add_argument("backup", type=Path)
    unpack.add_argument("destination", type=Path)
    unpack.add_argument("sha256")
    args = parser.parse_args()
    result = (create(args.ledger, args.feed, args.archive, args.branch, args.episode, args.previous)
              if args.command == "create" else recover(args.backup, args.destination, args.sha256))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
