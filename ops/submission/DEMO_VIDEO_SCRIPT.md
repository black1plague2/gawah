# Gawah demo video script (target 105 seconds)

Screen recording of `/demo`: operator phone on the left, owner dashboard on the right. Garv speaks Hindi (voice-over or on camera). Hack2skill asks for 1-2 minutes, so we stay under 110 s.

Before you press record:
- Open `/demo` on the live Cloud Run URL. Seed data loaded, seal verify green, savings card showing inputs.
- Wear headphones so the laptop mic does not hear Gawah speaking. Use push-to-talk (hold button), not auto detect.
- Have the dial photo `dial_match.jpg` (reads 185) and `dial_mismatch.jpg` (reads 160) ready on the phone side. Replace the numbers below with what your photos actually show.
- Noise-bench chart tab open and filled from docs/measurements.md. Do not record this before the real numbers are in.
- Numbers in the Hindi lines below are examples. The read-back text is whatever the parser says. Write the real read-back in the [READBACK] slots after one dry run.

Total: 10 + 25 + 20 + 20 + 10 + 10 + 10 = 105 s.

## Release 2: use these tested lines and photos (overrides the examples below)

Claude ran these exact inputs on Cloud Run on 4 Dec, and they behaved as described. Use the **Oven Line** station.

**Beat 2 (save)**
- Say: *"Batch chaudah, oven do, ek sau assi degree, teen reject."* (This is also sample 1 under "Try a sample".)
- Gawah reads back: **"बैच 14, ओवन 2, 180 डिग्री, 3 रिजेक्ट। सही है?"**
- Tap Haan and it saves. The read-back starts about 2–3 s after you release the mic.

**Beat 3 (mismatch)**
- Use dial photo `gawah-lanes\voice\dials\d03.jpg` (the dial shows about 190–200 °C), and say the same 180 line.
- **Tap Dial photo and pick the file first, then speak.** The dial check takes 9–55 s, so it runs while you talk.
- The record saves marked **Needs review**, with the "Dial … dikha raha hai, aapne 180 bola" warning.

**Optional, about 10 s: Show dial**
- Tap **Show dial** to open the camera view.
- Say: "Gawah uses the camera only to help me frame the dial. It never reads the number out; the sealed check is the photo."

**New beat 4b (about 20 s, after beat 4): review and Ask Gawah**
1. On the dashboard, in **Needs review**, open the row. Choose **Use dial**, type the reviewer name "Supervisor", and save.
   - The chip says "Reviewed", the needs-review tile drops to 0, and **Chain intact** stays green.
   - Say: "The supervisor's decision is sealed too. The original record never changes."
2. In **Ask Gawah**, type *"Why were rejects higher today than yesterday?"*. The answer comes back in about 3–15 s, with figures that match the charts.
   - Say: "Every number comes from the records, not from the model."

**Timing**
- The 105 s cut can grow to about 2:30 with beat 4b and Show dial.
- Hack2skill asks for 1–2 minutes. If you need to cut, drop beat 6 (noise chart) and keep 4b.

**What can go wrong while recording**
- **Dial check is slow:** you can save without waiting; "Dial check is slow" appears after 60 s. Start the photo before speaking.
- **Live reconnects or goes silent:** reload `/operator`. The held photo survives a reconnect. As a fallback, use "Try a sample".
- **Mic permission prompt:** allow it once in Chrome before recording, and wear headphones.
- **Cold start:** the service scales to zero, so open `/demo` once about a minute before recording. Records you saved earlier may be gone after a scale-down.

---

## Beat 1. The problem (0:00-0:10, 10 s)

**Screen:** A photo or still of a messy paper register (full screen). Slow zoom on a smudged temperature number.
**Caption:** "Paper register. Nobody trusts it."
**Click:** nothing.

**Say (Hindi):**
> Factory mein register bharte hain, par us par koi bharosa nahi karta. Number likh diye jaate hain, baad mein badal bhi diye jaate hain.

**English:** Factories fill registers, but nobody trusts them. Numbers get written down and can be changed later.

---

## Beat 2. Live Hindi log with read-back and "haan" (0:10-0:35, 25 s)

