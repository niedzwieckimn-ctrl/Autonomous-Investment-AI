# Stage 33C — technical learning only, partial pilot

Verdict: TECHNICAL_LEARNING_ONLY. Memory impact: UNVERIFIED. One authentic
assisted analysis is frozen, zero new episodes are fully mature at this
checkpoint. Codex CLI still fails before model invocation with app-server
Read-only file system (os error 30). No independent A/B responses exist.

## Preservation of the prior work

The original 33B WebSocket process was active at inspection (PID 1735). From its
chronological quote database and original ledger we produced a consistent
SQLite copy, replayed it offline and verified the new backup and ZIP. The copy
contains 54/72 forecast labels, including all 18 fifteen-minute labels. All
eighteen 60-minute labels were still pending at its market cursor. No price
backfill. Direction hit 23/54 (15m 8/18), MAE 0.09719 percentage points, Brier
0.64899, coverage 54/54. A separate continuation already launched during 33B
is expected to capture the remaining original quote windows while it runs.
The signed checkpoint and original-cutoff checksums are adjacent.

The original 33A ledger now also contains both one-hour labels. BTC −0.4722%
and ETH −0.4482%, both DOWN as predicted. Across all horizons, 5/8 hits,
0.1745 pp MAE, Brier 0.509575 and coverage 8/8. The 33A decision hash is unchanged.

## Stage 33C episode 1

One real Codex analysis selected two Python studies and a query over aggressive
buy shares, relative return and prices' locations within the recent range.
It cited the settled 33A decision
08da415fb12818d4f1ba9ff3120fd8c74a450797082314fc8356ea8990009b07.
The sole filled plan from that earlier WAIT was BTC LONG, −0.271492 USDT net.
Three alternatives were unfilled. 33A was an ETH-led rebound; BTC led the
current five-minute move. The model documented that it reduced near-term
confidence in ETH follow-through but kept the immediate BTC upside skew.
It explicitly treated one analog as insufficient evidence of recurrence.

Episode 1 chose WAIT. The two available 1-minute labels were UP:
BTC +0.07838%, correctly called UP, and ETH +0.12554%, called FLAT.
MAE 0.08446 pp, Brier 0.5716, coverage 2/2, mean interval width 0.415 pp.
FLAT and simple continuation each scored 0/2. When immediate ETH strength
was discounted in this assessment, the resulting class was wrong. There is
no matched response without memory to attribute the error or determine a
causal effect. Five-, fifteen- and sixty-minute labels were pending at the cutoff.

There were no PAPER entries, exits, fees or funding. Net PnL and realized
drawdown were 0 USDT, equal to cash. The only filled frozen alternative was
ETH SHORT: −0.131693 USDT after spread and slippage, −0.231759 USDT net
after −0.100066 USDT commissions, and zero funding. Its expected net was
−0.07 USDT. The simulated spread cost was 0.025839 USDT and slippage
0.040026 USDT, already included in the before-commission result. Three
plans expired. WAIT outperformed the single executable plan in this case.
Win rate and profit factor are undefined for the portfolio. Doubled-cost
and without-best outcomes were both 0. No economic advantage established.

Analysis and acceptance spanned 31.454 seconds from T0, with mid movement
during analysis of +0.01994% BTC and +0.05046% ETH. See the sealed response,
timings, retrieval detail and per-forecast score files. Ten tests passed.
A background settlement and backup job is running for episode 1. Its future
success has not been verified. A second analysis was not opened while the
first could still mature. Five fully mature episodes are required to complete
the pilot. Further model invocations need an assisted session while CLI is
blocked.

## Backups and verification

Full 33B and partial 33C ZIPs are in /workspace/work/33c. Each contains the
matched SQLite databases, verification manifest and checkpoint metadata.
Both ZIPs passed archive testing. The managed workspace offers no configured
private file portal or mounted conversation output path. Large raw data stay
local. Published evidence is bounded. Verify it with
sha256sum -c MANIFEST.sha256 from this directory and run
python evidence/33c/verify_episode.py from stage33. The SQLite backup
procedure is documented in README.md.
