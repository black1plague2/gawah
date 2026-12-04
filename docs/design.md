# Gawah design contract

## Context and direction

Operators use a 375 px phone, often with gloves on a loud, brightly lit factory floor. The owner checks production on a laptop; an auditor reads the printed register. Hindi and Hinglish must remain legible, with large values and touch controls. Browser speech and typed entry remain available when Live is unavailable.

The approved v3 direction is a stamped register and calibrated gauge: paper, near-black ink and ruled lines. Voice blue, seal green and danger brick are reserved for meaning. Mukta, Tiro Devanagari Hindi and IBM Plex Mono are self-hosted with their OFL notices. Shared tokens and components live in `web/shared/`; no framework or build step is needed.

## Critique and audit

The operator screen retains the integrated Live and witness hooks, draft fields, confirmation and fallback controls. The dashboard uses real savings, Pareto, shift, row and seal APIs; its review queue is read-only and covers the latest 200 records because there is no review endpoint. The register prints real short hashes and global chain verification; the mockup's decorative QR was omitted because it did not verify anything. The seal detects changes or breaks in the retained chain, not the truth of observations or every possible rewrite.

The initial desktop home and dashboard captures match the paper-and-ink direction; the 375 px operator capture exposed overflow, so minimum widths were corrected. Captures were taken before that last correction and need refreshing. Browser-host access was unavailable, so interaction, console errors, mobile overflow after the correction, print layout, keyboard and screen-reader behaviour, real microphone, camera and physical sunlight checks remain unverified. Reduced-motion rules and labelled controls are present but have not been exercised in a browser. Downtime quick action requires Gemini Live; browser and typed production fallbacks do not implement downtime.


## Layout lane (release-2 candidate)

The operator puts the microphone, transcript, read-back and values first; language, settings and samples open in native dialogs, with typed entry in a disclosure. The dashboard puts the savings and shift counts above the charts, review queue and records; record and photo details open in dialogs. The demo uses compact embedded views and the register shares the site navigation. Existing colours, typography and shared components are retained.

The records and review views are limited to the latest 200 records by the existing API; older records cannot be paginated through this endpoint. Browser access was unavailable in this lane, so the requested viewport captures, scroll measurements, dialog focus and keyboard checks, and real microphone and camera flows remain release gates. Existing captures were not refreshed.
