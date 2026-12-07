# Pilot operations: keeping the data, exporting it, knowing the cost

## Records survive a restart only while the backup bucket is set

The register lives in a SQLite file on the server's disk. A Cloud Run container's disk disappears when the container
restarts, so without a backup bucket **every record is lost on restart**. The server logs one warning at start-up
(`backup_disabled`) when `GAWAH_BACKUP_BUCKET` is not set.

| Variable | Meaning |
|---|---|
| `GAWAH_BACKUP_BUCKET` | Name of a Google Cloud Storage bucket you created. Unset means backups are off. |
| `GAWAH_BACKUP_PREFIX` | Folder inside the bucket. Default `gawah`. |
| `GAWAH_DATA_DIR` | Where the database, photos and usage file live. Falls back to `DATA_DIR`, then `./.data`. |
| `GAWAH_PRICE_TABLE` | Optional JSON that replaces the price table in `server/config.py`. |

What happens:

- Every 5 minutes, and once more when the server stops, each database file is copied with SQLite's online backup API
  (a consistent copy while the app is writing), checked, and uploaded to `snapshots/<time>/` with a `manifest.json`.
  An unchanged database is not uploaded again. New dial photos are uploaded once each to `photos/`.
- On boot, if the local database is missing or has no records, the newest good snapshot is downloaded, checked against
  its manifest, put in place, and the seal chain is verified. The result is in the log (`seal_verify_after_restore`)
  and at `GET /api/backup/status`.
- If the bucket cannot be reached at boot, backups stay paused until a restore has worked, so an empty database can
  never replace the real backup.
- The app only writes new objects. It never creates a bucket, changes a setting, or deletes anything. Add a bucket
  lifecycle rule (for example delete after 30 days) to cap old snapshots.
- The service account needs `roles/storage.objectUser` (or creator plus viewer) on that bucket, nothing more.
- Run exactly one instance (`--max-instances=1`): two instances would each hold a different SQLite file.
- Use `--no-cpu-throttling` (CPU always allocated), or the 5-minute timer can stall between requests. The shutdown backup
  still runs on SIGTERM (it has about 8 seconds).
- With `DATABASE_URL` set (Postgres) the main database is not backed up by this module; only usage and photos are.

## Exports

- `GET /api/rows.xlsx?from=YYYY-MM-DD&to=YYYY-MM-DD&station=<id|all>` Excel workbook: Records (each row's seal hash,
  previous hash and review), Downtime, About. Demo seed rows are left out unless `include_demo=true`.
- `GET /api/register.html?from=&to=&station=` a printable register (landscape A4). Use the browser's Print, Save as PDF.

## Usage and cost

`GET /api/usage?from=&to=` (default: last 7 days) returns calls, failures, tokens, an **estimated** cost in rupees and
`cost_per_saved_record_inr` (null when nothing was saved or metered). Prices come from `server/config.py`
(`USAGE_PRICES`, `USD_TO_INR`) and are labelled "estimate, check current Vertex pricing". Check them against current
Vertex AI pricing before quoting a number to a customer. Live sessions are metered by session length and the token
counts Gemini reports.

## Logs

One JSON object per line. Every request gets an ID (a valid incoming `X-Request-ID` is kept) that is returned in the
`X-Request-ID` header and present on every log line of that request. Failed AI calls log `ai_call_failed` with the model,
the exception class and code, and the latency. Bodies, audio, prompts, query strings and secrets are never logged.
