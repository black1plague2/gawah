# Gawah design direction (for L4)

Mode: **Operate** (operator, dashboard, register). Home is Persuade-lite, kept to one screen. Ran impeccable in its no-engine mode (the launcher is deliberately not installed, see LOCAL-NOTE). Mockups were checked in Chrome through Playwright.

## v3 colour (owner verdict on v2: the colours are bad)
Paper, ink-black type and ruled lines now carry every page, like the register. Typography does the visual work; colour is for meaning only and is muted.
- **No saturated fills**: the talk button is a white slab with a heavy ink ring and a dial of ticks; blue appears only as a thin inner ring, tick colour and pulse while listening or speaking. The header is paper with one heavy ink rule and gauge ticks under it (no black band). The savings card is paper with ink Plex Mono numerals; the A to D breakdown is ruled ledger lines with a double rule at the end. Engine chip and buttons are ink on paper; Haan and Approve are solid ink, Nahi and Reject are outlined.
- **Palette**: ink-blue `--voice` #22346B (live, your voice, drafted; 10.7:1 on paper), stamp-ink green `--seal` #2F5D4A (stamp, verified marks, match; 6.8:1), brick `--danger` #9A3B2E with a leading triangle mark (out of limit, mismatch; 6.2:1). Muted wash tints only for the drafted reply, the review chip and the register verify box. All pairs re-checked for AA on paper and surface; the scripted contrast check passes at 375, 800, 1280 and 1440.
- **Fewer boxes**: operator value fields are a ruled register (3 px top rule, 2 px rules between fields, state shown by the bottom rule colour). Dashboard sections are white sheets with a 3 px ink top rule and a hairline under a Tiro heading; review items are ruled rows; feed rows are not tinted (the limit row shows a triangle and a brick temperature).
- **Type**: Tiro Devanagari for page and section headings (large, Hindi first with an English meta), Mukta 18 px body, Plex Mono for every number and hash.
- **Charts**: grey bars (`--rule-strong`), one ink-blue emphasis bar, grey gridlines, ink value labels.
- **Tokens removed**: all dark-band and neon tokens (`--band*`, `--bone*`, `--seal-lit`, `--voice-lit`, `--ramp-*`). `--on-fill` is now the paper colour for text on ink fills.

## v2 changes (superseded where v3 says otherwise) (redesign after owner review)
The owner called v1 awful: default fonts, clipped value boxes, wrapping savings tiles, generic cards. v2 keeps the palette, tokens and element IDs and changes the surface:
- **Real fonts**: Mukta, Tiro Devanagari Hindi, IBM Plex Mono self-hosted in `fonts/` (woff2 subsets, OFL files), wired in `tokens.css`. Copy `fonts/` next to `tokens.css`.
- **Ruled ledger**: the page background is ruled paper (`--ledger`, `--ledger-pitch` 32 px); the Hindi transcript sits on the lines. Cards are flat printed forms (6 px radius, 3 px ink top rule), not soft bubbles.
- **Gauge ticks**: `.ruler` (10 px minor, 50 px major) runs along every dark band, under the savings range, under the temperature gauge and the first-try meter. The talk button has a dial ring of ticks around its disc.
- **Stamp**: `#i-stamp` is a double-ring SVG stamp with ring text and a witness tick, rotated and roughened by an SVG filter, used on the saved moment, the home page and the register. `#i-logo` is the mark (gauge arc over a tick inside a ring).
- **Operator value boxes** are label / value / status rows. Batch and Temp are full width, Machine and Rejects share a row, so a 56 px value never clips at 375. Witness result shows both readings side by side. Dial photo and Machine band are stacked icon-over-label 80 px buttons. Engine chip variants (Live, Browser, Typed) and the four talk states are in the state sheet below the phone.
- **Dashboard**: savings card has a range ruler (likely band plus point estimate) and a segmented A to D bar; the card grid stretches so heights match; Paretos are inline SVG (bars at most 24 px, 4 px data-end, labels in HTML so they never shrink); under 900 px it is a single column and the feed table becomes labelled stacked rows.
- **Register**: official-form header (double rule, boxed metadata, stamp), ruled rows with blank numbered lines, seal column, verification box with QR, signature lines, exactly one A4 page when printed.
- **Home**: Devanagari tagline at about 84 px, composed phone and register strip, three steps, "What is measured" list; fits 1440x900 without scrolling.
- **Tokens**: new `--on-fill`, `--photo-bg`, `--photo-fg`, `--band-raise`, `--band-well`, `--band-rule`, `--band-edge`, `--ledger`, `--ramp-1..4`, `--r-3`, `--line-heavy`, `--sheet`, `--s-9`, `--t-hero`. No colour literals outside `tokens.css`.

