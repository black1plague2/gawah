# Gawah Cloud Run deploy (status: BLOCKED on one IAM grant)

Project: project-87422f42-5bfb-4827-875, region asia-south1, service `gawah`.

## Done
- Source exported from branch gawah/l0 to `deploy\src` (clean archive).
- Dockerfile checked: honours $PORT (default 8000), no secrets baked in.
- Service account created: gawah-run@project-87422f42-5bfb-4827-875.iam.gserviceaccount.com with only roles/aiplatform.user.
- Artifact Registry repo (cloud-run-source-deploy) and source bucket were auto-created.

## Blocker
`deploy.ps1` fails at build: the default build identity
`508139759160-compute@developer.gserviceaccount.com` has no storage.objects.get on
bucket run-sources-project-87422f42-5bfb-4827-875-asia-south1.
Fix (needs project owner; I was not permitted to run it):

    gcloud projects add-iam-policy-binding project-87422f42-5bfb-4827-875 `
      --member serviceAccount:508139759160-compute@developer.gserviceaccount.com `
      --role roles/cloudbuild.builds.builder

Then run `.\deploy.ps1` (re-runnable; uses `--source .\src`).

## Notes for lanes
- DATA_DIR=/tmp/gawah: SQLite is ephemeral (lost on instance restart/scale to zero). Acceptable for demo if seeded on startup; Cloud SQL not recommended pre-demo.
- Timeout 3600 + session affinity set for WebSockets; client must reconnect on close.
- Cost guardrail: min 0, max 2 instances, 1Gi.

## Post-deploy smoke
One command checks health, config, the seal chain, every page and its same-origin scripts and styles. It creates no rows unless `--live` is given.

    python ops/tools/smoke.py https://<service-url>
    python ops/tools/smoke.py https://<service-url> --expect-video
    python ops/tools/smoke.py https://<service-url> --dial <dial.jpg> --analyst
    python ops/tools/smoke.py https://<service-url> --live <voice.wav>   # saves ONE sealed row; use on staging

Release 2 on official (revision gawah-00005-fxs, 5 Dec) ran ALL PASS, including a real Live save with first audio at 2.3 s. It prints one PASS or FAIL line per check and exits non-zero on any FAIL. `--live` reuses `ops/tools/live_e2e.py`, says "haan" and requires the seal `checked` count to grow by 1. `--dial` and `--analyst` call Gemini, so use them sparingly.

## Before recording
The demo keeps data in /tmp, so a scale-to-zero wipes it. Rebuild a believable day first (public API only, safe to re-run; it skips batches already saved today):

    python ops/tools/demo_seed.py https://gawah-508139759160.asia-south1.run.app

It adds oven batches 1-8 and moulding 31-33. For a Needs-review item, add a dial record (batch 22):

    python ops/tools/demo_seed.py https://gawah-508139759160.asia-south1.run.app --dial-mismatch <d10.jpg> --spoken 210

Add `--dry-run` to preview. d10 is a clear dial at 180 °C, so spoken 210 is a mismatch (and 210 is also over the 190 limit, so the record is flagged twice). Do not use d03; it is not reliable. The seed never creates reviews; the supervisor does that on camera.
