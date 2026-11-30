# Stage 33C continuation — PARTIAL

On 30 November 2026 the original collector was still recording the first
episode. Its decision, SHA-256 b51792f4464ffd7c398564fecd3b7ae4c633cfdeff57145cb3bf9d560164980a,
was preserved. The restored checkpoint contains six labels, all from original
Futures quotes. The 60-minute target for both symbols had not occurred at
this checkpoint. Earliest next snapshot is 22:38:05.487 Europe/Warsaw,
subject to the complete maturity and backup gates.

| Horizon | BTC observed | ETH observed | Correct |
|---|---:|---:|---:|
| 1 min | +0.07838% UP | +0.12554% UP | 1/2 |
| 5 min | +0.01942% FLAT | +0.15816% UP | 0/2 |
| 15 min | +0.23652% UP | +0.38339% UP | 0/2 |
| 60 min | PENDING | PENDING | — |

Portfolios and frozen plans are unchanged. WAIT generated 0 USDT. ETH SHORT
was the sole closed alternative (−0.231759 USDT net); three plans expired
unfilled. One earlier mature experience was used in the original analysis.
There is no isolated control. Improvement remains UNVERIFIED.

A coherent SQLite backup was created, zipped, then restored into a separate
directory. Both restored databases passed full SQLite integrity checks, file
hash checks, ledger chain validation and checkpoint tip comparison. Original
decision digest and all four terminal plan statuses were checked on the copy.
The ZIP remains local at /workspace/work/33c/stage33c-episode01-checkpoint15m.zip.
No independently accessible copy has been confirmed. The conversation
output location is absent in this runtime. Full raw files were not sent to
GitHub. A private authorized destination is pending.