## 1. Context
- **Operator**: on a 375 px phone, standing at a machine, gloves on, loud floor, bright shop-floor or outdoor light. Speaks Hindi or Hinglish, reads little English. One-handed, thumb at the bottom. Never sees an error as a blocker: voice can fail, so typed input and browser voice stay available.
- **Owner**: laptop, English, checks in between meetings. Wants three answers fast: any rows out of limit or waiting for review, what it costs in rupees, is the record trustworthy.
- **Auditor / buyer**: holds a printed A4 register. It must look official and prove itself (seal hash, QR, verify footer).
- Consequences: light theme (bright ambient light beats dark), contrast far above AA, every state has a label and icon (not just colour), targets at least 56 px on the operator, Devanagari set large with generous line height.

## 2. Direction: "stamped register, calibrated gauge"
Warm bone paper and near-black ink (v3: no dark band, see the v3 note). Two colours do all the semantic work:
- **Voice blue** `--voice` = your voice, live, drafted (not yet confirmed).
- **Seal green** `--seal` = witnessed, verified, match, saved. Used only for things the system has vouched for.
Alerts are separate and rare: danger red (out of limit, mismatch), amber (needs review). Signature moves, kept to two:
1. **The seal stamp**: a ring stamp presses in once (scale 1.5 to 1, 520 ms) when a row is saved, and sits on the register sheet as the official mark.
2. **The temperature gauge strip**: a limit window with a needle under the temperature box. The number is read at a glance, off-limit is also visible as position.
Type voices: **Mukta** (UI, Latin plus Devanagari, sturdy), **Tiro Devanagari Hindi** (serif voice for transcript, reply, headlines and the register title, gives the stamped-document feel and beautiful Devanagari), **IBM Plex Mono** (every measured value and hash, tabular and slashed zero). All SIL OFL. No rough.js, no sketch look.

## 3. Tokens
All in `tokens.css`; ratios are WCAG 2.x, computed.

| Pair | Ratio | Use |
|---|---|---|
| ink #14171A on paper #F5F3EC | 16.2 | body |
| ink-2 #454B53 on paper | 7.9 | secondary |
| ink-3 #5C626B on paper / surface | 5.5 / 6.2 | smallest text colour |
| voice #1B45C9 on white | 7.7 | accent text, fills |
| white on voice | 7.7 | button text |
| voice on voice-tint #E3E9FB | 6.3 | drafted box |
| voice-deep #12308F on voice-tint | 9.4 | reply text |
| seal #0B6E4F on white / paper | 6.3 / 5.6 | verified text |
| white on seal | 6.3 | Haan button |
| seal-ink #084F3A on seal-tint #DCEFE6 | 8.0 | match, sealed chip |
| danger #B42318 on white / paper | 6.6 / 5.9 | out of limit |
| danger-ink #8E1B12 on danger-tint #FBE3DF | 7.4 | flagged row/box |
| warn-ink #7A4B00 on warn-tint #FBEBC2 | 6.3 | review |
| bone #F5F3EC on band #14171A | 16.2 | header text |
| bone-2 #B9BEC6 on band | 9.6 | header secondary |
| voice-lit #8FB0FF / seal-lit #5FD3A3 on band | 8.4 / 9.7 | live and seal chips on dark |
| rule-strong #7E7B70 on paper | 3.8 | control borders (non-text, needs 3) |
`--warn-mark` and `--rule` are decoration only, never text.

**Type scale** (rem): 0.875 caption (laptop only) / 1 / **1.125 body floor** / 1.375 label / 1.75 heading and button / 2.5 page title / **3.5 operator value (56 px)** / 4.5 hero value / 5 savings total. Body line-height 1.55 (Devanagari matras clip below 1.4). Display tracking never below -0.03em.
**Space** 4 8 12 16 24 32 48 72. **Radius** 6 chips and inputs, 12 cards and boxes, 20 talk button, pill chips. **Line** 2 px controls, 3 px state borders. **Depth**: `--lift` (offset plus blur) for raised controls, `--press` inset for pressed.
**Motion**: ease-out expo, 120 / 240 / 520 ms. Only: talk-button ring/dots/bars, needle slide, the stamp press. `prefers-reduced-motion` zeroes durations and swaps pulses for a static fat ring; labels and icons carry every state anyway.

## 4. Component specs
Class names are in `components.css`; the mockups show each state. The sheet at the bottom of `mockups/operator.html` is the visual test.

