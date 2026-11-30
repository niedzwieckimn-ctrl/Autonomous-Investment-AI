"""Score frozen decisions using recorded marks only, including incomplete pilots."""
import argparse
from collections import defaultdict
import json
from statistics import mean

from evaluation import label
from ledger import Ledger
from replay import restore


def cases(ledger):
    settled = [case for _, kind, data, _ in ledger.records() if kind == "checkpoint"
               for case in data.get("matured", [])]
    return sorted(settled + list(restore(ledger)["cases"].values()), key=lambda c: c["observed"])


def report(ledger):
    state = restore(ledger)
    restore_cursor = state["cursor"]
    values = defaultdict(list)
    output = []
    for case in cases(ledger):
        for arm, decision in case["decisions"].items():
            data = case["arms"][arm]
            row = dict(observed=case["observed"], accepted=case["frozen_at"], arm=arm,
                       action=decision["action"], forecasts={}, alternatives={},
                       real_fills=data["real_fills"])
            for key, f in decision["forecasts"].items():
                symbol, horizon = key.split("/")
                if key not in case["marks"]:
                    row["forecasts"][key] = "MISSING" if restore_cursor >= case["observed"] + int(horizon)*60_000+5000 else "PENDING"
                    continue
                actual = case["marks"][key]
                actual_label = label(actual)
                predicted = max(("up", "down", "flat"), key=f.get)
                bars = case["snapshot"]["markets"][symbol]["candles"]["1m"]
                baseline = label(bars[-1]["c"]/bars[-2]["c"]-1)
                result = dict(actual=actual, expected=f["expected"], actual_label=actual_label,
                              predicted=predicted, hit=predicted == actual_label,
                              absolute_error=abs(f["expected"]-actual),
                              coverage=f["lower"] <= actual <= f["upper"],
                              brier=sum((f[k]-(k == actual_label))**2 for k in ("up","down","flat")),
                              flat_hit=actual_label == "flat", continuation_hit=baseline == actual_label)
                row["forecasts"][key] = result
                for group in ("all", symbol, horizon):
                    values[group].append(result)
            for key, item in data["alternatives"].items():
                row["alternatives"][key] = {k:v for k,v in item.items() if k != "book"}
                row["alternatives"][key]["fills"] = item["book"]["fills"]
            output.append(row)
    summary = {k: {"n": len(rows), **{m:mean(r[m] for r in rows) for m in
                   ("hit","absolute_error","coverage","brier","flat_hit","continuation_hit")}}
               for k,rows in values.items()}
    return dict(decisions=output, prediction_metrics=summary, books=state["books"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("database")
    ledger = Ledger(parser.parse_args().database)
    print(json.dumps(report(ledger), indent=2))
