"""Descriptive scoring by arm. Unfilled alternatives are reported without a PnL label."""
import argparse
import json
from statistics import mean

from ledger import Ledger
from replay import restore


def label(ret):
    return "up" if ret > .0005 else "down" if ret < -.0005 else "flat"


def summarize(ledger):
    cases = [case for _, kind, data, _ in ledger.records() if kind == "checkpoint"
             for case in data.get("matured", [])]
    state = restore(ledger)
    result = {}
    for arm, book in state["books"].items():
        price, economics = [], []
        missing, missed, waits = 0, 0, 0
        arm_cases = [case for case in cases if arm in case["arms"]]
        for case in arm_cases:
            decision = case["decisions"][arm]
            info = case["arms"][arm]
            for key, ret in case["marks"].items():
                f = decision["forecasts"][key]
                price.append((f, ret, label(ret)))
            positive = False
            for key, alternative in info["alternatives"].items():
                if alternative["status"] != "closed":
                    missing += 1
                    continue
                net = alternative["book"]["fills"][-1]["net"]
                positive |= net > 0
                economics.append((decision["alternatives"][key], net))
            waits += decision["action"] == "WAIT"
            missed += decision["action"] == "WAIT" and positive
        fills = [f for f in book["fills"] if "net" in f]
        net = book["cash"] - 1000
        flat = [float(y == "flat") for _, _, y in price]
        result[arm] = dict(matured=len(arm_cases), pending_cases=sum(arm in c["arms"] for c in state["cases"].values()), waits=waits,
            missed_waits=missed, unfilled_alternatives=missing, cash_change=net,
            open_positions=len(book["positions"]), exit_fills=len(fills),
            direction_labels=len(price), economic_labels=len(economics),
            direction_accuracy=mean(max(("up","down","flat"), key=f.get) == y for f, _, y in price) if price else None,
            flat_accuracy=mean(flat) if price else None,
            return_mae=mean(abs(f["expected"]-r) for f,r,_ in price) if price else None,
            zero_mae=mean(abs(r) for _,r,_ in price) if price else None,
            direction_brier=mean(sum((f[k]-(k==y))**2 for k in ("up","down","flat")) for f,_,y in price) if price else None,
            net_mae=mean(abs(f["expected_net"]-r) for f,r in economics) if economics else None,
            profit_brier=mean((f["p_profit"]-(r>0))**2 for f,r in economics) if economics else None)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("database")
    print(json.dumps(summarize(Ledger(parser.parse_args().database)), indent=2))
