# One-shot: start it now, walk away. It waits for the Codex reset, then launches the lanes in order.
#   & "C:\Users\GARV BANSAL\Documents\gawah-lanes\go-846.ps1"
# 1) waits until 20:47
# 2) resumes L1 + L3 and starts PARSERFIX (3 Codex sessions)
# 3) when both L1 and L3 have written their final reports, resumes L2 + L5
$lanes = 'C:\Users\GARV BANSAL\Documents\gawah-lanes'

$start = (Get-Date).Date.AddHours(20).AddMinutes(47)
if ((Get-Date) -lt $start) {
  Write-Host "Waiting until $($start.ToString('HH:mm')) for the Codex reset. Leave this window open." -ForegroundColor Cyan
  while ((Get-Date) -lt $start) { Start-Sleep -Seconds 30 }
}

Write-Host "$(Get-Date -Format HH:mm) Resuming L1 and L3" -ForegroundColor Green
& "$lanes\resume-wave1.ps1" L1,L3

Start-Sleep -Seconds 20
Write-Host "$(Get-Date -Format HH:mm) Starting PARSERFIX" -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit -ExecutionPolicy Bypass -File `"$lanes\run-lane.ps1`" PARSERFIX"

Write-Host "Waiting for L1 and L3 to finish before starting L2 and L5..." -ForegroundColor Cyan
function Test-Done($lane) { $f = "$lanes\out-$lane.md"; (Test-Path $f) -and ((Get-Item $f).Length -gt 0) }
while (-not ((Test-Done 'L1') -and (Test-Done 'L3'))) { Start-Sleep -Seconds 60 }

Write-Host "$(Get-Date -Format HH:mm) L1 and L3 done. Resuming L2 and L5" -ForegroundColor Green
& "$lanes\resume-wave1.ps1" L2,L5
"go-846 finished launching $(Get-Date -Format s)" | Out-File "$lanes\go-846.done" -Encoding utf8
Write-Host "All lanes launched. You can close this window." -ForegroundColor Green
