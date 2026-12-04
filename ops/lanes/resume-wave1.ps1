# Resume the four wave-1 lanes where they stopped (Codex usage ran out at 16:32).
# Run after your Codex usage is back:
#   & "C:\Users\GARV BANSAL\Documents\gawah-lanes\resume-wave1.ps1"            (L1 + L3)
#   & "C:\Users\GARV BANSAL\Documents\gawah-lanes\resume-wave1.ps1" L2,L5      (after those finish)
param([string[]]$Which = @('L1','L3'))
$lanes ='C:\Users\GARV BANSAL\Documents\gawah-lanes'
$codex = Join-Path (Get-AppxPackage -Name OpenAI.Codex).InstallLocation 'app\resources\codex.exe'

$sessions = @{
  L1 = '01a240b3-510a-7510-ad26-64a0ee694312'
  L2 = '01a240b3-9e39-7cd2-806c-8ba1ba3b1e53'
  L3 = '01a240b3-ecd5-72d1-a31f-d742c89c2f87'
  L5 = '01a240b4-3b3b-7ad1-a212-4b596f192eb2'
}
$extra = @{
  L1 = ' NEW FACTS from a live probe (read C:/Users/GARV BANSAL/Documents/gawah-lanes/probe/RESULTS.md, it has working connect code and installed-source line refs): Live works only at location us-central1 (global gives 1008 not found); gemini-4-live is not available; use gemini-3.8-live, fallback gemini-live-2.5-flash-native-audio. Add env GAWAH_LIVE_LOCATION (default us-central1) used only by the live client; vision stays on GOOGLE_CLOUD_LOCATION=global. ADK run_live works but needs session_service.create_session first. RISK: after a tool call the model ended the turn and spoke nothing, even after the tool response. So the read-back must not depend on the model speaking after a tool: after propose_record returns, the server must send the say text to the client as a draft message (UI shows it with Haan/Nahi buttons), AND push a follow-up text turn into the live queue instructing the model to say exactly that text; test both. Spoken read-back is best effort, the on-screen read-back plus spoken haan or a Haan tap is the guaranteed path. Try tool behavior NON_BLOCKING with scheduling WHEN_IDLE if the installed source supports it, and report what worked.'
  L2 = ' NEW FACT from a real-photo test (read C:/Users/GARV BANSAL/Documents/gawah-lanes/bench-early/REPORT.md and hinted_trial.txt): with a generic prompt gemini-3.8-flash called a clear 180 C dial unreadable; adding the dial layout fixed it (6/6 within 10 C, covered photo still unreadable). So the witness prompt must include a per-station dial description. Add an optional dial_hint string per station in server/domain/stations.json (oven-line: rotating drum seen through a window, labels every 40 degrees 80 120 160 200 with a dot halfway between labels, fixed triangle marker below the window shows the setting; read the value above the marker and interpolate; a dot counts as its value; only unreadable if marker or numbers are hidden) and pass it into the prompt; give moulding-line a generic gauge hint. Keep mismatch and unreadable going to needs_review. Add a mocked unit test that the hint reaches the prompt. Note it in HANDOFF.'
  L3 = ' Answer to your question: yes, update only those seal-null assertions in tests/test_foundation.py and mount your three routers in server/main.py. Note both in HANDOFF.'
}

foreach ($lane in $Which) {
  $dir = "C:\Users\GARV BANSAL\Documents\gawah-wt\$($lane.ToLower())"
  $msg = "Your usage limit has reset. Continue the $lane brief exactly where you stopped: check git status in $dir first, keep your uncommitted work, finish the remaining items, run the full suite, commit on your branch, and give the final report from common.md." + $extra[$lane]
  # Write a tiny per-lane script so quoting stays simple.
  $s = "$lanes\resume-$lane.ps1"
  @"
Set-Location '$dir'
& '$codex' exec --sandbox danger-full-access -o '$lanes\out-$lane.md' resume $($sessions[$lane]) '$($msg -replace "'","''")' 2> '$lanes\err-$lane-resume.log'
Write-Host '$lane finished (exit ' `$LASTEXITCODE ')' -ForegroundColor Green
"@ | Out-File $s -Encoding utf8
  Start-Process powershell -ArgumentList "-NoExit -ExecutionPolicy Bypass -File `"$s`""
  Write-Host "Resumed $lane" -ForegroundColor Green
  Start-Sleep -Seconds 10
}
