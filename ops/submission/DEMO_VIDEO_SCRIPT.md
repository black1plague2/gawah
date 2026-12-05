# Gawah demo video script (target about 100 seconds)

Hack2skill asks for 1-2 minutes. The script targets about 100 s. See [VIDEO_PICK.md](VIDEO_PICK.md): classic is the main visual cut (109.36 s), story the backup (92.92 s). All six v3-final cuts have no audio stream; add and check narration before uploading. Garv speaks Hindi (voice-over or on camera).

Plan: B1 problem 8 s + B2 voice save 22 s + B3 dial mismatch 18 s + B4 downtime 12 s + B4b review and Ask Gawah 20 s + B5 tamper 10 s + B7 architecture and close 10 s = 100 s.

Not in the cut (optional extras): **Show dial** (about 10 s) and beat 6, the noise chart. If you add them, the video passes 2 minutes, so cut something else.

## Recommended cut (~90 s, side by side)

Use the split view on `/demo`: operator phone on the left, dashboard on the right. Hindi lines are shown with an English caption. The beats below summarise the full plan further down.

| Time | Screen | Hindi (spoken or on screen) | English caption |
|---|---|---|---|
| 0:00–0:07 | Paper register problem, full screen | "Factory mein register bharte hain, par us par koi bharosa nahi karta." | Paper register. Nobody trusts it. |
| 0:07–0:27 | Operator on `/demo`, Oven Line. Hold **बोलने के लिए दबाएँ**, read-back, tap **हाँ ✓**, then point at the sealed row on the dashboard | "Batch chaudah, oven do, ek sau assi degree, teen reject." Read-back: "बैच 14, ओवन 2, 180 डिग्री, 3 रिजेक्ट। सही है?" Tap: "Haan." | Batch 14, oven 2, 180 degrees, 3 rejects. Read back, then yes. Saved only after haan. Sealed row on the dashboard. |
| 0:27–0:45 | Dial photo `d10.jpg` attached, spoken 210. Cut the dial wait; show the result only | "Batch pachchis, oven do, do sau das degree, do reject." Screen warning: "Dial ... dikha raha hai, aapne 210 bola" | Spoken 210. Dial shows 180. Sent to Needs review. |
| 0:45–1:00 | Dashboard, Needs review. Supervisor chooses the dial reading and saves | None (on-screen only) | Supervisor accepts the dial reading. The decision is sealed. |
| 1:00–1:12 | Register on `/audit`, then the tamper test on a local server (see Beat 5) | "Ab main database mein ek number badalta hoon." | Chain intact. One row edited behind the app. Chain broken at row ___. |
| 1:12–1:22 | Ask Gawah, or the **Write shift handover** button. Cut on the answer | Question: "Why were rejects higher today than yesterday?" | Every number comes from the records, not from the model. Or: five lines, every number checked against the records. |
| 1:22–1:30 | Roles line, then the closing frame | "Peeche Gemini Live hai, ADK ke saath, Cloud Run par, Vertex AI se. Dial Gemini Flash vision padhta hai. Bolo. Dikhao. Gawah hai." | Gemini Live with ADK on Cloud Run, through Vertex AI. Gemini Flash reads the dial. Say it. Show it. It's witnessed. |

## Before recording

- [ ] Open the live URL `https://gawah-508139759160.asia-south1.run.app/demo` about 2 minutes early. The first request after idle is a cold start.
- [ ] Run `python ops/tools/demo_seed.py https://gawah-508139759160.asia-south1.run.app` first. The Cloud Run data resets when the service scales to zero, and this rebuilds a believable day (oven batches 1-8, moulding 31-33). For a Needs-review item add `--dial-mismatch <d10.jpg> --spoken 210`. Re-create a downtime entry (beat 4) before you film the dashboard.
- [ ] If Live fails, the app switches to browser speech and auto-opens the Samples dialog. That take is not the real path. Retake.
- [ ] **हाँ ✓** (Haan) is disabled for up to 60 s while a dial check runs. Upload the photo before you speak, so the check runs while you talk.
- [ ] Check the language in Settings (Hindi).
- [ ] Dial photo `gawah-lanes\voice\dials\d10.jpg`: a clear dial, true reading 180 °C. Pair it with recording r14 (spoken 210). In the 5 Dec bench (22 real Gemini calls, local) this gave a mismatch 3/3, Gemini read 180 each time, median about 18 s. Do not use d03: it read 200 against a true 190, and came back unreadable once. d07 (thumb over the dial) is unreadable, which is correct.
- [ ] Ask Gawah handles one question at a time. A second question while one is running gets "busy".
- [ ] Allow the mic once in Chrome. Wear headphones so the laptop mic does not hear Gawah. Use hold-to-talk, not auto detect.
- [ ] Show dial does not work inside `/demo` (its iframe has no camera permission). Film it on `/operator`.
- [ ] Ask Gawah, the charts and the savings editor are hidden in the embedded dashboard in `/demo`. Film them on the standalone `/dashboard`.
- [ ] Beat 5 (tamper) needs a LOCAL server, because the Cloud Run database is inside the container, in `/tmp`. Start it with a `DATA_DIR` you control, log a few rows, and open `/dashboard` there.

