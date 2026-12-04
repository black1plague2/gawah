# STAGING deploy for the extra features (review, analyst, video). Separate Cloud Run service
# "gawah-next": the official "gawah" service is never touched by this script.
# Usage: .\deploy-next.ps1 [-Src <dir with Dockerfile>]   (default: .\src-next, exported by Claude)
param([string]$Src = "$PSScriptRoot\src-next")
$g = "$env:LocalAppData\Google\Cloud SDK\google-cloud-sdk\bin\gcloud.cmd"
$p = "project-87422f42-5bfb-4827-875"
$sa = "gawah-run@$p.iam.gserviceaccount.com"
& $g run deploy gawah-next --project $p --source $Src --region asia-south1 `
  --service-account $sa --allow-unauthenticated --timeout 3600 `
  --min-instances 0 --max-instances 1 --memory 1Gi --session-affinity `
  --set-env-vars "GOOGLE_GENAI_USE_VERTEXAI=TRUE,GOOGLE_CLOUD_PROJECT=$p,GOOGLE_CLOUD_LOCATION=global,GAWAH_LIVE_LOCATION=us-central1,GAWAH_LIVE_MODEL=gemini-3.8-live,GAWAH_VISION_MODEL=gemini-3.8-flash,DATA_DIR=/tmp/gawah,GAWAH_LIVE_VIDEO=1" `
  --quiet
