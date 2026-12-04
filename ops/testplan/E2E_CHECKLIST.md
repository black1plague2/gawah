# Gawah end-to-end checklist (manual, browser)

Run against two targets: **LOCAL** (merged build, dev server) and **CLOUD** `https://gawah-508139759160.asia-south1.run.app`. Mark each item per target: `L [ ]` `C [ ]`. Items marked LOCAL ONLY are not run on Cloud.

Before starting: open DevTools console (keep it open for item 19), allow microphone, use Chrome. Voice lines come from `voice/RECORDING_SCRIPT.md` (typed equivalents are fine when no mic is available). Stations: oven-line (Oven 1-2, 170-190 C, rejects up to 5), moulding-line (Machine 1-3, 200-240 C, rejects up to 10).

Record result as PASS / FAIL plus a one-line note and screenshot name.

---

## 1. Operator live voice flow
Steps: open operator page, pick oven-line, press and hold mic, say "Batch chaudah, oven do, ek sau assi degree, teen reject", release.
Expected: Gemini Live reads back "Batch 14, Oven 2, 180 degree, 3 reject. Sahi hai?"; card shows batch 14 / Oven 2 / 180 / 3 with no limit flag; mic state shows listening then speaking. Say "haan": "Save ho gaya", record appears in the register and dashboard.
L [ ]  C [ ]

## 2. Nahi flow
Steps: say "Batch pandrah, oven ek, ek sau pachattar degree, do reject"; at read-back say "nahi".
Expected: nothing saved; app asks which field is wrong or asks to repeat; saying the corrected line then "haan" saves exactly one record (no duplicate of the rejected one). Also try "nahi galat hai".
L [ ]  C [ ]

## 3. Missing-field follow-up
Steps: say "Batch solah, oven do, chaar reject" (no temperature).
Expected: app asks "Temperature kitna tha?"; answer "ek sau pachattar"; read-back then includes 175. Repeat with a missing reject count (moulding-line: "Batch baarah, machine teen, do sau bees degree") and missing batch number; each asks only for the missing field.
L [ ]  C [ ]

## 4. Out-of-limit flag
Steps: oven-line "Batch pachchis, oven do, do sau das degree, do reject"; moulding-line "Batch atharah, machine do, do sau tees degree, pandrah reject".
Expected: record still saves after "haan", shows a visible out-of-limit flag (temperature high / rejects high), owner/dashboard shows it flagged. Edge values (oven 170 and 190, rejects 5; machine 240, rejects 10) must NOT flag.
L [ ]  C [ ]

## 5. Typed fallback
Steps: deny mic permission (or use the typed input box); type "batch 21, machine 3, 220 degree, 4 reject" on moulding-line, then "haan".
Expected: same parse, read-back and save as voice; a clear message when mic is unavailable ("Is browser mein mic nahi chalta" or equivalent), no crash, typed path fully usable.
L [ ]  C [ ]

## 6. Gemini failure fallback
Steps: LOCAL ONLY: start with an invalid/blank Gemini key or block the Live websocket in DevTools (Network request blocking), then try the voice flow. CLOUD: block the websocket via DevTools request blocking.
Expected: friendly error state, no endless spinner, typed fallback still works and saves a record; recovery after un-blocking without full reload if designed so, else after reload.
L [ ]  C [ ]

## 7. Dial photo: match
Steps: on a batch, attach a clear photo (voice/dials/d01.jpg, true reading 180) while the spoken/typed temperature is 180.
Expected: reading extracted near 180, shown as matching, record not marked for review.
L [ ]  C [ ]

## 8. Dial photo: mismatch
Steps: attach the same photo but say/type temperature 175 (differs from dial).
Expected: mismatch is shown with both numbers (spoken vs dial), record marked **needs review**, visible on dashboard and register.
L [ ]  C [ ]

## 9. Dial photo: unreadable
Steps: attach the unreadable photo (dark/needle hidden, d06).
Expected: app does not invent a number; says it could not read the dial; record marked **needs review** (not silently accepted); spoken value is kept.
L [ ]  C [ ]

## 10. Downtime by voice and Pareto
Steps: say each: "Machine teen band, mould change, pachchis minute", "Machine ek band, bijli gayi, tees minute", "Machine do band, machine kharab, bees minute"; confirm with "haan". Optionally one oven-line line "Oven do band, maal nahi, paintalis minute".
Expected: each read back with machine, reason and minutes; saved; Pareto chart shows reasons sorted by total minutes with correct totals (mould change 25, power cut 30, breakdown 20 plus any earlier).
L [ ]  C [ ]

## 11. Savings card inputs
Steps: open savings card; change inputs (output value, baseline loss %, share avoided, downtime hours, operators, shifts, days, minutes saved).
Expected: defaults match the station (oven: 31,20,000 output, 1.8% loss, 25% avoided; moulding: 78,00,000, 5%, 20%); outputs recalculate on each change without a reload; figures in INR with Indian grouping; no NaN or negative; assumptions note is visible and says figures are editable estimates.
L [ ]  C [ ]

## 12. Seal verify OK
Steps: open seal/verify view after saving several records.
Expected: chain reports OK, record count matches the register.
L [ ]  C [ ]

## 13. Seal verify broken after DB edit (LOCAL ONLY)
Steps: stop the server, change one value in one stored record directly in the local DB (for example reject count), restart, run verify.
Expected: verify reports BROKEN and points at the edited record (and later ones in the chain); restoring the value returns OK. Do NOT do this on Cloud.
L [ ]  C [n/a]

## 14. Register print view
Steps: open the register, open print view (or Ctrl+P preview).
Expected: tidy A4 layout, headers repeat, nothing cut off, flags and needs-review visible in print, no app chrome/buttons, Devanagari renders.
L [ ]  C [ ]

## 15. Dashboard live updates
Steps: keep dashboard in one tab, save a record from the operator page in another tab.
Expected: new record, count, flag and Pareto update within a few seconds without manual refresh; connection loss shows a stale/offline indicator rather than wrong data.
L [ ]  C [ ]

## 16. Mobile 375 px layout
Steps: resize to 375 x 812 (or mobile preset) and walk operator, dashboard, register, savings.
Expected: no horizontal scroll, mic button reachable with a thumb, text at least 16 px for inputs, tap targets at least 44 px, tables scroll or stack legibly.
L [ ]  C [ ]

## 17. Reduced motion
Steps: enable prefers-reduced-motion (OS setting or DevTools Rendering emulation), reload, use operator and dashboard.
Expected: no large animations, pulses, or auto-moving charts; state changes still clear without motion.
L [ ]  C [ ]

## 18. Language and answer words
Steps: say short answers "haan", "nahi", "haan sahi hai", "nahi galat hai" at read-back; say a downtime line containing "nahi" ("Oven do band, maal nahi, paintalis minute").
Expected: yes/no read correctly; "maal nahi" is treated as the reason, not as a "no" answer.
L [ ]  C [ ]

## 19. Console errors
Steps: after all the above, review DevTools console and network tab.
Expected: no uncaught errors or red failed requests other than ones intentionally caused in items 6 and 13; no secrets or API keys visible in console, page source or network responses; no mixed-content warnings on Cloud.
L [ ]  C [ ]

---

Summary table (fill at end): total items 19, PASS count, FAIL count, blockers, screenshots folder.
