"""Stateful paired PAPER replay on an incrementally consumed quote stream."""
from copy import deepcopy

from intelligence import ACTIONS, HORIZONS, check
from ledger import similar
from market import SYMBOLS, features
from paper import FEE, SLIPPAGE, close, exit_reason, fill, funding, open_position, portfolio


def initial():
    return {"books": {arm: portfolio() for arm in ("A", "B")}, "cases": {}, "cursor": 0}


def restore(ledger):
    state = initial()
    for _, kind, payload, _ in ledger.records():
        if kind == "checkpoint":
            state = {k: v for k, v in payload.items() if k != "matured"}
    return state


def inputs(ledger, state, arm, snapshot):
    vector = features(snapshot)
    return deepcopy(state["books"][arm]), (
        similar(ledger.records(), snapshot["available"], vector) if arm == "B" else [])


def freeze(ledger, state, snapshot, decisions, frozen_at, *, manual=None):
    observed = snapshot["available"]
    if not state["cursor"] <= observed <= frozen_at or set(decisions) != ({"A", "B"} if manual is None else {manual["arm"]}):
        raise ValueError("invalid paired cutoff")
    for market in snapshot["markets"].values():
        for row in [market["quote"], *(r for rows in market["candles"].values() for r in rows)]:
            if not row["event"] <= row["received"] <= observed:
                raise ValueError("observation lookahead")
    case = dict(observed=observed, frozen_at=frozen_at, snapshot=snapshot,
                features=features(snapshot), decisions=decisions, arms={}, marks={})
    if manual is not None:
        case["manual"] = manual
    for arm, decision in decisions.items():
        check(decision)
        case["arms"][arm] = dict(pending_real=True, real_fills=[], alternatives={
            action: dict(book=portfolio(), status="pending") for action in ACTIONS})
    state = deepcopy(state)
    for older in state["cases"].values():
        for info in older["arms"].values():
            info["pending_real"] = False
    if str(frozen_at) in state["cases"]:
        raise ValueError("duplicate decision time")
    state["cases"][str(frozen_at)] = case
    ledger.add(frozen_at, "checkpoint", state)
    return state


def try_entry(book, plan, quotes, at, frozen, *, guard=None, status_log=None):
    if at > frozen + plan["entry_ms"]:
        if status_log is not None:
            status_log["reason"] = "entry expired"
        return "unfilled"
    symbol = plan["symbol"]
    if symbol not in quotes:
        return "pending"
    quote = quotes[symbol]
    try:
        if guard is not None:
            buy = plan["side"] == "LONG"
            side = "ask" if buy else "bid"
            size = plan["notional"] / quote[side] if quote[side] > 0 else 0
            price = fill(quote, at, buy, size, earliest=frozen+1)
            mid = (quote["bid"]+quote["ask"])/2
            old = (guard["bid"]+guard["ask"])/2
            if abs(mid/old - 1) > .002:
                status_log["reason"] = "mid drift exceeded 20 bps"
                return "unfilled"
            if buy and price <= plan["invalidate"] or not buy and price >= plan["invalidate"]:
                status_log["reason"] = "invalidation crossed"
                return "unfilled"
            target_exit = plan["target"] * (1-SLIPPAGE if buy else 1+SLIPPAGE)
            potential = (target_exit-price)*(1 if buy else -1) - FEE*(price+target_exit)
            if potential <= 0:
                status_log["reason"] = "target cannot cover friction"
                return "unfilled"
        open_position(book, plan, quote, at, frozen)
    except ValueError as error:
        if status_log is not None:
            status_log["last_rejection"] = dict(at=at, reason=str(error))
        return "pending"
    return "open"


def auto_exit(book, quotes, at, funding_rows):
    results = []
    for row in funding_rows:
        funding(book, row["symbol"], row["rate"], row["mark"], row["event"])
    for symbol, position in list(book["positions"].items()):
        if symbol not in quotes:
            continue
        reason = exit_reason(position, quotes[symbol], at)
        if reason:
            try:
                results.append(close(book, symbol, quotes[symbol], at, reason=reason))
            except ValueError:
                continue
    return results


