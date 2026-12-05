# Deploy the Ask Gawah owner agent to Agent Runtime in Garv's Gemini Enterprise project.
# Garv runs this. It creates a small billable Agent Runtime instance (cents for a demo).
# Afterwards: Gemini Enterprise console > Agents > Add an agent > "Custom agent via Agent Runtime",
# then paste the reasoningEngines resource name this script prints.
$ErrorActionPreference = 'Stop'
$project = 'project-f0c9aa74-b63d-4c34-887'   # the project that holds the Gemini Enterprise app (free trial to 4 Jan 2027)
$region  = 'us-central1'                      # Agent Runtime region; the Enterprise app is global, so any region works
$gcloud  = "$env:LocalAppData\Google\Cloud SDK\google-cloud-sdk\bin\gcloud.cmd"
$repo    = 'C:\Users\GARV BANSAL\Documents\gawah-wt\integration'

Write-Host "1/4 Enabling the build APIs in $project (free to enable)" -ForegroundColor Cyan
& $gcloud services enable cloudbuild.googleapis.com artifactregistry.googleapis.com aiplatform.googleapis.com --project $project

Write-Host "2/4 Installing the deploy tools in a separate venv (the app's venv is not touched)" -ForegroundColor Cyan
$venv = Join-Path $env:TEMP 'gawah-enterprise-venv'
if (-not (Test-Path "$venv\Scripts\python.exe")) {
  & 'C:\Users\GARV BANSAL\Documents\bolo-gemini\.venv\Scripts\python.exe' -m venv $venv
}
$py = "$venv\Scripts\python.exe"
& $py -m pip install --quiet 'google-adk==2.16.0' 'google-genai==3.7.0' 'google-cloud-agentplatform>=2.2,<3'

Write-Host "3/4 Deploying the agent (Cloud Build takes about 5-15 minutes)" -ForegroundColor Cyan
$env:GOOGLE_GENAI_USE_VERTEXAI = 'TRUE'
$env:GOOGLE_CLOUD_PROJECT = $project
$env:GOOGLE_CLOUD_LOCATION = 'global'
$env:PYTHONIOENCODING = 'utf-8'
Set-Location $repo
& $py ops/gemini_enterprise/deploy.py --project $project --region $region --yes-deploy
if ($LASTEXITCODE -ne 0) { Write-Host "Deploy failed: copy the output above to Claude. Do not re-run blindly: check Agent Runtime in the console first, a failed run may still have created an instance." -ForegroundColor Red; exit 1 }

Write-Host "4/4 Done. Paste this resource name into 'Custom agent via Agent Runtime':" -ForegroundColor Green
Get-Content ops/gemini_enterprise/deployed.json