**Screen:** Cut to `/demo`. Operator phone on the left, dashboard on the right. Caption bar: "Gemini Live, native audio. Hold to talk."
**Click:**
1. Hold the mic button on the phone.
2. Speak the line below, release.
3. Wait for the spoken read-back (the draft card appears on the phone).
4. Hold the mic, say "haan", release.
5. The saved row appears on the dashboard. Point the cursor at it.

**Say (Hindi), turn 1:**
> Machine teen, batch do sau chaudah, temperature ek sau pachasi degree, reject barah.

Roman: "Machine teen, batch do sau chaudah, temperature ek sau pachasi degree, reject barah."
**English:** Machine 3, batch 214, temperature 185 degrees, 12 rejects.

**Gawah answers (spoken, Hindi):** for the tested line in the Release 2 section: "बैच 14, ओवन 2, 180 डिग्री, 3 रिजेक्ट। सही है?"

**Say, turn 2:**
> Haan.

**English:** Yes.

**Captions, in order:**
- "Worker speaks. No typing." (at turn 1)
- "Read-back from the rule parser, not from memory." (during the answer)
- "Saved only after haan." (at turn 2)
- "Row appears on the owner's dashboard." (when the row lands)

**Optional 3 s interrupt shot** if timing allows: start speaking while Gawah is reading back so it stops. Caption: "Barge-in works." Cut if it runs long.

---

## Beat 3. Dial photo mismatch, spoken warning, needs review (0:35-0:55, 20 s)

**Screen:** Same split view. Caption: "Witness check: the camera does not agree."
**Click:**
1. On the phone, hold the mic and log a second record (line below).
2. After the read-back, tap "Attach dial photo" and pick `dial_mismatch.jpg` (dial shows 160, worker said 185).
3. Say "haan".
4. Gawah speaks the warning. Row shows a red "Needs review" badge.
5. On the dashboard, click the Needs review queue and open the row. Show spoken value, dial reading and the photo side by side.

**Say (Hindi), turn 1:**
> Machine teen, temperature ek sau pachasi degree, reject aath.

Roman: "Machine teen, temperature ek sau pachasi degree, reject aath."
**English:** Machine 3, temperature 185 degrees, 8 rejects.

**Gawah warns (spoken, Hindi):** [WARNING: copy exact text from dry run; it says the dial reads about 160 and the row goes to supervisor]

**Say, to the viewer, over the queue screen:**
> Dial ek sau saath dikha raha hai, worker ne pachasi bola. Gawah ne row supervisor ke review mein bhej di. Insaan faisla karta hai.

**English:** The dial shows 160, the worker said 185. Gawah sent the row to the supervisor for review. A human decides.

**Captions:**
- "Spoken 185. Dial shows 160." 
- "Flagged. Sent to supervisor." 
- "Human hand-off."

---

## Beat 4. Downtime by voice, Pareto, savings card (0:55-1:15, 20 s)

**Screen:** Phone, then dashboard. Caption: "Downtime by voice."
**Click:**
1. Hold the mic on the phone, say the downtime line, release, say "haan" if asked.
2. Switch focus to the dashboard. Show the downtime Pareto bar chart with the new bar.
3. Scroll to the savings card. Point at "Rs ___ / month". Click one input (for example scrap loss %) and change it to show the number moves.

**Say (Hindi):**
> Machine teen band, mould change, pachees minute.

Roman: "Machine teen band, mould change, pachees minute."
**English:** Machine 3 stopped, mould change, 25 minutes.

**Say, over the dashboard:**
> Reason ke hisaab se Pareto banta hai. Ye bachat ka andaaza hai, har number aap badal sakte hain.

**English:** A Pareto by reason builds up. This is the savings estimate, and every input can be changed.

**Captions:**
- "Downtime logged: Machine 3, mould change, 25 min."
- "Pareto by reason."
- "Savings card. Inputs are editable. Estimate, not a guarantee."

---

## Beat 5. Tamper test: seal verify breaks (1:15-1:25, 10 s)

