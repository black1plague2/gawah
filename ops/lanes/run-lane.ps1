# Launch one Gawah Codex lane. Usage (from any PowerShell window):
#   & "C:\Users\GARV BANSAL\Documents\gawah-lanes\run-lane.ps1" L0
# Lanes L1-L5 run in their own git worktree under Documents\gawah-wt\<lane>.
param([Parameter(Mandatory)][ValidateSet('L0','L0FIX','L1','L2','L3','L4','L5','FIX','DOCS','PARSERFIX','REVIEW','ANALYST','VIDEO','LAYOUT','FINAL','WRAPUP','NARRATED')][string]$Lane)

$lanes = 'C:\Users\GARV BANSAL\Documents\gawah-lanes'
$repo  = 'C:\Users\GARV BANSAL\Documents\bolo-gemini'
$route = @{
  L0  = @{ model='gpt-6.1-sol';   effort='high';   base='gawah/plan' }
  L0FIX=@{ model='gpt-6.1-sol';   effort='medium'; base='gawah/l0' }
  L1  = @{ model='gpt-6-astra';   effort='high';   base='gawah/l0' }
  L2  = @{ model='gpt-6.1-sol';   effort='medium'; base='gawah/l0' }
  L3  = @{ model='gpt-6.1-sol';   effort='medium'; base='gawah/l0' }
  L4  = @{ model='gpt-6.1-terra'; effort='high';   base='gawah/integration' }
  L5  = @{ model='gpt-6.1-sol';   effort='medium'; base='gawah/l0' }
  PARSERFIX=@{ model='gpt-6.1-sol'; effort='medium'; base='gawah/l0' }
  FIX = @{ model='gpt-6-astra';   effort='high';   base='gawah/integration' }
  REVIEW=@{ model='gpt-6.1-sol'; effort='medium'; base='gawah-release-1' }
  ANALYST=@{ model='gpt-6.1-sol'; effort='high'; base='gawah-release-1' }
  LAYOUT=@{ model='gpt-6.1-terra'; effort='high'; base='gawah-release-1' }
  VIDEO=@{ model='gpt-6-astra'; effort='high'; base='gawah-release-1' }
  FINAL=@{ model='gpt-6.1-sol'; effort='high'; base='gawah-release-2' }
  WRAPUP=@{ model='gpt-6.1-sol'; effort='high'; base='gawah/integration' }
  NARRATED=@{ model='gpt-6.1-sol'; effort='high'; base='gawah/integration' }
  DOCS= @{ model='gpt-6-luna';    effort='medium'; base='gawah/integration' }
}[$Lane]

$branch = if ($Lane -eq 'L0FIX') { 'gawah/l0' } else { "gawah/$($Lane.ToLower())" }
if ($Lane -in 'L0','L0FIX') {
  $dir = $repo
} else {
  $dir = "C:\Users\GARV BANSAL\Documents\gawah-wt\$($Lane.ToLower())"
  if (-not (Test-Path $dir)) {
    git -C $repo worktree add -b $branch $dir $route.base
  }
}

$prompt = "You are the $Lane lane builder for the Gawah repo. Your working directory is $dir on branch $branch. " +
  "First read $lanes\common.md, then $lanes\$Lane.md, then docs/GAWAH_PLAN.md, docs/research/*.md, AGENTS.md and docs/HANDOFF.md if they exist. " +
  "If the branch does not exist yet, create it from $($route.base). Do the whole brief. Never open .env.txt or any .env file. " +
  "Finish with the final report described in common.md."

$codexExe = Join-Path (Get-AppxPackage -Name OpenAI.Codex).InstallLocation 'app\resources\codex.exe'
if (-not (Test-Path $codexExe)) { throw "codex.exe not found at $codexExe" }
Set-Alias codex $codexExe

Write-Host "Starting $Lane on $($route.model) ($($route.effort)) in $dir" -ForegroundColor Cyan
codex exec -m $route.model -c "model_reasoning_effort=`"$($route.effort)`"" --sandbox danger-full-access `
  -C $dir -o "$lanes\out-$Lane.md" $prompt 2> "$lanes\err-$Lane.log"
Write-Host "$Lane finished (exit $LASTEXITCODE). Report: $lanes\out-$Lane.md" -ForegroundColor Green
