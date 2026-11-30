"""Rebuild private recovery assets and validate the restored Stage 33C databases."""
import argparse
from hashlib import file_digest,sha256
import json
from pathlib import Path
import shutil
import sqlite3
from zipfile import ZipFile

from ledger import Ledger,canonical
from replay import restore


def reconstruct(checkout, destination):
    manifest = json.loads((checkout/"backup.json").read_text())
    target = destination/Path(manifest["archive"]).name
    partial = target.with_suffix(".partial")
    total = sha256()
    with partial.open("xb") as output:
        for index, part in enumerate(manifest["parts"]):
            expected = f"parts/part-{index:04}"
            if part["path"] != expected:
                raise ValueError("archive parts out of order")
            data = (checkout/expected).read_bytes()
            if len(data)!=part["bytes"] or sha256(data).hexdigest()!=part["sha256"]:
                raise ValueError("archive part SHA-256 or size mismatch")
            total.update(data)
            output.write(data)
    if total.hexdigest() != manifest["sha256"]:
        raise ValueError("archive SHA-256 mismatch")
    partial.rename(target)
    return target


def verify(archive,destination):
    required={"pilot.sqlite","feed.sqlite","SHA256SUMS","checkpoint.json"}
    with ZipFile(archive) as source:
        if len(source.namelist())!=len(required) or set(source.namelist())!=required:
            raise ValueError("unexpected archive members")
        for name in sorted(required):
            with source.open(name) as incoming,(destination/name).open("xb") as outgoing:
                shutil.copyfileobj(incoming,outgoing)
    lines = (destination/"SHA256SUMS").read_text().splitlines()
    sums = {name:digest for digest,name in (line.split(None,1) for line in lines)}
    if set(sums)!={"pilot.sqlite","feed.sqlite"} or len(lines)!=2:
        raise ValueError("unexpected SQLite manifest")
    for name,digest in sums.items():
        path=destination/name
        with path.open("rb") as f:
            if file_digest(f,"sha256").hexdigest()!=digest:
                raise ValueError("SQLite SHA-256 mismatch")
        with sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True) as db:
            if db.execute("PRAGMA integrity_check").fetchone()!=("ok",):
                raise ValueError("SQLite integrity check failed")
    checkpoint=json.loads((destination/"checkpoint.json").read_text())
    ledger=Ledger(destination/"pilot.sqlite")
    records=list(ledger.records())
    state=restore(ledger)
    if checkpoint["journal_tip"]!=records[-1][-1] or checkpoint["cursor"]!=state["cursor"]:
        raise ValueError("checkpoint failed journal verification")
    mature_count = 0
    with sqlite3.connect((destination/"feed.sqlite").resolve().as_uri()+"?mode=ro",uri=True) as db:
        latest=db.execute("select max(received) from events").fetchone()[0]
        if latest!=checkpoint["latest_feed"] or latest<state["cursor"]:
            raise ValueError("quote database does not cover the checkpoint")
        mature=[c for _,k,d,_ in records if k=="checkpoint" for c in d.get("matured",[])]
        mature_count = len(mature)
        if mature and not state["cases"]:
            case=mature[-1]
            decision=case["decisions"]["B"]
            if sha256(canonical(decision).encode()).hexdigest()!=case["manual"]["decision_sha256"]:
                raise ValueError("decision digest mismatch")
            if case["marks"].keys()!=case.get("mark_quotes",{}).keys():
                raise ValueError("missing quote provenance")
            for key,quote in case["mark_quotes"].items():
                symbol,h=key.split("/")
                t=case["observed"]+int(h)*60000
                if not t<=quote["event"]<=quote["received"]<=t+5000:
                    raise ValueError("quote outside forecast window")
                found=db.execute("select body from events where kind='quote' and symbol=? and received=?",
                                 (symbol,quote["received"]))
                if not any(json.loads(row[0])==quote for row in found):
                    raise ValueError("original quote missing")
    return dict(checkpoint=checkpoint,open_cases=len(state["cases"]),
                mature_cases=mature_count,verified=True)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("archive",type=Path,help="local ZIP or checkout with backup.json")
    parser.add_argument("destination",type=Path)
    args=parser.parse_args()
    args.destination.mkdir(parents=True,exist_ok=False)
    archive=reconstruct(args.archive,args.destination) if args.archive.is_dir() else args.archive
    print(json.dumps(verify(archive,args.destination),indent=2))


if __name__=="__main__":
    main()
