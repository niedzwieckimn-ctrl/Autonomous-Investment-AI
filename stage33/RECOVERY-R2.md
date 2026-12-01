# Stage 33C R2 recovery

R2 restarts from a working copy of the verified R1/01 journal. Keep the
three complete B cases and zero open cases. Preserve the frozen R1/02
decision in the source evidence with status `MISSING_OUTCOME`. Keep the
technical exercise on a separate journal and outside economic memory.

## Worker and checkpoints

Use a persistent Linux host in a location authorized to access Binance
USDⓈ-M, with Python 3.11+, the dependencies in `requirements-33b.txt` and
write access to the authorized private backup repository. The public REST
time check and both WebSocket streams must succeed from that host.
Supervise the worker outside the model session. Set its duration to cover
the observation deadline and the final durable checkpoint.

```sh
python stage33/r2_worker.py WORKING_DIRECTORY \
  --prefix backup/stage33c-r2 --episode EPISODE --previous VERIFIED_COMMIT
```

The working directory must contain `pilot.sqlite` with a
`sequence_start` record identifying `33C-PROSPECTIVE-R2`. The worker runs
the existing quote and trade collector in a separate process. It checkpoints
the original feed and PAPER journal through SQLite's online backup API.
Each archive has a manifest and a `RESUME.md`. The publisher numbers its
Git blobs, uses a new private ref for every checkpoint, seals the manifest
last, and fetches the parts again to check their size and hashes. Verified
commit identifiers are recorded in the worker's receipts. Partial remote
refs without a manifest and local archives without receipts require
inspection. The worker preserves local files on publication failure.

Serialize any commands that write to the working journal with the worker
using `flock WORKING_DIRECTORY/paper.lock`. Before starting research,
verify an open-decision checkpoint from that host through separate
readback and replay. During research, publish the sealed decision
immediately and verify its receipt before the first measurement window.
If that receipt or the collector preflight fails, stop admission and
preserve the attempt for inspection.

## Restore and evaluate

Pin the private checkout's commit and independently known archive digest.
Restore into a fresh directory:

```sh
python stage33/checkpoint_r2.py restore PRIVATE_CHECKOUT NEW_DIRECTORY ARCHIVE_SHA256
```

The verifier checks both databases, manifests, journal hashes and
chronology, recorded feed sequence, decision hashes and original
prediction quotes. It reports unresolved forecasts, official PAPER
positions and the status of each alternative. Archive coverage ends at
the last recorded receive time. A collector restart adds an explicit gap.
Keep both sides of that gap and score only windows supported by the
original data under the frozen protocol. No data outside the archived
receive range may be inferred from the archive.

Evaluate a completed episode with `stage33/diagnostics.py`. Preserve
direction accuracy, Brier score, coverage, return MAE, FLAT and 1m
continuation baselines, plus PAPER and counterfactual execution costs
and outcomes. The bridge admits only fully labeled experiences to R2
memory, using the existing strictly prior cutoff. Compare complete
episodes across the sequence, including magnitude errors by horizon.
