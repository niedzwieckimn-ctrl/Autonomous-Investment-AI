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

## Independent verification of both completed episodes

On a different computer with Git, Python 3.11+ and read access to the private
backup repository, start in an empty directory on a drive with at least 4 GiB
free. The following commands use a POSIX shell (Git Bash on Windows works).

```sh
git clone --depth 1 --branch research/stage33c-economic-learning \
  https://github.com/niedzwieckimn-ctrl/Autonomous-Investment-AI.git source
repo=https://github.com/niedzwieckimn-ctrl/market-intelligence-lab-handover.git
git clone --depth 1 --branch backup/stage33c-episode01 "$repo" backup01
git clone --depth 1 --branch backup/stage33c-episode02 "$repo" backup02
test "$(git -C backup01 rev-parse HEAD)" = d5d86c2f0876e38801373f7aa83f0d2faa7e3767
test "$(git -C backup02 rev-parse HEAD)" = 14c67f88024e5c22f6a88c2780ee5182cd2bb93d
python source/stage33/restore_recovery.py backup01 restored01
python source/stage33/restore_recovery.py backup02 restored02
```

Check exit status zero on both invocations. Expect verified true, open_cases
zero and mature_cases 1 and 2, respectively. Compare each journal_tip to the
values below. Return the two JSON verification outputs and the two private
commit IDs. Never send the full databases publicly.

| Episode | ZIP SHA-256 | Journal tip |
|---|---|---|
| 01 | 714563ab75ad0921bf770d72f6d1443a24a26dcab874b2a22c3b7cfeed8ecdf5 | ceeb3b72717e4ee9d4a814caa65c04f839694447cfae26f63613f0a5b5e39a08 |
| 02 | e98f1f7cfb679028f7bec6d7a415d351efb8d34d6977e4412cfa33f050369037 | 2e3f5d9557f05e08d84ac11f816437ce680d7dc8dcf90a847f2f74fd83489a74 |

Both remote archives were downloaded and their bytes verified from Codex.
An independent SQLite restore is pending. Until both independent restores
succeed, keep the prospective sequence paused.