def advance(ledger, state, at, quotes, funding_rows=(), *, journal_at=None):
    if at <= state["cursor"]:
        raise ValueError("repeated or unordered frame")
    for row in funding_rows:
        if not state["cursor"] < row["event"] <= at:
            raise ValueError("unordered funding")
    if ledger is not None:
        state = deepcopy(state)
    state["cursor"] = at
    # Funding and automatic exits belong to the book even if a different case is active.
    for arm, book in state["books"].items():
        exits = auto_exit(book, quotes, at, funding_rows)
        for row in exits:
            for case in state["cases"].values():
                info = case["arms"].get(arm, {})
                if row["symbol"] == info.get("opened_symbol") and not info.get("real_closed"):
                    info["real_closed"] = True
                    info["real_fills"].append(row)
    for case in state["cases"].values():
        frozen = case["frozen_at"]
        for symbol, quote in quotes.items():
            for h in HORIZONS:
                target = case["observed"] + h * 60_000
                key = f"{symbol}/{h}"
                if key not in case["marks"] and max(target, frozen + 1) <= quote["event"] <= target+5000:
                    if quote["event"] <= quote["received"] <= min(at, target+5000) and 0 < quote["bid"] <= quote["ask"]:
                        old = case["snapshot"]["markets"][symbol]["quote"]
                        case["marks"][key] = (quote["bid"]+quote["ask"])/(old["bid"]+old["ask"])-1
                        if case.get("manual", {}).get("continuous"):
                            case.setdefault("mark_quotes", {})[key] = quote
        for arm, info in case["arms"].items():
            if at <= frozen:
                continue
            decision = case["decisions"][arm]
            action, book = decision["action"], state["books"][arm]
            if info["pending_real"]:
                if action in ACTIONS:
                    plan = decision["alternatives"][action]["plan"]
                    guard = case["snapshot"]["markets"][plan["symbol"]]["quote"] if case.get("manual", {}).get("continuous") else None
                    result = try_entry(book, plan, quotes, at, frozen, guard=guard, status_log=info)
                    info["pending_real"] = result == "pending"
                    if result == "open":
                        info["opened_symbol"] = plan["symbol"]
                elif action in ("CLOSE", "REDUCE"):
                    symbol = decision["symbol"]
                    if symbol not in book["positions"] or at > frozen + 120_000:
                        info["pending_real"] = False
                    elif symbol in quotes:
                        try:
                            row = close(book, symbol, quotes[symbol], at, decision.get("fraction", 1.),
                                        reason=action, earliest=frozen+1)
                        except ValueError:
                            pass
                        else:
                            info["pending_real"] = False
                            info["real_fills"].append(row)
                            if action == "CLOSE":
                                for origin in state["cases"].values():
                                    details = origin["arms"].get(arm, {})
                                    if details.get("opened_symbol") == symbol and not details.get("real_closed"):
                                        details["real_closed"] = True
                else:
                    info["pending_real"] = False
            for key, item in info["alternatives"].items():
                if item["status"] == "open":
                    if auto_exit(item["book"], quotes, at, funding_rows):
                        item["status"] = "closed"
                if item["status"] == "pending":
                    plan = decision["alternatives"][key]["plan"]
                    guard = case["snapshot"]["markets"][plan["symbol"]]["quote"] if case.get("manual", {}).get("continuous") else None
                    item["status"] = try_entry(item["book"], plan, quotes, at, frozen,
                                               guard=guard, status_log=item)
    if ledger is not None:
        ledger.add(at if journal_at is None else journal_at, "checkpoint", state)
    return state


def mature(ledger, state, at, *, journal_at=None):
    if at < state["cursor"]:
        raise ValueError("settlement before cursor")
    # Keep case and experience copies in the same journal transaction via one checkpoint.
    state = deepcopy(state)
    ready = []
    for key, case in list(state["cases"].items()):
        if at < case["observed"] + 3_605_000:
            continue
        if any(arm["pending_real"] or (arm.get("opened_symbol") and not arm.get("real_closed"))
               or any(a["status"] in ("open", "pending") for a in arm["alternatives"].values())
               for arm in case["arms"].values()):
            continue
        del state["cases"][key]
        ready.append(case)
    state["cursor"] = at
    ledger.add(at if journal_at is None else journal_at, "checkpoint", {**state, "matured": ready})
    return state
