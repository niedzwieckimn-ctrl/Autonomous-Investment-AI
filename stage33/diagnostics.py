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


def trading(book):
    exits = [row for row in book["fills"] if "net" in row]
    opened = [row for row in book["fills"] if row["action"] == "OPEN"]
    complete = defaultdict(float)
    active = {position["time"] for position in book["positions"].values()}
    for row in exits:
        if row.get("entry_time") not in active:
            complete[(row["symbol"], row.get("entry_time", row["time"]))] += row["net"]
    gains = sum(v for v in complete.values() if v > 0)
    losses = -sum(v for v in complete.values() if v < 0)
    gross = sum(row["gross"] for row in exits)
    net = book["cash"] - 1000
    peak = balance = 1000
    drawdown = 0.
    for row in book["fills"]:
        balance += row.get("gross", 0) - row["fee"] - row.get("funding", 0)
        peak = max(peak, balance)
        drawdown = max(drawdown, peak-balance)
    fees = sum(row["fee"] for row in book["fills"])
    spread = sum(row.get("spread",0) for row in exits)
    slippage = sum(row.get("slippage",0) for row in exits)
    funding = sum(row.get("funding",0) for row in exits)
    return dict(long=sum(row.get("side")=="LONG" for row in opened),
                short=sum(row.get("side")=="SHORT" for row in opened),
                entries=len(opened), exits=len(exits), gross_after_spread_slippage=gross,
                gross_from_mid=gross+spread+slippage, fees=fees, spread=spread,
                slippage=slippage, funding=funding, net_vs_cash=net,
                win_rate=sum(v>0 for v in complete.values())/len(complete) if complete else None,
                profit_factor=gains/losses if losses else None, realized_drawdown=drawdown,
                double_costs=net-fees-spread-slippage-funding if not active else None,
                without_best=net-max(complete.values()) if complete else net,
                open_positions=len(book["positions"]))


def report(ledger):
    state = restore(ledger)
    restore_cursor = state["cursor"]
    values = defaultdict(list)
    output = []
    economic = []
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
                              coverage=f["lower"] <= actual <= f["upper"], interval_width=f["upper"]-f["lower"],
                              brier=sum((f[k]-(k == actual_label))**2 for k in ("up","down","flat")),
                              flat_hit=actual_label == "flat", continuation_hit=baseline == actual_label)
                if key in case.get("mark_quotes", {}):
                    result["quote"] = case["mark_quotes"][key]
                row["forecasts"][key] = result
                for group in ("all", symbol, horizon):
                    values[group].append(result)
            for key, item in data["alternatives"].items():
                row["alternatives"][key] = {k:v for k,v in item.items() if k != "book"}
                row["alternatives"][key]["fills"] = item["book"]["fills"]
                if item["status"] == "closed":
                    forecast = decision["alternatives"][key]
                    net = item["book"]["fills"][-1]["net"]
                    economic.append(dict(actual_net=net, expected_net=forecast["expected_net"],
                                         p_profit=forecast["p_profit"]))
            output.append(row)
    summary = {k: {"n": len(rows), **{m:mean(r[m] for r in rows) for m in
                   ("hit","absolute_error","coverage","interval_width","brier","flat_hit","continuation_hit")}}
               for k,rows in values.items()}
    economic_metrics = dict(n=len(economic), positive=sum(v["actual_net"] > 0 for v in economic))
    if economic:
        economic_metrics.update(
            net_mae=mean(abs(v["actual_net"]-v["expected_net"]) for v in economic),
            profit_brier=mean((v["p_profit"]-(v["actual_net"]>0))**2 for v in economic))
    return dict(decisions=output, prediction_metrics=summary, books=state["books"],
                alternative_metrics=economic_metrics,
                trading={arm:trading(book) for arm,book in state["books"].items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("database")
    ledger = Ledger(parser.parse_args().database)
    print(json.dumps(report(ledger), indent=2))
