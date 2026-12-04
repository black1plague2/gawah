# UI/UX audit of release 2 (5 Dec 2026, ~03:00 IST)

These sources were merged into one list:
- Claude (Opus) walked the live official service in the browser at 1440 px and 375 px.
- Two read-only Sonnet audits covered navigation and information architecture, and accessibility (WCAG 2.2 AA, computed from `tokens.css` and the JS).

Nothing here is built yet. **Bundle A** is the proposed pre-submission set: low risk, and no change to the Live audio engine, the server or the seal. Bundle B needs Garv's go-ahead. Bundle C waits until after submission.

Effort: **Q** = under 15 minutes, **M** = medium.

## What already works (keep it)

- **Contrast:** all text pairs pass AA (ink-3 on paper 5.54, danger 5.69, seal 6.26).
- **Touch targets:** all pass. The mic is 112 px, Haan/Nahi 76 px, the top buttons 44 px.
- **Keyboard and dialogs:**
  - Space/Enter hold works on the mic.
  - Native `<dialog>`: the focus trap, Escape and focus return all work.
  - Global 3 px focus ring.
- **Reduced motion** is respected.
- **Colour is never the only signal:** flags carry ▲ and text, and Haan is dark while Nahi is light.

## Bundle A: ship before submission (all Q, front end only)

| # | Problem | Where | Fix |
|---|---|---|---|
| A1 | **The tour breaks at step 5.** It sends you to `/dashboard?tour=1`, but the dashboard never loads the tour script, so steps 6–7 never show. | `web/dashboard.html` (loader exists only at `operator.html:94`) | Add the same one-line loader before `</body>`. |
| A2 | Tour CSS uses tokens that don't exist (`--fs-body`, `--fs-note`, `--red-pen-ink`, `--yellow`, `--radius`), so the tour highlight loses its style. | `web/shared/tour.css` | Map to `--t-body`, `--t-sm`, `--danger-ink`, `--voice` and `--voice-tint`. |
| A3 | The tour is an orphan: no link anywhere. | `home.html` (CTA area), `demo.html` | Add a secondary CTA, "Take the 60-second tour" → `/tour`. |
| A4 | `/demo`, the submission URL, is a dead end. Its embedded dashboard hides Ask Gawah, charts, savings detail and the seal chip. | `demo.html:30-52` | Add a small link row: Guided tour · Owner dashboard (Ask Gawah) · Sealed register · What is measured. |
| A5 | The operator page has no way to the dashboard until after a save. | `operator.html:72` (`#dash-link` hidden) | Show "Owner dashboard →" from the start. |
| A6 | The home hero mock shows "बैच 2041, मशीन 3, तापमान 212" on the Oven Line, which has no Machine 3 and a 190 °C limit. It contradicts the product. | `home.html` mock | Use the real read-back: "बैच 14, ओवन 2, 180 डिग्री, 3 रिजेक्ट। सही है?" |
| A7 | If Live fails, the samples dialog auto-opens with no explanation, which looks like a crash. | `station.js:159-167`, `operator.html` samples dialog | Add a one-line explanation at the top of the dialog when it opened from a failure: "Voice abhi nahi chal raha. Sample chuniye ya type kijiye." |
| A8 | Hindi text has no `lang="hi"`, so screen readers and TTS mispronounce it. | `station.js` `writeWords`/`showReply`/`say`/`renderMic`; Devanagari `h2`s in `operator.html` | Set `el.lang = lang.code`, and `lang="hi"` on the headings. |
| A9 | The transcript live region speaks word by word while it types. | `operator.html:46`, `station.js:401-424` | `aria-live="off"` while typing, then announce the final text in a hidden `role="status"`. |
| A10 | Mic states (listening, thinking, saved) are visual only. "Saved" disappears after 2.5 s. | `station.js:18,566` | Add one hidden `role="status"` set on each state change, plus a persistent "Last saved: batch N, hh:mm" line. |
| A11 | The disabled-mic note ("Use a sample or type below") is faded to 2.55:1 contrast, and it is the only instruction. | `station.css:15` | Keep `.mic-note` out of the opacity rule; use `color: var(--ink-2)`. |
| A12 | Empty and wait states use engineer language ("No observations today"). The Ask Gawah wait has no visible text. | `dashboard.js:116`, `dashboard.html:15` | Use "No downtime logged yet. Say 'Machine band' on the operator screen." and "Asking Gawah, up to 15 s…". |
| A13 | Naming drift: Register vs Audit vs "Production record". | `audit.html:6` | Title "Gawah · Register", and add a favicon. |
| A14 | Small accessibility gaps. | `audit.html:56`, all pages, `station.css:29` | The stamp `span` gets `role="img"`. Add a skip link to `#main`. "Chain broken" uses `role="alert"`. Use `.value{white-space:nowrap;font-size:clamp(36px,12vw,56px)}` for 320 px. |

**Risk:** HTML, CSS and small JS text and attribute changes only.
- Before merging, re-run the browser test files (`test_live_browser`, `test_camera_browser`, `test_site`) and the full suite.
- Then do a visual pass at 375 and 1440 on staging.
- Update the demo script if any visible label changes. A6 and A7 don't change labels the script uses.

## Bundle B: worth doing, needs Garv's go-ahead (M)

| # | Problem | Fix | Why it's held |
|---|---|---|---|
| B1 | Dashboard tiles and charts count the Oven Line only, but the records table shows both stations. The register is Oven Line only, with Oven limits. | Label the tiles "Oven Line today" (Q). A full station select on dashboard and audit is M. | A station select touches the stats and pareto query paths. |
| B2 | Labels: "Machine band", and "Dial photo" vs "Show dial" (they look like the same thing). | "Machine band (downtime)", "Dial photo (checked)", "Camera help". | Changes labels the demo script and docs quote. |
| B3 | Low-literacy workers get Roman Hindi and English labels ("Daba ke bolo", "Haan", "Nahi"). | Lead with Devanagari plus an icon ("बोलने के लिए दबाएँ", "हाँ ✓", "नहीं ✗"), with Roman as a small second line. | Changes the look of the hero screen in the video; re-record risk. |
| B4 | On a phone, `/operator` puts "Try a sample" and "Type instead" below the fold. A judge without a mic sees no fallback. | Move a compact "No mic? Try a sample" link under the mic. | Layout change on the main screen. |
| B5 | `/demo` embed hides the seal chip. | Show only `#seal-chip` in embed mode. | Small, but it is the shot used in the video. |

## Bundle C: after submission

- **Tap-to-toggle latch on the mic** (WCAG 2.5.1, gloved or motor-impaired users, screen-reader clicks). It is the most important accessibility gap, but it changes the Live push-to-talk engine (`station.js:727-785`), which the staging gate tested. Do it after submission.
- **Deep links:** `?date=` on the dashboard, `#row-N` anchors, "Record N" in sealed reviews linking to the register row.
- **Persist the chosen station** (`bolo.station`), plus a station chip in the operator header.
- **A "Correct last record" action** after save.
- **Terminology pass across all pages:** record / batch / needs review / sealed. Add a README glossary line.
- **Animation:** iart-ai/web-animation-skills (MIT, v0.1.0). Only `accessible-animation` and `60fps-animation` fit this no-build app. Not before submission.
