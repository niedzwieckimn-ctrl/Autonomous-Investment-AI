# Stage 33C recovery

A private branch contains ordered Git blobs of the archive and a sealed
backup.json. The uploader checks repository visibility, refuses an existing
branch and reads the sealed archive back to verify its SHA-256. An incomplete
upload has no backup.json. Use an unused branch for a later verified checkpoint.
No market data or journal is pushed to the public source repository.

From an independent computer or instance with access to the private repository,
clone only the episode branch:

```sh
git clone --depth 1 --branch backup/stage33c-episode01 \
  https://github.com/niedzwieckimn-ctrl/market-intelligence-lab-handover.git backup-episode01
git -C backup-episode01 rev-parse HEAD
python stage33/restore_recovery.py backup-episode01 restored-episode01
```

Run the last command from the parent of the source checkout or use the full
path to restore_recovery.py. The new destination must have room for the archive
and both extracted databases. Python 3.11+ is required. The verifier checks the
archive hash, each database hash, SQLite integrity, journal chain and tip,
chronology and original quote provenance. Keep the output with the commit ID.

The expected episode 01 private commit is
d5d86c2f0876e38801373f7aa83f0d2faa7e3767.
The archive digest is
714563ab75ad0921bf770d72f6d1443a24a26dcab874b2a22c3b7cfeed8ecdf5.

After an episode, stop its collector only after the protocol window closes.
Preserve the complete quote DB and consistent SQLite journal and validate the
checkpoint. For an already created ZIP in the recovery format:

```sh
python stage33/publish_recovery.py archive.zip \
  niedzwieckimn-ctrl/market-intelligence-lab-handover backup/stage33c-new-checkpoint
```

Use a new branch name per checkpoint. Keep the original databases until the
remote readback and independent restore both pass. Only then open the first
fresh context of a separately named prospective sequence. Use the existing
Stage 33C protocol and include only eligible, mature prior cases. Keep an
incomplete prior episode in its original status. Backfilling from a different
quote stream cannot settle that episode.