**Screen:** Dashboard, seal panel. Caption: "Tamper test."
**Click:**
1. Click "Verify seal". Shows green "Seal intact".
2. Open the terminal tab (pre-opened, already typed) and run the one-line edit that changes a row's temperature in the database. Use the prepared command: `[TAMPER COMMAND: sqlite3 or psql one-liner, tested]`.
3. Back on the dashboard, click "Verify seal" again. It turns red and names the first broken row.

**Say (Hindi):**
> Ab main database mein ek number badalta hoon. Seal dobara check karo. Toot gayi, aur pata chal gaya kaun si row badli.

**English:** Now I change one number in the database. Check the seal again. It broke, and it shows which row was changed.

**Captions:**
- "Seal verified."
- "One row edited behind the app."
- "Seal broken at row ___."

Restore the database after recording, or use a throwaway copy of the DB for this shot.

---

## Beat 6. Noise test chart (1:25-1:35, 10 s)

**Screen:** Full-screen noise-bench chart (accuracy by noise level 20/10/5/0 dB), then a 3 s clip of the real factory-floor recording playing.
**Click:** nothing, or hover on the 0 dB point.
**Caption:** "Tested on noise: [ACCURACY AT 20/10/5/0 dB]. Recordings next to a running mixer: 11 of 12 records right (early test, 4 Dec, before integration)."

**Say (Hindi):**
> Hamne shor mein test kiya. Bees se zero decibel tak, har field ka score yahan hai. Jahan galat hai, wo bhi dikhaya hai.

**English:** We tested in noise. From 20 down to 0 dB, the score for each field is here. Where it gets things wrong, we show that too.

Only say a number out loud if it is in the chart. If the real numbers are weak, say that. Judges will trust the honest version.

---

## Beat 7. Architecture and tagline (1:35-1:45, 10 s)

**Screen:** Architecture slide (the Mermaid diagram from SUBMISSION_TEXT.md, exported as an image), then the Gawah logo with the tagline.
**Caption:** "Gemini Live via ADK on Cloud Run. Vertex AI. Gemini Flash vision."

**Say (Hindi):**
> Peeche Gemini Live hai, ADK ke saath, Cloud Run par, Vertex AI se. Dial Gemini Flash vision padhta hai. Bolo. Dikhao. Gawah hai.

Roman: "Peeche Gemini Live hai, ADK ke saath, Cloud Run par, Vertex AI se. Dial Gemini Flash vision padhta hai. Bolo. Dikhao. Gawah hai."
**English:** Behind it is Gemini Live with ADK, on Cloud Run, through Vertex AI. Gemini Flash vision reads the dial. Say it. Show it. It's witnessed.

**Final frame (2 s):** "Gawah" + "Bolo. Dikhao. Gawah hai." + live URL.

---

## Fallback plan if live audio misbehaves while recording

Decide before you start: record each beat as a separate take. Stitch in any editor. Never try to do all 105 s in one go.

| What goes wrong | What to do |
|---|---|
| Gemini Live does not answer or the WebSocket drops | Stop the take. Refresh `/demo`. Re-run. If it fails twice, switch the operator screen to typed mode (the typed fallback feeds the same parser) and type the same sentence. Say in the voice-over that this is the fallback path. |
| Bad speech recognition on one word | Re-record the take. Use the short, slow version of the sentence. Keep push-to-talk held a half-second before speaking. |
| Read-back is slow or the voice sounds odd | Cut the dead air in the edit. Do not speed up the audio. |
| Room noise or mic hiss | Record Garv's voice-over separately (clean mic) and play the real Gawah audio from the screen recording underneath at low level. |
| Mismatch photo is read wrong by Flash | Retake with a clearer dial photo. If still wrong, show the "unreadable" path instead: it also goes to Needs review, and the caption becomes "Unreadable dial. Sent to supervisor." |
| Cloud Run cold start or slow | Min-instances is 1 on demo day. Open `/demo` 2 minutes before to warm it. |
| Everything live is broken | Fall back to screen-recording a previous good session from a rehearsal. Keep one full good rehearsal recording as the safety net, labelled clearly. Say "recorded session" in the submission text if you use it. |
| Tamper command fails | Use a prepared copy of the DB with a row already edited, and show verify going red on that. Say so. |

Rehearsal rule: do 3 full dry runs on the day before. Keep the best one as the safety recording.
