# Self-audit v3 (paper and ink palette; checks re-run after the colour change)

v3: the scripted checks (no scroll, no clipping, contrast, 44 px targets) pass at 375, 800, 1280 and 1440 on all four pages; no colour literals outside tokens.css. The savings segmented bar and dark card described below were removed in v3 (ledger lines instead), so that weak spot is gone.

# Self-audit v2 (impeccable critique + audit, plus ui-ux-pro-max, dataviz and frontend-design checks)

Method: rendered all four mockups in Chromium (Playwright) at 375, 800, 1280 and 1440 px, ran a scripted check on every element (horizontal scroll, clipped boxes, computed text contrast against the effective background, tap targets, font sizes), looked at the screenshots in `screens/`, and iterated twice. Real fonts are loaded from `fonts/` (verified loaded via `document.fonts`). Not tested: physical phone in sun, screen reader, real hold-to-talk touch.

## Critique (UX), second pass
| # | Finding | Status |
|---|---|---|
| 1 | Operator value boxes clipped "M3" at 375 (label and 56 px value shared one row) | Fixed: label row, value row, status row; Batch and Temp are full width, Machine and Rejects sit side by side |
| 2 | Dashboard savings sub-cards wrapped "₹ 46,200" and labels | Fixed: container query gives 1, 2 or 4 columns by card width; values are nowrap |
| 3 | Uneven card heights | Fixed: grid stretches rows; savings and shift cards match; feed matches the right-hand stack |
| 4 | Generic rounded bordered cards | Fixed: 6 px radius, 3 px ink top rule like a ledger head, ruled-ledger page texture, gauge ticks, rotated inked stamp |
| 5 | Home was plain text | Fixed: giant Devanagari tagline, composed phone plus register strip with stamp, 3 steps, measured list; fits 1440x900 without scroll |
| 6 | Dashboard at 375 had no stacked layout | Fixed: single column, feed table becomes labelled stacked rows |
| 7 | Register could not be read on a phone | Fixed: sheet fluid under 840 px, table scrolls inside its own wrapper; A4 untouched for print (checked: exactly one A4 page) |
| 8 | Open: operator needs scroll for the lower half | Accepted: mic, transcript and first value fit above the fold; Haan/Nahi stay sticky |

## Audit (technical)
- **Accessibility**: scripted contrast check found 0 failures at all four widths on all four pages (AA: 4.5, large 3). Non-text borders 3.1 to 3.8. `#mic` now carries `aria-pressed` (true while listening) and `aria-busy` while thinking. Every state has icon or label as well as colour. Focus ring 3 px. Charts have `role="img"` with an aria-label that reads the values, plus a one-line takeaway.
- **Colour hygiene**: no colour literals outside `tokens.css` (grep of `components.css` and the four pages is clean; `currentColor` and `var()` only). The two open items from v1 are now tokens (`--photo-bg`, `--band-well`), plus `--on-fill`, `--band-raise`, `--band-rule`, `--band-edge`, `--ledger`, `--ramp-1..4`.
- **Type**: body 18 px floor held. Text under 18 px is limited to dense data (table cells 16, hashes and chart tick labels 14) on laptop and print; operator never goes below 16 (status lines) and values are 56 px+.
- **Motion**: `prefers-reduced-motion` zeroes durations and removes the dial spin, ring pulse, hops, bars and stamp press (verified: ring animation resolves to `none`). State is still carried by label, icon and border.
- **Touch targets**: scripted check, no interactive element under 44 px at any width; operator controls 56 to 168 px; Haan/Nahi 76 px.
- **Responsive**: no horizontal page scroll at 375, 800, 1280, 1440 on any page.
- **Fonts**: Mukta 400/500/700/800, Tiro Devanagari Hindi 400, IBM Plex Mono 500/600 as latin plus devanagari woff2 subsets, `font-display: swap`, OFL files alongside. Mukta is about 120 KB per weight because Devanagari is large.
- **Bans checked**: no gradient text, no side-stripe borders, no glass, no hard offset shadows, no emoji icons, no eyebrow kickers, no nested cards, no section numbers (the home steps are a real sequence and carry no numerals).

## Known weak spots
- The savings parts bar (A to D) is a one-hue sequential ramp on the dark card. The dataviz validator flags step 3 against step 4 as close (deltaE 4.5), so identity is also carried by the 2 px gaps, the A to D order and the labelled tiles under it, never colour alone. A fifth line would need a different form.
- Dial photos are a drawn gauge placeholder, not photographs.
- The QR code is a decorative stand-in, not a real code.
- Print was checked as PDF (one page); a physical print on a B/W laser has not been done, but the flag survives as "▲ LIMIT" text.

## Open items for L4
Copy `fonts/` next to `tokens.css`. Wire `data-state` hooks listed in DESIGN_DIRECTION section 5. Replace the placeholder dial art with real thumbnails (`.thumb`). The stamp is an SVG symbol (`#i-stamp`) that needs the `#ink` filter from the sprite.