**Talk button** `#mic[data-state]`, 148 px tall, full width, hold-to-talk.
- idle: white, 3 px ink border, ink disc with mic icon, label "Daba ke bolo / दबा के बोलो".
- listening: solid voice blue, white disc, ring pulse, label "सुन रहा हूँ".
- thinking: well-grey with dashed border and dashed disc, three hopping dots.
- speaking: voice-tint with voice border, filled blue disc, five equaliser bars, "tap to interrupt".
- disabled: well-grey, no shadow.

**Value box** `.vbox[data-state]`, a register line: icon plus label (English with Hindi sublabel) left, mono value right at 56 px (unit 22 px), status line below.
- empty: well fill, dashed border, "–".
- drafted: voice-tint, 3 px voice border, line "Suna: "..." check karo".
- confirmed: white, 3 px seal border, check icon "Pakka".
- limit: danger-tint, 3 px danger border, danger-ink value, alert icon and limit text; temperature adds the gauge strip.

**Witness result** `.witness[data-result]`, 88 px dial thumb plus verdict plus both readings in mono.
- match: seal-tint, seal border, seal icon "Dial se mel khaya".
- mismatch: danger-tint, "Dial alag hai", names both numbers, says the row went to review.
- unreadable: warn-tint, dashed border, "Dial padh nahi paya", says how to retake.

**Seal chip** `.chip--seal`: seal icon plus text: "Chain intact · N rows" in the dashboard header; broken state is `.chip--danger` "Chain broken at row N" with the same icon slot (alert). "Sealed" on feed rows.
**Savings card** (dark band surface, the one dark card): total at 80 px mono in seal-lit, likely range under it, four line tiles A–D (value mono, label), three editable inputs (labels above, mono value) that re-query `/api/savings`. Chip "From sealed rows only" states the provenance.
**Pareto bars**: label, bar, value; the largest bar voice blue, rest ink; one plain sentence beneath ("M3 alone is 49% of rejects"). Inline SVG or the div bars shown; give the container `role="img"` with an aria-label that reads the values.
**Review queue row** `.rq`: dial thumb, batch plus machine in mono, reason in warn-ink, full-width Approve and Reject (44 px min). Read-only note if no endpoint exists. Feed row flag: Limit se bahar (danger chip) or Review (warn chip), always icon plus text.
**Yes/No bar** `.actions` is sticky at the bottom, 76 px buttons, Haan seal green (1.3 fr) and Nahi outlined.
**Register**: A4 sheet, white, Tiro title, mono data, flagged rows get a text flag "▲ LIMIT" (prints in B/W), verify box with chain head hash and QR, ring stamp top right.

## 5. Keep these element IDs (JS depends on them)
Operator: `station-name operator home-link stations langs mic mic-ring mic-disc mic-label mic-note transcript reply reply-wrap prompt prompt-wrap voice-note values box-<field> val-<field> yesno yes yes-label no no-label saved tick saved-text dash-link error engine tester-card tester tester-summary samples typed-form typed typed-wrap send`. Fields: `batch_no machine temperature_c rejects`. Body keeps `data-state` (loading, idle, readback, asking, confirm, saved) and `data-listening`. New hooks to add in L4 (class or data attribute only): `#mic[data-state]` mirrors the mode (idle, listening, thinking, speaking), `.vbox[data-state]` (empty, drafted, confirmed, limit), `.witness[data-result]`.
Dashboard: `home-link offline count-all count-temp count-rejects shift shift-title shift-batches shift-last shift-out shift-rejects first-try first-try-by log log-body log-state`.
Register: `day print csv head station date operator n-all n-temp n-rejects limits record rows state`.
Do not edit `live.js`, `pcm-worklet.js`, `witness.js`; restyle through these IDs and the data attributes. station.js currently imports `sketch.js` (rough.js look); L4 owns replacing the drawn boxes with CSS (the mockups use pure CSS and an SVG sprite).

## 6. Build notes
- Drop `tokens.css` over `web/shared/tokens.css`, merge `components.css` into `base.css` and `station.css`; the mockups are the reference markup.
- Fonts: copy `design/fonts/` (woff2 plus the three OFL files) to `web/shared/fonts/`; `tokens.css` references `fonts/...` relative to itself. The system stack (Nirmala UI covers Devanagari on Windows/Android) is the fallback. Weights shipped: Mukta 400/500/700/800, Tiro 400, Plex Mono 500/600. Fonts are now shipped in `fonts/` (see v2 changes).
- Icons: one inline SVG sprite, 2 px round stroke (see mockups). No emoji, no icon font.
- `/demo` at 1920×1080: two columns, operator phone frame (430 px) left, dashboard right at about 1400 px; use `.phone` and `.desk` unchanged.
- Home: mockup is complete; link "What is measured" to the measurements doc, not the register.
