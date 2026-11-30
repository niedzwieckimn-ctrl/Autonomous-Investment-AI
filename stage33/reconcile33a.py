"""Reconcile Stage 33A from its original, independently verified ledger."""
import argparse
import json

from diagnostics import report
from ledger import Ledger
from replay import restore


def reconcile(ledger):
    rows = report(ledger)
    state = restore(ledger)
    result = rows["decisions"][0]
    accepted, original, quotes = None, None, {}
    for at, kind, data, digest in ledger.records():
        if kind == "checkpoint" and str(result["accepted"]) in data["cases"] and at == result["accepted"]:
            original = data["cases"][str(at)]["manual"]["decision_sha256"]
            accepted = digest
        if kind != "bridge_quotes":
            continue
        for key, forecast in result["forecasts"].items():
            if key in quotes or not isinstance(forecast, dict):
                continue
            symbol, horizon = key.split("/")
            q = data.get(symbol)
            target = result["observed"] + int(horizon)*60_000
            if q and target <= q["event"] <= target+5000 and q["event"] <= q["received"] <= at:
                quotes[key] = dict(quote=q, ledger_at=at, original_digest=digest)
        if all(key in quotes for key, value in result["forecasts"].items() if isinstance(value, dict)):
            break
    if not original:
        raise ValueError("original frozen decision missing")
    return dict(decision_sha256=original, checkpoint_sha256=accepted,
                original_cursor=state["cursor"], forecast_metrics=rows["prediction_metrics"],
                forecasts={k:v if isinstance(v,dict) else "MISSING" for k,v in result["forecasts"].items()},
                first_quote_evidence=quotes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("database")
    print(json.dumps(reconcile(Ledger(parser.parse_args().database)), indent=2))