## Tested lines and photos

Claude ran these inputs on Cloud Run on 4 Dec and they behaved as described.

| Beat | Station | Say | Recording |
|---|---|---|---|
| B2 voice save | Oven Line (default; Oven 1 and 2, limits 170-190 °C, rejects max 5) | "Batch chaudah, oven do, ek sau assi degree, teen reject." | r01, sample "Normal batch" |
| B3 dial mismatch | Oven Line | "Batch pachchis, oven do, do sau das degree, do reject." with dial photo `d10.jpg` | r14, spoken 210 |
| B4 downtime | Moulding Line: `/operator?station=moulding-line` (Machine 1-3, limits 200-240 °C, rejects max 10) | "Machine teen band, mould change, pachchis minute." | r23 |

Read-back for the oven line: **"बैच 14, ओवन 2, 180 डिग्री, 3 रिजेक्ट। सही है?"** It starts about 2-3 s after you release the mic.

---

## Beat 1. The problem (0:00-0:08, 8 s)

**Screen:** A photo or still of a messy paper register (full screen). Slow zoom on a smudged number.
**Caption:** "Paper register. Nobody trusts it."

**Say (Hindi):**
> Factory mein register bharte hain, par us par koi bharosa nahi karta. Number baad mein badal bhi diye jaate hain.

**English:** Factories fill registers, but nobody trusts them. Numbers can be changed later.

---

## Beat 2. Live Hindi log, read-back, "haan" (0:08-0:30, 22 s)

**Screen:** `/demo`, Oven Line. Operator phone on the left, dashboard on the right. Caption: "Gemini Live, native audio. Hold to talk."
**Click:**
1. Hold **बोलने के लिए दबाएँ** (Daba ke bolo) on the phone.
2. Speak the line below, release.
3. Wait for the spoken read-back.
4. Tap **हाँ ✓** (Haan), or hold **बोलने के लिए दबाएँ** and say "haan".
5. The saved row appears on the dashboard. Point the cursor at it.

**Say (Hindi), turn 1:**
> Batch chaudah, oven do, ek sau assi degree, teen reject.

**English:** Batch 14, oven 2, 180 degrees, 3 rejects.

**Gawah answers (spoken):** "बैच 14, ओवन 2, 180 डिग्री, 3 रिजेक्ट। सही है?"

**Say, turn 2:**
> Haan.

**Captions, in order:**
- "Worker speaks. No typing."
- "Read-back from the rule parser, not from memory."
- "Saved only after haan."
- "Row appears on the owner's dashboard."

---

## Beat 3. Dial photo mismatch, needs review (0:30-0:48, 18 s)

**Screen:** Same split view. Caption: "Witness check: the camera does not agree."

The dial check takes 9-55 s. **Do not film it as one continuous take.** Either prepare the row ahead and film only the result, or hard-cut over the wait.

**Click:**
1. Tap **Dial photo** and pick `d10.jpg` first.
2. Hold the mic and say: "Batch pachchis, oven do, do sau das degree, do reject" (spoken 210). For a match instead, use `d10.jpg` with the beat 2 line (r01, spoken 180); that matched 3/3, median about 19 s.
3. When the dial check is done, tap **हाँ ✓** (Haan).
4. The row saves marked **Needs review**. The warning is shown on screen in Hindi: "Dial ... dikha raha hai, aapne 210 bola". It is not spoken in Live mode.
5. On the dashboard, open the row in Needs review. Show the spoken value, the dial reading and the photo side by side.

**Say, to the viewer, over the queue screen:**
> Dial 180 dikha raha hai, worker ne do sau das bola. Gawah ne row supervisor ke review mein bhej di. Insaan faisla karta hai.

**English:** The dial shows 180, the worker said 210. Both flags show: 210 is over the 190 limit, and the dial disagrees. Gawah sent the row to the supervisor. A human decides.

**Captions:**
- "Spoken 210. Dial shows 180."
- "Flagged twice: over the limit, and the dial disagrees."
- "Flagged on screen. Sent to supervisor."
- "Human hand-off."

---

## Beat 4. Downtime by voice (0:48-1:00, 12 s)

**Screen:** Phone only, on the Moulding Line: `/operator?station=moulding-line`. Caption: "Downtime by voice."
**Click:**
1. Hold **बोलने के लिए दबाएँ** (Daba ke bolo), say the line below, release.
2. Say or tap "haan" if asked.
3. Show the saved downtime entry.

**Say (Hindi):**
> Machine teen band, mould change, pachchis minute.

**English:** Machine 3 stopped, mould change, 25 minutes.

**Captions:** "Downtime logged: Machine 3, mould change, 25 min."

---

## Beat 4b. Review and Ask Gawah (1:00-1:20, 20 s)

