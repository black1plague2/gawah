# Gawah pilot UI — Direction C2 "Quiet Panels, sharpened"

Garv picked this direction on 2026-12-08. It replaces the ruled-paper / ink-stamp look.
Visual reference (open in a browser, they are plain HTML with inline styles):
- [design-c2/owner-mockup.html](design-c2/owner-mockup.html) — owner pages
- [design-c2/worker-mockup.html](design-c2/worker-mockup.html) — worker phone screens

All the directions Garv compared (A Formal Ledger, B Control Room, C Quiet Panels, C2) are on the design canvas
"Gawah pilot — UI directions" (a claude.ai artifact, private to Garv).

## Status (2026-12-08, paused by Garv)
| Area | State |
|---|---|
| Tokens, buttons, panels, chips, forms, sidebar shell (`web/shared/*`) | Done |
| Plus Jakarta Sans for English, Mukta for Hindi (self-hosted, OFL; offline cache v6) | Done |
| Owner dashboard (`web/owner/*`) | Done |
| Studio, setup wizard, pack import, QR stickers | Not started: old layout with the new colours |
| Team, sign-in, sign-up, forbidden, worker picker, audit register, accuracy | Not started: old layout with the new colours |
| Worker station phone screen (`web/worker/*`, `web/station/station.css`) | Not started: old layout with the new colours |

To resume: start one agent per "not started" row, each with [restyle-wave2.md](restyle-wave2.md) as its brief
(scope, rules and the class cheat-sheet). They own separate files, so they can run in parallel. Then run the full
suite and check every page at 1280 and 375 px before merging into `claude/pilot-merge`.

## What Garv asked for
Formal, not informal. Easy on the eye. Clear groupings. Less content. Each group and each status clearly
distinguishable from the others.

## Update 2026-12-08 (Garv: "not very boxy and sharp — smooth, rounded, better typography")
This overrides anything below that conflicts:
- Panels radius 20px, NO border, soft shadow `0 1px 2px rgba(16,24,40,.04), 0 6px 20px rgba(16,24,40,.06)`.
  Buttons 14px radius, inputs 12px, chips/pills/language toggle fully rounded. Lists: soft row separators
  (1px #EEF1F5), no outer grids; a highlighted row is a rounded tinted inset.
- Group labels: sentence case 14px/600 #374151 (not uppercase tracked). Page title 30px/700, -0.02em.
  KPI numbers 34px/700, -0.02em, tabular. Body 15–16px / 1.5.
- Latin UI face may move to "Plus Jakarta Sans" (needs Garv's OK to add the font files); always reference
  fonts through `--font-ui`, never by name in page CSS.

## Principles
1. **Groups.** Every page is a stack of groups. A group = a small label OUTSIDE the panel
   (12px, uppercase, letter-spacing .06em, muted, semibold, with optional meta on the right) + one white panel.
   32px between groups. No loose content floating on the page ground.
2. **One primary action per group.** Secondary actions are quiet (white bordered or a joined segmented group).
3. **Less copy.** Cut helper text to one short line or remove it. Never repeat a heading in a paragraph.
4. **Status = colour + word + shape.** Chips always carry a word (Flagged / OK / Idle / Sealed / Offline).
5. **Meaning colours only:** accent blue = action/voice; green = sealed/OK; brick-orange = needs review /
   out of limit; grey = idle/neutral. Nothing else is coloured.
6. **Calm surfaces:** page ground #EEF1F5, white panels, 1px border #E3E7ED, radius 12px,
   shadow `0 1px 2px rgba(16,24,40,.06)`. No ruled lines/ledger texture, no serif display, no pill-shaped everything,
   no coloured left-border cards, no gradients, no emoji.

## Tokens (map onto the existing names in web/shared/tokens.css so pages keep working)
- ground `--paper: #EEF1F5`; `--surface: #FFFFFF`; `--well: #F5F7FA` (inputs, tracks); `--rule: #E3E7ED`;
  `--rule-strong: #C3CAD4` (control borders, ≥3:1 against white for UI parts → use #8A94A3 for input borders)
- ink `--ink: #111827`; `--ink-2: #374151`; `--ink-3: #5B6472` (smallest text colour)
- accent `--voice: #2457C5`; `--voice-deep: #1B3F94`; `--voice-tint: #EAF0FB`; tints `--tint-1 #F4F7FD`,
  `--tint-2 #EAF0FB`, `--tint-3 #D6E2F7`, `--tint-4 #AFC4EE`, `--tint-strong #2457C5`
- sealed/OK `--seal: #1F7A4D`; `--seal-ink: #145C39`; `--seal-tint: #E7F4EC`
- review `--warn-*` and `--danger-*` both become the brick-orange family: text `#B54708`, ink `#93370D`,
  tint `#FEF6EE`, border `#F3C9A6`. Keep `--danger` (true errors, rejected) as #B42318 on #FEF3F2.
- type: `--font-ui` Mukta (self-hosted, already there; covers Hindi). `--font-voice` → same as `--font-ui`
  (no serif anywhere). `--font-num` stays IBM Plex Mono only for hashes/IDs; normal numbers use Mukta with
  `font-variant-numeric: tabular-nums`.
- radius: `--r-1 6px` (chips, inputs), `--r-2 12px` (panels, buttons 10px is fine), keep `--r-pill` only for
  status chips and the language toggle.
- Type scale for desktop pages: page title 28px/600; group label 12px/600 uppercase; panel title 16–18px/600;
  body 15–16px; KPI number 32px/600. Worker phone screens keep the large sizes (Hindi ≥ 18px, values ≥ 20px,
  buttons ≥ 56–60px tall).

## Owner shell (all owner/supervisor pages: owner, studio, setup, setup/import, setup/qr, team, audit/register, accuracy)
- Desktop: left sidebar 240px, white, 1px right border. Top: brand mark (32px rounded square #2457C5 with white
  "ग") + "Gawah" + factory name muted. Nav with 18px stroke icons: Dashboard (/owner), Registers (/studio),
  Machines & QR (/setup/qr), Team (/team), Setup (/setup), Register (/audit). Active item: #EAF0FB bg, accent
  text, semibold. Bottom: language toggle (existing `data-lang-toggle` mechanism) + user chip.
- Main: page ground, max-width ~1100px, padding 32px. Page header row: title 28px + small context pill;
  page-level secondary actions on the right as one joined button group.
- ≤ 900px: sidebar becomes a top bar: brand + language toggle on one row, nav as a single horizontally
  scrollable row of compact items (icons + labels, ≥44px tall) — NOT a tall stacked block. Keep it under ~110px tall.
- Keep every existing id, data-en/data-hi attribute, aria attribute and JS hook. The bilingual mechanism
  (web/shared/lang.js) must keep working. CSP: no inline scripts or inline style attributes in the real app.

## Worker shell (worker/index.html = station /s/<id>, accounts/worker.html, signin/signup/forbidden)
- Phone-first, page ground #EEF1F5, content in white panels, 16px side padding.
- Station: top card with machine name (20px/600), register muted, worker chip, online/offline dot+word.
  A 3-step indicator Speak → Check → Saved where the flow has those states. Heard/result panel on #EAF0FB tint.
  Primary button solid accent 60px; secondary #EEF1F5 60px; "Type instead" as a ≥48px text link.
- Sign-in/sign-up: a single centred white panel (max 420px) with the brand mark on top, no decoration.

## Do not change
Behaviour, routes, API calls, offline outbox, service worker, IDs/classes used by JS or tests, text content
except trimming obviously redundant helper sentences (keep both data-en and data-hi when you trim).
