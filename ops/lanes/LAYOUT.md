# LAYOUT lane: calmer structure, fewer scrolls, clear headers

Base: tag `gawah-release-1`. Worktree `Documents\gawah-wt\layout`, branch `gawah/layout`. The official deployed build must not change. If this lane is green and Claude's browser check passes, it becomes release-2.

Keep the approved v3 paper-and-ink look exactly: tokens, fonts, colours and components in `web/shared/`. This lane changes **structure only**: grouping, order, disclosure and spacing. It is not a new visual style. Use your design skills (impeccable `layout`, `adapt`, `polish`, or frontend-design) and verify by looking at rendered pages at 375×812, 1440×900 and 768×1024.

## Garv's complaint (verbatim intent)

"Too claustrophobic and a little confusing, with multiple scrollable containers in one page and too much scroll. Have buttons that open previews, keep content that isn't relevant upfront grouped away, and have proper headers and structure."

## What Claude measured (release-1, 4 Dec)

- **Operator** (`/operator`)
  - 1,686 px tall on a 900 px laptop screen; about 2 phone screens at 375.
  - 218 px of header comes before the mic: station name, operator, a "Gawah home" link, a station switch and four language buttons.
  - Empty placeholder regions render as blank ruled strips between the mic, transcript and fields.
  - The four value fields have underlines of different widths.
  - Tester tools (speech-engine select, the four sample buttons always open, typed input) sit inline under the main task.
  - At 1440 it is a narrow column with empty sides.
  - It has no shared site header, unlike the Dashboard and Register.
- **Dashboard** (`/dashboard`)
  - 1,949 px tall.
  - The savings card puts its assumptions form (3 inputs and an Update button) in the main view.
  - The live-feed table is 807 px tall, with inline row expanders (10 `details`).
  - The review queue is stretched to the feed's height.
  - The two charts (rejects by machine, downtime by reason) are at the very bottom, where nobody sees them.
- **Demo** (`/demo`): the main offender. The page scrolls, and inside it two iframes (operator, and a full dashboard squeezed to half width) each scroll on their own: three scroll areas on one screen.
- **Home** (897 px) and **Register** (1,236 px, a printable document) are acceptable; touch them only for header consistency.

## Rules for every page

1. **One scroll per page.** No nested scrolling regions, and no iframe that scrolls inside a scrolling page. Wide tables may scroll sideways on a phone only.
2. **Clear headings.** Each page has one h1. Each section has an h2 with the existing bilingual pair style (Devanagari plus a small English line), at the same size and spacing on every page.
3. **Primary content first, secondary on demand.** Anything not needed for the main task sits behind a clearly labelled button:
   - use `<details>`/`<summary>` for inline groups;
   - use a native `<dialog>` (a bottom sheet on a phone, a side drawer on a laptop) for previews and settings.
   - Buttons say what they open: "Try a sample", "Settings", "Edit assumptions", "View photo", "All records".
   - No new library; plain HTML, CSS and ES modules.
4. **No empty placeholders.** A region with no content is `hidden`, not an empty ruled strip.
5. **Spacing.** Use the existing spacing tokens: tight within a group, generous between groups. Fix the uneven field underlines.
6. **Keep every id and hook.** mic, yes, no, yesno, typed, engine, prompt, error, live-reply, dial-photo, dial-file, witness-message, downtime, samples, tester, the val-*/box-* ids, review, log, and every id the dashboard and audit JS or the tests use.
   - Do not edit `web/station/live.js`, `witness.js`, `pcm-worklet.js` or `speech.js`; do not edit `server/`.
   - Moving an element into a `<dialog>` or `<details>` is fine if its id stays and the JS still finds it.
   - `tests/test_site.py`, `test_smoke.py` and the browser tests must keep passing; update a test only when it pins old markup structure, and say which in your report.

## Page structure

**Operator, phone first (Operate mode; gloves, noise, sunlight).**
- **Header:** one compact bar with the station name (h1), the operator, and two buttons: language (shows the current one; opens a sheet with the 4 languages) and "Settings" (a sheet with the speech engine and station switch). Drop "Gawah home" from the operator's main view (keep it inside Settings).
- **Main, in this order:**
  1. the mic;
  2. the transcript ("Aapne kaha");
  3. the read-back prompt, with Haan / Nahi when present;
  4. the four value boxes as an even 2×2 grid on a phone (a row of 4 on a laptop);
  5. the actions row: "Machine band" and "Dial photo".
- The first screen at 375×812 must show the mic, the transcript and the value boxes without scrolling.
- **Below the main area:** "Try a sample" and "Type instead" as two clear buttons. The samples open in a sheet, closed by default (the `?tester=1` query can open it); "Type instead" expands the typed input inline.
- **Laptop:** the main column on the left (max about 560 px), with the samples and typed input in a right-hand panel; no empty sides.

**Dashboard, laptop first (Operate mode).**
1. **Header and KPI strip.** The page head, then one row of 4–5 tiles: estimated monthly savings (the big ₹ figure), batches today, temperature out of limit, rejects above limit, and needs review (count; clicking it scrolls to or opens the review panel).
2. **"Today" section:** the two charts side by side (rejects by machine, downtime by reason), moved up from the bottom.
3. **"Needs review" section:** a list of compact items. The photo is a thumbnail, and clicking it opens a `<dialog>` preview of the full photo with the dial reading and the spoken value. No height matching to other cards.
4. **"Records" section:**
   - The latest 10 rows, with a "Show all records" button that expands the list in place (still one page scroll).
   - Clicking a row opens a side drawer (`<dialog>`) with the full record: photo, transcript, seal hash and flags. This replaces the inline row expanders.
   - Keep the table's columns.
5. **Savings detail:** the A–D breakdown sits in a "How this is estimated" `<details>`. The assumptions form moves into an "Edit assumptions" dialog.
6. Keep the "Chain intact" badge, the Print register link and the CSV download in the header.
7. On a phone, the KPI tiles become a 2-column grid and the sections stack.

**Demo (`/demo`).** Remove the nested scrolling.
- Add a `?embed=1` mode to the operator and the dashboard. It hides the site header and footer and tightens spacing, so that:
  - the operator fits a 390×780 phone frame without scrolling (the samples sheet still opens);
  - the dashboard embed shows the KPI strip, the review list and the 5 latest records with no inner scroll.
- At 1440×900, the demo page itself fits in one screen with no page scroll: a short header (title plus a one-line instruction) and the two frames side by side.
- Below 900 px, keep the current "open each screen on its own" buttons.

**Home and Register.** Use the same site header as the dashboard (Operator, Dashboard, Register). No other changes except fixing anything the rules above flag.

## Done when

- Rendered checks at 375×812, 768×1024 and 1440×900 for all five pages:
  - no nested scroll regions (`scrollHeight > clientHeight` with overflow auto or scroll on any element);
  - no horizontal page overflow;
  - the operator's first screen holds the mic, transcript and boxes;
  - the demo has no page scroll at 1440×900.
- Every dialog and sheet opens and closes with the keyboard (Esc), traps focus, and returns focus to its button.
- The full suite is green: `.venv\Scripts\python -m pytest -q`.
- `node --check` passes on every changed JS file.
- Refreshed captures are in `docs/img/ui/`. If browser capture is blocked, say so; Claude will check in the browser.
- docs/design.md, WORK_LOG and HANDOFF are updated.
- Your report lists the changed tests and any hook that moved.

Out of scope: a new visual style, new colours or fonts, new features, the review actions or the Owner Analyst (other lanes), server changes.
