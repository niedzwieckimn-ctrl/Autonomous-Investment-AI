"""Run periodic PAPER checkpoints on a persistent host with Binance Futures access."""

import argparse
from contextlib import closing
import fcntl
import json
from pathlib import Path
import subprocess
import sys
import time

from checkpoint_r2 import create
from continuous import database, pump
from ledger import Ledger
from market import get, now
from replay import restore

PRIVATE_REPO = "niedzwieckimn-ctrl/market-intelligence-lab-handover"
SOURCE = Path(__file__).resolve().parent


def publish(directory, prefix, episode, previous):
    started = time.monotonic()
    started_utc_ms = now()
    identifier = f"{started_utc_ms:013d}"
    branch = f"{prefix}-{identifier}"
    archive = directory / f"{identifier}.zip"
    with (directory / "paper.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        ledger = Ledger(directory / "pilot.sqlite")
        with closing(ledger.db), closing(database(directory / "feed.sqlite")) as feed:
            state = restore(ledger)
            if state["cases"]:
                latest = feed.execute("SELECT max(received) FROM events").fetchone()[0]
                if latest is not None:
                    pump(ledger, feed, min(latest - 1, now() - 1000))
        result = create(directory / "pilot.sqlite", directory / "feed.sqlite", archive,
                        branch, episode, previous)
    packed = time.monotonic()
    packed_utc_ms = now()
    answer = subprocess.check_output(
        [sys.executable, str(SOURCE / "publish_recovery.py"), str(archive), PRIVATE_REPO, branch],
        text=True)
    remote = json.loads(answer)
    if remote["sha256"] != result["sha256"] or remote["remote_readback"] != "verified":
        raise RuntimeError("private backup does not match local archive")
    print(json.dumps(dict(type="r2_checkpoint_metrics", start_utc_ms=started_utc_ms,
                          packed_utc_ms=packed_utc_ms, end_utc_ms=now(),
                          prepare_ms=round((packed-started)*1000),
                          publish_readback_ms=round((time.monotonic()-packed)*1000),
                          archive_bytes=archive.stat().st_size)),file=sys.stderr,flush=True)
    output = dict(**result, commit=remote["commit"], remote_readback=remote["remote_readback"])
    (directory / f"{identifier}.verified.json").write_text(json.dumps(output, indent=2) + "\n")
    print(json.dumps(output), flush=True)
    return remote["commit"]


def mark_restart(feed_path):
    if not feed_path.is_file():
        return
    with closing(database(feed_path)) as feed, feed:
        latest = feed.execute("SELECT max(received) FROM events").fetchone()[0]
        if latest is not None:
            feed.execute("INSERT INTO events(received,kind,symbol,body) VALUES (?,'gap',NULL,?)",
                         (now(), json.dumps(dict(last_durable_received=latest,
                                                 reason="collector process restarted"))))


def run(directory, prefix, episode, previous, period, seconds):
    get("/fapi/v1/time")
    visibility = subprocess.check_output(
        ["gh", "repo", "view", PRIVATE_REPO, "--json", "visibility", "--jq", ".visibility"],
        text=True).strip()
    if visibility != "PRIVATE":
        raise RuntimeError("private backup repository is required")
    with (directory / "worker.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        feed = directory / "feed.sqlite"
        mark_restart(feed)
        collector = subprocess.Popen([sys.executable, str(SOURCE / "continuous.py"), "capture",
                                      "--feed", str(feed), "--seconds", str(seconds)])
        try:
            while True:
                time.sleep(period)
                if collector.poll() not in (None, 0):
                    raise RuntimeError(f"collector failed with {collector.returncode}; local files retained")
                try:
                    previous = publish(directory, prefix, episode, previous)
                except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
                    print(f"Checkpoint publication blocked. Local files retained. {error}",
                          file=sys.stderr, flush=True)
                    if collector.poll() is not None:
                        raise
                if collector.poll() is not None:
                    if collector.returncode:
                        raise RuntimeError(f"collector exited with {collector.returncode}")
                    break
        finally:
            if collector.poll() is None:
                collector.terminate()
                collector.wait(timeout=10)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--prefix", required=True, choices=["backup/stage33c-r2",
                                                           "backup/stage33c-r2-technical"])
    parser.add_argument("--episode", required=True)
    parser.add_argument("--previous", required=True)
    parser.add_argument("--period", type=int, default=120)
    parser.add_argument("--seconds", type=int, default=3900)
    args = parser.parse_args()
    if args.period < 15 or args.seconds < args.period:
        parser.error("require 15 <= period <= seconds")
    if not (args.directory / "pilot.sqlite").is_file():
        parser.error("restore and initialize a working ledger first")
    run(**vars(args))


if __name__ == "__main__":
    main()
