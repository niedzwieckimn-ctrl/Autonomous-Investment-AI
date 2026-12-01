"""Chronological experience extraction and model-selected analogue searches."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import median, pstdev

from evaluation import label
from ledger import Ledger, canonical

SYMBOLS = ("BTCUSDT", "ETHUSDT")
SCALES = {field: scale for symbol in SYMBOLS for field, scale in (
    (f"{symbol}.return5", .002), (f"{symbol}.volatility", .001),
    (f"{symbol}.buy_share", .2), (f"{symbol}.spread", .0001),
    (f"{symbol}.depth", 100000), (f"{symbol}.range_location", .3))}
SCALES["relative_return5"] = .002


def describe(snapshot):
    data = {}
    for symbol in SYMBOLS:
        market = snapshot["markets"][symbol]
        bars = market["candles"]["1m"][-6:]
        q = market["quote"]
        mid = (q["bid"]+q["ask"])/2
        high, low = max(b["h"] for b in bars), min(b["l"] for b in bars)
        volume = sum(b["volume"] for b in bars)
        data.update({
            f"{symbol}.return5": bars[-1]["c"]/bars[0]["c"]-1,
            f"{symbol}.volatility": pstdev(b["c"]/a["c"]-1 for a,b in zip(bars,bars[1:])),
            f"{symbol}.buy_share": sum(b["aggressive_buy"] for b in bars)/volume if volume else .5,
            f"{symbol}.spread": (q["ask"]-q["bid"])/mid,
            f"{symbol}.depth": min(q["bid_qty"]*q["bid"], q["ask_qty"]*q["ask"]),
            f"{symbol}.range_location": (mid-low)/(high-low) if high > low else .5,
        })
    data["relative_return5"] = data["BTCUSDT.return5"]-data["ETHUSDT.return5"]
    return data


def history(ledger, cutoff, arm_name="B", *, complete_only=False):
    for available, kind, payload, checkpoint in ledger.records():
        if available >= cutoff:
            break
        if kind != "checkpoint":
            continue
        for case in payload.get("matured", []):
            if arm_name not in case["arms"] or (
                complete_only and case["marks"].keys() != case["decisions"][arm_name]["forecasts"].keys()
            ):
                continue
            decision = case["decisions"][arm_name]
            manual = case.get("manual", {})
            decision_sha256 = sha256(canonical(decision).encode()).hexdigest()
            if manual.get("decision_sha256", decision_sha256) != decision_sha256:
                raise ValueError("previous decision hash mismatch")
            alternatives = {}
            arm = case["arms"][arm_name]
            for key, item in arm["alternatives"].items():
                fills = item["book"]["fills"]
                alternatives[key] = dict(status=item["status"], reason=item.get("reason"),
                                         plan=decision["alternatives"][key]["plan"], fills=fills,
                                         expected_net=decision["alternatives"][key]["expected_net"],
                                         net=fills[-1]["net"] if item["status"]=="closed" else None)
            nets = [a["net"] for a in alternatives.values() if a["net"] is not None]
            wait = None
            if decision["action"] == "WAIT":
                wait = ("profitable frozen plan skipped" if any(n>0 for n in nets) else
                        "all executed plans lost" if nets and all(n<0 for n in nets) else
                        "no plan executed" if not nets else "no executed plan made a profit")
            errors = {}
            for key, f in decision["forecasts"].items():
                actual = case["marks"].get(key)
                errors[key] = None if actual is None else dict(
                    actual=actual, error=f["expected"]-actual, label=label(actual),
                    predicted=max(("up","down","flat"), key=f.get),
                    covered=f["lower"] <= actual <= f["upper"])
            yield dict(id=decision_sha256, checkpoint_sha256=checkpoint, available=available,
                       observed=case["observed"], arm=arm_name, features=describe(case["snapshot"]),
                       quote_times={s:{k:m["quote"][k] for k in ("event","received")}
                                    for s,m in case["snapshot"]["markets"].items()},
                       recent_flow=case["snapshot"].get("recent_stream_flow"),
                       decision=decision, studies=manual.get("response", {}).get("studies", []),
                       forecasts=errors, paper_fills=arm["real_fills"],
                       paper_net=sum(row["net"] for row in arm["real_fills"]),
                       alternatives=alternatives, wait_outcome=wait)


def search(context, fields, limit, question):
    if not isinstance(question,str) or not question.strip() or not 1 <= limit <= 5:
        raise ValueError("invalid query")
    if not fields or len(set(fields)) != len(fields) or not set(fields) <= SCALES.keys():
        raise ValueError("invalid features")
    current = describe(context["snapshot"])
    pool = context["mature_experiences"]
    ranks = []
    for case in pool:
        deviations = {k:(case["features"][k]-current[k])/SCALES[k] for k in fields}
        distance = sum(v*v for v in deviations.values())/len(deviations)
        ranks.append((distance, case["id"], deviations, case))
    ranks.sort(key=lambda result: result[:2])
    matched = [dict(distance=r[0], standardized_differences=r[2], experience=r[3])
               for r in ranks[:limit]]
    dispersion = {}
    for key in ("BTCUSDT LONG","BTCUSDT SHORT","ETHUSDT LONG","ETHUSDT SHORT"):
        values = [r["experience"]["alternatives"][key]["net"] for r in matched]
        values = [v for v in values if v is not None]
        dispersion[key] = dict(n=len(values), median=median(values) if values else None,
                               min=min(values) if values else None, max=max(values) if values else None)
    return dict(question=question, fields=fields, pool_count=len(pool), n=len(matched),
                matches=matched, net_dispersion=dispersion,
                limitation="Selected dependent observations; neither frequency nor similarity proves a trading edge.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True)
    parser.add_argument("--file", type=Path, required=True)
    parser.add_argument("--fields", nargs="+", required=True)
    parser.add_argument("--question", required=True)
    parser.add_argument("--limit", type=int, default=3)
    args = parser.parse_args()
    from market import now
    ledger = Ledger(args.db)
    context = json.loads(args.file.read_text())
    digest = context.pop("request_sha256")
    if not any(k=="bridge_request" and d==digest and p==context for _,k,p,d in ledger.records()):
        raise ValueError("unverified bridge context")
    result = search(context,args.fields,args.limit,args.question)
    ledger.add(now(),"memory_search",dict(request=digest,result=result))
    print(json.dumps(result))


if __name__ == "__main__":
    main()
