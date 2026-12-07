<#
.SYNOPSIS
Draft Cloud Run deploy script for the separate Gawah pilot service (gawah-pilot).
DRAFT ONLY - DO NOT RUN WITHOUT REVIEWING ALL PARAMETERS AND PREREQUISITES.

.DESCRIPTION
Before running this script, Garv must complete these 4 steps:
  1. Create the GCS backup bucket (and set a lifecycle rule, e.g. delete snapshots after 30 days).
  2. Grant roles/storage.objectUser on that bucket to the Cloud Run service account
     (plus roles/aiplatform.user for Vertex AI and roles/secretmanager.secretAccessor on the secret).
  3. Create the GAWAH_SESSION_SECRET secret in Google Cloud Secret Manager (32+ random characters).
  4. Turn sign-up on (GAWAH_SIGNUP_OPEN=1) for a few minutes to create the first owner at /signup,
     then turn it back off (GAWAH_SIGNUP_OPEN=0).

Safety guard:
  This script immediately refuses to run if -ServiceName is "gawah" or "gawah-next".
#>
[CmdletBinding()]
param(
    [string]$ServiceName = "gawah-pilot",
    [string]$Project = "project-87422f42-5bfb-4827-875",
    [string]$Region = "asia-south1",
    [string]$ServiceAccount = "",
    [string]$BackupBucket = "gawah-pilot-backups-CHANGE-ME",
    [string]$SessionSecretName = "gawah-pilot-session-secret",
    [string]$Src = ""
)

$ErrorActionPreference = "Stop"

# Never touch the hackathon official or staging services.
if ($ServiceName -in @("gawah", "gawah-next")) {
    throw "Refusing to deploy to '$ServiceName'. This script only targets the separate pilot service (for example, 'gawah-pilot')."
}

if ($BackupBucket -like "*CHANGE-ME*") {
    throw "Set -BackupBucket to the real GCS backup bucket name before deploying (current value: '$BackupBucket')."
}

if ([string]::IsNullOrWhiteSpace($ServiceAccount)) {
    $ServiceAccount = "gawah-run@$Project.iam.gserviceaccount.com"
}

if ([string]::IsNullOrWhiteSpace($Src)) {
    $Src = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
}

$gcloud = Get-Command gcloud -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source
if (-not $gcloud) {
    $gcloud = "$env:LocalAppData\Google\Cloud SDK\google-cloud-sdk\bin\gcloud.cmd"
}

$envVars = @(
    "GOOGLE_GENAI_USE_VERTEXAI=TRUE",
    "GOOGLE_CLOUD_PROJECT=$Project",
    "GOOGLE_CLOUD_LOCATION=global",
    "GAWAH_LIVE_LOCATION=us-central1",
    "GAWAH_LIVE_MODEL=gemini-3.8-live",
    "GAWAH_VISION_MODEL=gemini-3.8-flash",
    "GAWAH_LIVE_VIDEO=1",
    "GAWAH_DATA_DIR=/tmp/gawah",
    "GAWAH_BACKUP_BUCKET=$BackupBucket",
    "GAWAH_AUTH_REQUIRED=1",
    "GAWAH_DEMO_PUBLIC=0",
    "GAWAH_SIGNUP_OPEN=0",
    "GAWAH_COOKIE_SECURE=1"
) -join ","

& $gcloud run deploy $ServiceName `
    --project $Project `
    --source $Src `
    --region $Region `
    --service-account $ServiceAccount `
    --allow-unauthenticated `
    --timeout 3600 `
    --min-instances 1 `
    --max-instances 1 `
    --no-cpu-throttling `
    --memory 1Gi `
    --session-affinity `
    --set-env-vars $envVars `
    --set-secrets "GAWAH_SESSION_SECRET=${SessionSecretName}:latest" `
    --quiet

if ($LASTEXITCODE -ne 0) {
    throw "gcloud run deploy failed with exit code $LASTEXITCODE"
}
