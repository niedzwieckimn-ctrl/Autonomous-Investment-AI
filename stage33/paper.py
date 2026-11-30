"""Quote-based PAPER accounting. Only the displayed best level is simulated."""
from math import isfinite

CAPITAL = 1000
FEE = .0005
SLIPPAGE = .0002
MAX_AGE = 5000
MAX_POSITION = 150
MAX_EXPOSURE = 300


def number(value):
    return type(value) in (float, int) and isfinite(value)


def fill(quote, now, buy, qty, *, earliest=0):
    if not earliest <= quote["event"] <= quote["received"] <= now:
        raise ValueError("quote chronology")
    if now - quote["event"] > MAX_AGE:
        raise ValueError("stale quote")
    if not 0 < quote["bid"] <= quote["ask"]:
        raise ValueError("invalid spread")
    side = "ask" if buy else "bid"
    if not 0 < qty <= quote[side + "_qty"]:
        raise ValueError("insufficient best-level liquidity")
    return quote[side] * (1 + SLIPPAGE if buy else 1 - SLIPPAGE)


def validate(plan):
    names = ("notional", "entry", "stop", "target", "invalidate", "hold_ms", "entry_ms")
    if not all(number(plan[k]) and plan[k] > 0 for k in names):
        raise ValueError("invalid plan numbers")
    if not (plan["notional"] <= MAX_POSITION and plan["hold_ms"] <= 3_600_000
            and plan["entry_ms"] <= 120_000):
        raise ValueError("plan limits")
    stop, entry, target, invalid = (plan[k] for k in ("stop", "entry", "target", "invalidate"))
    if plan["side"] == "LONG":
        valid = stop <= invalid < entry < target
    elif plan["side"] == "SHORT":
        valid = target < entry < invalid <= stop
    else:
        valid = False
    if not valid:
        raise ValueError("invalid levels")


def portfolio():
    return dict(cash=CAPITAL, positions={}, fills=[])


def open_position(book, plan, quote, time, frozen_at):
    validate(plan)
    symbol = plan["symbol"]
    if symbol in book["positions"] or time > frozen_at + plan["entry_ms"]:
        raise ValueError("occupied or expired")
    buy = plan["side"] == "LONG"
    price = fill(quote, time, buy, min(quote["ask_qty" if buy else "bid_qty"], 1e-12),
                 earliest=frozen_at + 1)
    if (buy and not plan["invalidate"] < price <= plan["entry"]) or (
        not buy and not plan["entry"] <= price < plan["invalidate"]
    ):
        raise ValueError("entry condition")
    qty = plan["notional"] / price
    fill(quote, time, buy, qty, earliest=frozen_at + 1)
    reserved = sum(p["qty"] * p["price"] for p in book["positions"].values())
    if reserved + plan["notional"] > MAX_EXPOSURE or (
        reserved + plan["notional"] * (1 + FEE) > book["cash"]
    ):
        raise ValueError("exposure or collateral")
    fee = plan["notional"] * FEE
    book["cash"] -= fee
    raw = quote["ask" if buy else "bid"]
    spread = qty * (quote["ask"] - quote["bid"]) / 2
    slippage = qty * abs(price - raw)
    book["positions"][symbol] = dict(plan=plan, qty=qty, price=price, time=time,
                                     funding=0., entry_fee=fee, entry_spread=spread,
                                     entry_slippage=slippage)
    book["fills"].append(dict(action="OPEN", symbol=symbol, side=plan["side"], time=time,
                              quote_event=quote["event"], qty=qty, price=price, fee=fee,
                              spread=spread, slippage=slippage))


def funding(book, symbol, rate, mark, event):
    position = book["positions"].get(symbol)
    if position is None or event <= position["time"]:
        return
    if event <= position.get("funding_event", 0):
        raise ValueError("duplicate or unordered funding")
    debit = position["qty"] * mark * rate * (1 if position["plan"]["side"] == "LONG" else -1)
    position["funding"] += debit
    position["funding_event"] = event
    book["cash"] -= debit


def close(book, symbol, quote, time, fraction=1., reason="CLOSE", earliest=0):
    position = book["positions"][symbol]
    if not number(fraction) or not 0 < fraction <= 1:
        raise ValueError("invalid reduction")
    long = position["plan"]["side"] == "LONG"
    qty = position["qty"] * fraction
    price = fill(quote, time, not long, qty, earliest=max(position["time"] + 1, earliest))
    gross = qty * (price - position["price"]) * (1 if long else -1)
    fee = qty * price * FEE
    costs = fee + fraction * (position["entry_fee"] + position["funding"])
    book["cash"] += gross - fee
    row = dict(action=reason, symbol=symbol, time=time, qty=qty, price=price,
               gross=gross, costs=costs, fee=fee, net=gross-costs,
               funding=fraction * position["funding"],
               fees_total=fee + fraction * position["entry_fee"], entry_time=position["time"],
               quote_event=quote["event"])
    if "entry_spread" in position:
        row["spread"] = qty * (quote["ask"] - quote["bid"]) / 2 + fraction * position["entry_spread"]
        raw = quote["bid" if long else "ask"]
        row["slippage"] = qty * abs(price - raw) + fraction * position["entry_slippage"]
    book["fills"].append(row)
    if fraction == 1:
        del book["positions"][symbol]
    else:
        for key in ("qty", "entry_fee", "funding", "entry_spread", "entry_slippage"):
            if key in position:
                position[key] *= 1 - fraction
    return row


def exit_reason(position, quote, time):
    plan = position["plan"]
    long = plan["side"] == "LONG"
    price = quote["bid"] if long else quote["ask"]
    if (price <= plan["stop"] if long else price >= plan["stop"]):
        return "STOP"
    if (price <= plan["invalidate"] if long else price >= plan["invalidate"]):
        return "INVALIDATED"
    if (price >= plan["target"] if long else price <= plan["target"]):
        return "TARGET"
    if time >= position["time"] + plan["hold_ms"]:
        return "TIME"
    return None
