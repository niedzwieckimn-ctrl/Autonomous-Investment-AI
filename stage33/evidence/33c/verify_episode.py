"""Verify the bounded published decision and its recorded analogue."""
from hashlib import sha256
import json
from pathlib import Path
import sys

here = Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent.parent))
from ledger import canonical
from economic_memory import search

def read(name):
    return json.loads((here / f"episode-01-{name}.json").read_text())

context = read("context")
response = read("response")
accepted = read("accepted")
lookup = read("memory-search")
request = context.pop("request_sha256")
assert request == response["request_sha256"] == accepted["bridge_request"]
assert sha256(canonical(response["decision"]).encode()).hexdigest() == accepted["decision_sha256"]
assert lookup == search(context, lookup["fields"], 3, lookup["question"])
assert all(m["available"] < context["snapshot"]["available"] for m in context["mature_experiences"])
retrieved = {r["experience"]["id"] for r in lookup["matches"]}
assert all(r["id"] in retrieved for r in response["decision"]["memory_review"])
assert context["snapshot"]["available"] <= response["analysis_start"] <= response["analysis_end"]
assert response["analysis_end"] <= accepted["accepted_at"] < accepted["earliest_fill"]
print(json.dumps({"decision_sha256":accepted["decision_sha256"],"retrieved":sorted(retrieved)}))
