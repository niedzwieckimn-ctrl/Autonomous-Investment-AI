# Stage 33 — AI Trader PAPER prototype

This is an isolated research prototype. It starts with empty experience memory.
The legacy repository was inspected for PAPER, persistence and research code.
Legacy Spot strategy and execution code are separate and do not drive this runner.

| Function | Module |
|---|---|
| Binance observations, pre-decision features, analysis triggers | market.py |
| Stateless model, Python statistical tool, forecast and plan validation | intelligence.py |
| Quote-side PAPER fills, collateral, funding and exits | paper.py |
| Two books, frozen alternatives, quote-by-quote transitions and maturity | replay.py |
| SQLite checkpoints, verification and mature B-only similarity retrieval | ledger.py |
| Probe, PAPER driver and backup commands | run.py |
| Descriptive forecast and outcome scoring | evaluation.py |

Python 3.11+ standard library only. From this directory:

```sh
python -m unittest discover -s tests -v
python run.py probe --db probe.sqlite
python run.py verify --db probe.sqlite
python run.py backup --db probe.sqlite --destination probe-backup.sqlite
python run.py verify --db probe-backup.sqlite
python evaluation.py probe.sqlite
```

For the real model set OPENAI_API_KEY and STAGE33_MODEL through the environment
using a model supporting Chat Completions tools and JSON mode. Run
`python run.py paper --db experiment.sqlite --frames 3`. Never reuse a probe DB
for a research run. Run a single writer per experiment. The model adapter sends
market context and, for B, mature research records to the API. Keep credentials
and runtime ledgers out of Git. No private market endpoints are used.

To resume on a new machine, check out the research branch, restore the separately
exported SQLite file, and compare the verification record count and tip digest
with the saved values. Run tests and resume with the same model and configuration.
Use the SQLite backup command rather than copying an actively written DB file.
The chain detects record mutation but requires an independently retained tip
to detect truncation or full chain replacement.

Limits: REST polling is synchronous, including paired model calls. Quotes between
polls are unavailable; stop/target chronology and second-scale execution cannot
be established. The bounded Python tool computes descriptive OHLCV statistics;
arbitrary Python, chart input and model-driven postmortem calls are not included.
There is no continuously running WebSocket collector, promoted strategy or live
routing. Costs are protocol assumptions, not measured exchange fees or actual
fill quality. Production historical ingestion, cost stress replay and statistical
inference remain to be verified before an economic campaign.

## Stage 33A manual-model-bridge

In a fresh database, make a sealed context and run snapshot-only studies:

```sh
python bridge.py export --db pilot.sqlite --file context.json --arm A
python bridge.py study --db pilot.sqlite --file context.json --bars 5 --question "Is the latest move confirmed by aggressive volume?"
```

Give only the exported context and verified study outputs to the model. Ask it
which studies to run and use the exact outputs in its response. The submission
JSON contains `request_sha256`, `model`, `analysis_start`, `analysis_end`,
`studies` and `decision`. Use epoch milliseconds and the decision format in the
exported prompt. The model provenance is operator-attested. The SQLite chain
attests what was accepted and its order, independent of model attribution.

```sh
python bridge.py submit --db pilot.sqlite --file response.json
python bridge.py collect --db pilot.sqlite --seconds 3700
python run.py verify --db pilot.sqlite
python evaluation.py pilot.sqlite
```

The snapshot expires for submission after four minutes. The first permitted
execution is strictly after acceptance, subject to the plan's shorter entry
window. A forecast whose observation window ends before acceptance is missing.
Collect without overlapping writers. Collection can be restarted from the
last checkpoint; a gap leaves missed quote windows missing. Single-arm bridge
pilots do not establish A/B isolation or a memory advantage.

## Stage 33B continuous capture

Install `python -m pip install -r requirements-33b.txt` in your local
environment. Run capture as a separate process:

```sh
python continuous.py capture --feed feed.sqlite --seconds 3950
```

With a fresh pilot ledger and capture running, export the bridge context
with `python bridge.py export --db pilot.sqlite --feed feed.sqlite --file context.json --arm B`.
Use the sealed study and submit commands above. The continuous pilot additionally
requires `observation` and `falsification` in the decision JSON, at least two
hypotheses and the 100 USDT plan bounds in PROTOCOL-33B.md. Wait until the scheduled
next decision before exporting the next context. The capture process stays
independent throughout. Use one process at a time for ledger writes.

```sh
python continuous.py pump --ledger pilot.sqlite --feed feed.sqlite
python diagnostics.py pilot.sqlite
python backup33b.py pilot.sqlite feed.sqlite backup
(cd backup && sha256sum -c SHA256SUMS)
```

The PAPER pump uses recorded receive times and records its separate ledger
processing time. Re-running it resumes after the verified quote cursor. The
collector records connection losses and both exchange and local timestamps.
The aggregate trade subscription reports exchange-aggregated events rather than
individual trades. Marketable fills at public best levels are a simulation.

## Stage 33C sequential economic memory

Use the verified copy of the preceding pilot as the optional seed. The 33A
legacy flag admits only a completed historical arm A and keeps its provenance.
The new pilot uses one assisted arm B. No isolated comparison has been run.

```sh
python bridge.py export --learning --arm B --db pilot.sqlite --feed feed.sqlite \
  --seed-db 33b-verified/pilot.sqlite --legacy-a-db 33a.sqlite --file context.json
python economic_memory.py --db pilot.sqlite --file context.json --limit 3 \
  --fields BTCUSDT.buy_share ETHUSDT.buy_share relative_return5 \
  --question 'How did earlier relative-flow setups settle after costs?'
python bridge.py submit --db pilot.sqlite --file response.json
```

The feature list above is an example. Let the model choose features and
record the query. A decision using a nonempty memory needs a review of
retrieved IDs with similarity, difference, economic outcome and effect.
Continue quote capture while the model uses the sealed context. After
T0 + 60 minutes + 5 seconds and plan settlement, run the PAPER pump and
backup commands. Export the next decision only after checking the ledger
and backup. Leave absent quote windows missing. See PROTOCOL-33C.md.
