"""Verify retained sequenced evidence. Run from any directory."""
from hashlib import sha256
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))
from ledger import Ledger, canonical

context = json.loads((HERE / "context.json").read_text())
response = json.loads((HERE / "response.json").read_text())
accepted = json.loads((HERE / "accepted.json").read_text())
assert context.pop("request_sha256") == accepted["bridge_request"] == response["request_sha256"]
assert sha256(canonical(response["decision"]).encode()).hexdigest() == accepted["decision_sha256"]
with gzip.open(HERE / "journal.json.gz", "rt") as source:
    records = json.load(source)
parent = ""
seen_request = seen_response = False
previous_time = 0
for index, record in enumerate(records, 1):
    at, kind, payload, digest = record
    assert at >= previous_time
    previous_time = at
    assert Ledger.digest(index, at, kind, canonical(payload), parent) == digest
    parent = digest
    if kind == "bridge_request":
        seen_request = True
        assert digest == accepted["bridge_request"] and payload == context
    if kind == "checkpoint" and at == accepted["accepted_at"]:
        seen_response = True
        assert payload["cases"][str(at)]["manual"]["response"] == response
assert seen_request and seen_response
print(json.dumps({"records": len(records), "tip": parent,
                  "decision_sha256": accepted["decision_sha256"]}))
