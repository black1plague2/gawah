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

## Smoke test (to run after deploy)
curl -s URL/api/health ; curl -s URL/api/config (engines.live.configured must be true);
curl -o /dev/null -w "%{http_code}" URL/operator /dashboard /audit; POST typed parse, save row, GET /api/rows.

## Notes for lanes
- DATA_DIR=/tmp/gawah: SQLite is ephemeral (lost on instance restart/scale to zero). Acceptable for demo if seeded on startup; Cloud SQL not recommended pre-demo.
- Timeout 3600 + session affinity set for WebSockets; client must reconnect on close.
- Cost guardrail: min 0, max 2 instances, 1Gi.

## Before recording
The demo keeps data in /tmp, so after a scale-to-zero only the 5 seed rows return. Rebuild a believable day first (public API only, safe to re-run; it skips batches already saved today):

    python ops/tools/demo_seed.py https://gawah-508139759160.asia-south1.run.app --dial-mismatch <dial.jpg> --spoken 180

Drop the two `--dial-mismatch ... --spoken ...` arguments to skip the Needs-review row, or add `--dry-run` to preview. Use a dial photo that reads far from the spoken value (for example d03.jpg with 180). It never creates reviews; the supervisor does that on camera.
