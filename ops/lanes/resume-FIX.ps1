# Resume the FIX lane where Codex stopped (usage limit at 22:09).
$lanes = 'C:\Users\GARV BANSAL\Documents\gawah-lanes'
$dir = 'C:\Users\GARV BANSAL\Documents\gawah-wt\fix'
$codex = Join-Path (Get-AppxPackage -Name OpenAI.Codex).InstallLocation 'app\resources\codex.exe'
$msg = 'Your usage limit has reset. Continue the FIX brief (C:\Users\GARV BANSAL\Documents\gawah-lanes\FIX.md) exactly where you stopped: check git status in ' + $dir + ' first, keep your uncommitted work (live.js, station.js, witness.js, test_live_browser.py, test_fix_witness_browser.py), finish items 1-5, run the full suite, commit on gawah/fix, and give the final report from common.md.'
Set-Location $dir
& $codex exec --sandbox danger-full-access -o "$lanes\out-FIX.md" resume 01a241e8-edb9-7032-9318-abee668238ca $msg 2> "$lanes\err-FIX-resume.log"
Write-Host "FIX finished (exit $LASTEXITCODE). Report: $lanes\out-FIX.md" -ForegroundColor Green
