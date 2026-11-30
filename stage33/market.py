"""Public Binance USDⓈ-M observations. Times are UTC epoch milliseconds."""
import json
import time
from urllib.parse import urlencode
from urllib.request import urlopen

SYMBOLS = ("BTCUSDT", "ETHUSDT")
INTERVALS = ("1m", "5m", "15m", "1h", "4h")


def now():
    return time.time_ns() // 1_000_000


def get(path, **params):
    with urlopen("https://fapi.binance.com" + path + "?" + urlencode(params), timeout=15) as response:
        payload = json.load(response)
    return payload, now()


def observe():
    server, _ = get("/fapi/v1/time")
    cutoff = server["serverTime"]
    markets = {}
    for symbol in SYMBOLS:
        candles = {}
        for interval in INTERVALS:
            rows, received = get("/fapi/v1/klines", symbol=symbol, interval=interval, limit=41)
            candles[interval] = [
                dict(open_time=row[0], event=row[6], received=received, o=float(row[1]),
                     h=float(row[2]), l=float(row[3]), c=float(row[4]), volume=float(row[5]),
                     aggressive_buy=float(row[9]), aggressive_sell=float(row[5])-float(row[9]))
                for row in rows if row[6] < cutoff
            ]
        markets[symbol] = {"candles": candles}
    for symbol in SYMBOLS:
        quote, received = get("/fapi/v1/ticker/bookTicker", symbol=symbol)
        markets[symbol]["quote"] = dict(event=quote["time"], received=received,
            bid=float(quote["bidPrice"]), ask=float(quote["askPrice"]),
            bid_qty=float(quote["bidQty"]), ask_qty=float(quote["askQty"]))
    return {"available": now(), "markets": markets}


def features(snapshot):
    result = []
    for symbol in SYMBOLS:
        rows = snapshot["markets"][symbol]["candles"]["1m"]
        result.extend((rows[-1]["c"] / rows[-6]["c"] - 1,
                       rows[-1]["aggressive_buy"] / max(rows[-1]["volume"], 1e-12)))
    return result + [result[0] - result[2]]


def events(previous, current):
    if previous is None:
        return ["initial"]
    reasons = []
    for symbol in SYMBOLS:
        a, b = [s["markets"][symbol]["quote"] for s in (previous, current)]
        if abs((b["ask"] + b["bid"]) / (a["ask"] + a["bid"]) - 1) >= .0005:
            reasons.append(symbol + " price")
        if min(b["bid_qty"], b["ask_qty"]) < .5 * min(a["bid_qty"], a["ask_qty"]):
            reasons.append(symbol + " liquidity")
    a, b = features(previous), features(current)
    if max(abs(a[i] - b[i]) for i in (1, 3)) > .2:
        reasons.append("aggressive flow")
    if abs(a[4] - b[4]) > .001:
        reasons.append("relative movement")
    return reasons
