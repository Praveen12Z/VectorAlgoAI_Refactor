# Frozen historical datasets

Every new authenticated research run stores a candles-v1 manifest in
full_metrics.data_coverage.dataset and the original bars in its replay payload,
including runs with no trades. Both are part of the same owner-scoped insert.
The manifest is included in the record fingerprint before saving. Identical
candles in the same market, timezone and interval reuse the same version ID.
The full SHA-256 ID identifies content. The short label is for display only.
Storage is per run, so repeat runs can consume additional space.

To reuse prices, set dataset_record to the original 64-character record_hash
in the idea sent to POST /review and POST /run. Keep market, timeframe and
years unchanged, set archive to false and omit attachment. Review shows the
version and actual bounds. The normal approval and quota checks still apply.
POST /replay accepts record_hash and returns the verified manifest and snapshot.
Existing snapshots without a manifest remain readable as legacy evidence.
Records missing their original bars cannot be replayed from the current feed.

The checksum covers timestamps, OHLC, available volume and USD conversions.
Missing volume stays missing. On every versioned read, verify the checksum,
manifest and bar count before use. Account policies allow select and insert
only. This detects drift and accidental corruption. A database administrator
can still change storage. This mechanism does not attest provider accuracy
or authenticate the origin of a client-supplied research record.

The mutable provider cache still supplies fresh research. Guest previews are
ephemeral. Forward observations use a separate feed.