**Screen:** The standalone `/dashboard` (Ask Gawah is hidden in the `/demo` embed). Cut on the answer; do not wait for the full reply.
**Click:**
1. In **Needs review**, open the beat 3 row. Choose **Use dial ... °C**, type the reviewer name "Supervisor", and save.
   - The chip says "Reviewed", the needs-review tile drops, and the chain chip stays green.
   - Say: "The supervisor's decision is sealed too. The original record never changes."
2. In **Ask Gawah**, type *"Why were rejects higher today than yesterday?"*. The 5 Dec official smoke answer took 12.73 s; earlier runs took about 3-14 s. Cut on the answer.
   - Say: "Every number comes from the records, not from the model."

---

## Beat 5. Tamper test on a local server (1:20-1:30, 10 s)

**Screen:** Local `/dashboard`, chain chip. Caption: "Tamper test."
**Click:**
1. Show the green chip: "Chain intact · N records".
2. In a terminal (pre-opened, command already typed), run this with the project venv python. Replace `<DATA_DIR>` with the folder you started the local server with:

```
python -c "import sqlite3; c=sqlite3.connect(r'<DATA_DIR>\bolo.db'); c.execute('UPDATE rows SET temperature_c=175 WHERE id=(SELECT max(id) FROM rows)'); c.commit()"
```

3. Back on the dashboard, allow the next chain poll (about 10 s on the release 2 service); reload if needed. The chip turns red by itself: "Chain broken at row <id>". There is no Verify button. (The `/audit` page shows "Chain verified · N observations · no breaks" and needs a reload.)

**Say (Hindi):**
> Ab main database mein ek number badalta hoon. Seal apne aap toot gayi, aur pata chal gaya kaun si row badli.

**English:** Now I change one number in the database. The seal broke by itself, and it shows which row changed.

**Captions:** "Chain intact." then "One row edited behind the app." then "Chain broken at row ___."

Restore the database after recording, or use a throwaway DATA_DIR.

---

## Beat 7. Architecture and tagline (1:30-1:40, 10 s)

**Screen:** Architecture slide (the Mermaid diagram from SUBMISSION_TEXT.md, exported as an image), then the Gawah logo with the tagline.
**Caption:** "Gemini Live via ADK on Cloud Run. Vertex AI. Gemini Flash vision."

**Say (Hindi):**
> Peeche Gemini Live hai, ADK ke saath, Cloud Run par, Vertex AI se. Dial Gemini Flash vision padhta hai. Bolo. Dikhao. Gawah hai.

**English:** Behind it is Gemini Live with ADK, on Cloud Run, through Vertex AI. Gemini Flash vision reads the dial. Say it. Show it. It's witnessed.

**Final frame (2 s):** "Gawah" + "Bolo. Dikhao. Gawah hai." + `https://gawah-508139759160.asia-south1.run.app/demo`.

---

## Optional extras (not in the 100 s cut)

**Show dial (about 10 s), on `/operator` only:**
- Tap **Show dial** to open the camera view.
- Say: "Gawah uses the camera only to help me frame the dial. It never reads the number out; the sealed check is the photo."

**Noise chart (beat 6, about 10 s):**
- Screen: `docs/img/noise_accuracy.png`, then a 3 s clip of a real recording beside the mixer grinder.
- Caption: "Real recordings next to a running mixer: 11 of 12 records right (final Live bench)."
- Say only numbers that are in `docs/measurements.md`. If the 0 dB result is weak, say so.

---

## Fallback plan if live audio misbehaves while recording

Record each beat as a separate take. Stitch in any editor. Never try to do all 100 s in one go.

| What goes wrong | What to do |
|---|---|
| Gemini Live does not answer or the WebSocket drops | Stop the take. Reload `/operator`. The held photo survives a reconnect. If it fails twice, use "Try a sample", and say in the voice-over that this is the fallback path. |
| Bad speech recognition on one word | Retake with a short, slow sentence. Keep push-to-talk held half a second before speaking. |
| Read-back is slow or the voice sounds odd | Cut the dead air in the edit. Do not speed up the audio. |
| Room noise or mic hiss | Record the voice-over separately and play the real Gawah audio underneath at low level. |
| Dial check is slow | You can save without waiting; "Dial check is slow" appears after 60 s. Start the photo before speaking and hard-cut the wait. |
| d10 reads as a match | Retake from a slightly different angle. If it still matches, show the "unreadable" path instead (it also goes to Needs review) and change the caption to "Unreadable dial. Sent to supervisor." |
| Cloud Run cold start | Open `/demo` 2 minutes before. Data from earlier takes may be gone after a scale-down. |
| Tamper command fails | Use a prepared local copy of the database with a row already edited, and show the chip going red on that. Say so. |
| Everything live is broken | Use a previous good rehearsal recording as the safety net. Say "recorded session" in the submission text if you use it. |

Rehearsal rule: do 3 full dry runs the day before. Keep the best one as the safety recording.
