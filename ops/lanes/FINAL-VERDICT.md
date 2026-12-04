# FINAL verdict: staging gate

**Status: GREEN.** Claude ran all 8 items against the real staging service on 4 Dec, about 23:30 to 23:59 IST. The submission build is `gawah/next` f2d1aeb, which adds one CSS fix found in item 6.

| # | Item | Result | Evidence |
|---|---|---|---|
| 1 | Live voice save (Haan) | PASS | r01.wav saved row 6 with a seal_hash; first audio back in 2.4 s |
| 1b | Nahi does not save | PASS | `--no` run: no `saved` event |
| 2 | Dial photo mismatch | PASS | d03 witness in 25 s; row 7: needs_review true, witness_status mismatch, photo_sha256 70d56fff… |
| 3 | Late photo refused | PASS | tools\late_photo_check.py: the upload started before the Haan save of row 8; attaching it afterwards returned `invalid_witness` (non-fatal) |
| 4 | Review | PASS | `POST /api/rows/7/review` accept_dial by "Final Check" returned review id 1 (temperature 200); seal verify ok, 8 checked |
| 5 | Ask Gawah | PASS | needs review: 0 (7.9 s); rejects by machine: 19 = Oven 2 13 + Oven 1 6 (14.1 s), which matches /api/rows exactly; why higher: compare_periods (2.6 s) |
| 6 | Pages render, 375×812 and 1440×900 | PASS after fix | All 5 pages at both sizes: one h1, no nested scroll areas, no page errors; demo is exactly 900 px tall at 1440 (no page scroll) and 812 at 375. Bug: on the operator page at 375 px, three action buttons (with Show dial) did not wrap, giving 13 px of sideways overflow. Fixed in f2d1aeb (`.task-actions` flex-wrap) and checked at 375, 320 and 1440 by injecting the rule on staging. Show dial is visible with Live. The staging service does not have f2d1aeb yet; release-2 will |
| 7 | Video guidance | PASS | 5 frames of d03 at 768 px / q80 accepted, then r01. Live said only the read-back "बैच 14, ओवन 2, 180 डिग्री, 3 रिजेक्ट। सही है?", with no dial reading and no match claim. Note: the raw 197 KB d03.jpg is refused as invalid_frame (over the 150 KB cap), which is correct; the browser sends 768 px frames. Script: tools\video_check.py |
| 8 | Official untouched | PASS | official /api/config has no `video` key; Live save on official saved row 6 |

Since item 7 passed, release-2 may turn on `GAWAH_LIVE_VIDEO=1` in deploy.ps1 (FINAL.md Part C).
