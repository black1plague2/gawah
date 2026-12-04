# Wave 1: start L1, L2, L3 and L5 in parallel windows (L0 must already be done).
# Run in any PowerShell window:
#   & "C:\Users\GARV BANSAL\Documents\gawah-lanes\wave1.ps1"
$lanes = 'C:\Users\GARV BANSAL\Documents\gawah-lanes'
$repo  = 'C:\Users\GARV BANSAL\Documents\bolo-gemini'

if (-not (git -C $repo branch --list 'gawah/l0')) {
  Write-Host "Branch gawah/l0 does not exist yet. Run L0 first." -ForegroundColor Red
  exit 1
}

$marker = "$lanes\l0fix.done"
if (-not (Test-Path $marker)) {
  Write-Host "Running the L0 audit fixes first (blocking, about 15-30 min)..." -ForegroundColor Cyan
  & "$lanes\run-lane.ps1" L0FIX
  $dirty = git -C $repo status --porcelain --untracked-files=no
  if ($dirty) { Write-Host "L0FIX left uncommitted changes. Stopping. Read $lanes\out-L0FIX.md" -ForegroundColor Red; exit 1 }
  "done $(Get-Date -Format s)" | Out-File $marker -Encoding utf8
}

foreach ($lane in 'L1','L2','L3','L5') {
  # One quoted string: Start-Process does not quote array items, and the path has a space.
  $argLine = "-NoExit -ExecutionPolicy Bypass -File `"$lanes\run-lane.ps1`" $lane"
  Start-Process powershell -ArgumentList $argLine
  Write-Host "Started $lane" -ForegroundColor Green
  Start-Sleep -Seconds 20   # stagger so the worktree adds don't collide
}
"wave1 started $(Get-Date -Format s)" | Out-File "$lanes\wave1.started" -Encoding utf8
Write-Host "Wave 1 launched. Each lane writes $lanes\out-L<n>.md when done." -ForegroundColor Green
