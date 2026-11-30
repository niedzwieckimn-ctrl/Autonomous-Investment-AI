# Stage 33B diagnostic protocol

Prospective assisted model pilot, single B arm, maximum ten decisions. Start at
the first snapshot after the 60-second collector check starts. Each next
snapshot is the first available after the previous decision has been accepted,
with at least 60 seconds between snapshot timestamps. A human/model bridge
produces the JSON before the four-minute snapshot TTL. Record failed attempts.
No curve selection or reanalysis after outcomes. BTCUSDT and ETHUSDT always paired.

Paper capital 1000 USDT, 1×, 100 USDT per alternative, existing 150/300 USDT limits
remain. Maximum plan hold 180 seconds, entry window at most 20 seconds. Existing
5-bps fee and 2-bps slippage each side; observed spread and historical official
funding. First fresh post-acceptance quote subject to conditional entry,
displayed size, invalidation, maximum 20 bps mid drift from T0, and a target
that covers fees and slippage at the observed fill. This final test is a
necessary bound and cannot validate the modeled probability or net expectation.
Quote horizons and FLAT definition follow PROTOCOL.md.

Compare direction to FLAT and persistence of the last closed 1m return,
compute multiclass Brier, expected return MAE and coverage. Keep missing
quote windows missing. Compare realized PAPER to cash, score frozen
alternatives separately. No memory-effect claim without a control arm.

The market recorder independently writes USDⓈ-M best bids/offers and aggregate
trades. It stores exchange and receive times and disconnects. PAPER settlement
consumes recorded quote frames, at most one per symbol per local millisecond.
This is buffered replay, so the fill clock is the quote availability clock;
ledger processing time is separate. Candle context is obtained from public REST.

Pilot execution notes are recorded in evidence/33b/REPORT.md, including the
one timestamp-cadence deviation and the expired ninth submission. Retain the
rejected response as an attempted analysis without a scored decision.
