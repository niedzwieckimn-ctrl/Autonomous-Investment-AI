"""Append-only SHA-256 chain, with transactional checkpoints and SQLite backup."""
import hashlib
import json
import sqlite3


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)


class Ledger:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.execute("""CREATE TABLE IF NOT EXISTS journal (
            seq INTEGER PRIMARY KEY, at INTEGER, kind TEXT, payload TEXT, digest TEXT)""")

    def add(self, at, kind, payload):
        encoded = canonical(payload)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            last = self.db.execute("SELECT seq,at,digest FROM journal ORDER BY seq DESC LIMIT 1").fetchone()
            seq, last_at, parent = last or (0, 0, "")
            if at < last_at:
                raise ValueError("journal time reversal")
            digest = self.digest(seq + 1, at, kind, encoded, parent)
            self.db.execute("INSERT INTO journal VALUES (?,?,?,?,?)",
                            (seq + 1, at, kind, encoded, digest))
        return digest

    @staticmethod
    def digest(seq, at, kind, encoded, parent):
        return hashlib.sha256(canonical([seq, at, kind, encoded, parent]).encode()).hexdigest()

    def records(self):
        parent, last_at = "", 0
        for expected, row in enumerate(self.db.execute("SELECT * FROM journal ORDER BY seq"), 1):
            seq, at, kind, encoded, digest = row
            if seq != expected or at < last_at or digest != self.digest(seq, at, kind, encoded, parent):
                raise ValueError(f"journal corruption at {seq}")
            parent, last_at = digest, at
            yield at, kind, json.loads(encoded), digest

    def backup(self, path):
        target = sqlite3.connect(path)
        try:
            self.db.backup(target)
        finally:
            target.close()


def similar(records, before, vector, limit=8):
    matches = []
    for at, kind, payload, _ in records:
        if kind != "checkpoint" or at >= before:
            continue
        for case in payload.get("matured", []):
            if "B" not in case["arms"]:
                continue
            distance = sum(((a-b)/scale)**2 for a, b, scale in
                           zip(vector, case["features"], (.003, .25, .003, .25, .003), strict=True))
            evidence = {k: case[k] for k in ("observed", "features", "marks")}
            decision = case["decisions"]["B"]
            evidence.update(decision=decision, outcomes=case["arms"]["B"],
                            studies=case.get("manual", {}).get("response", {}).get("studies", []),
                            forecast_errors={key: actual-decision["forecasts"][key]["expected"]
                                             for key, actual in case["marks"].items()},
                            limitation="Nearest prior case is descriptive, not evidence of recurrence.")
            matches.append((distance, at, evidence))
    matches.sort(key=lambda row: (row[0], -row[1]))
    return [{"distance": row[0], "settled_at": row[1], "experience": row[2]} for row in matches[:limit]]
