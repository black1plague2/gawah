# L4: Make the witnessed logbook usable on the floor and in the office

**What to build:** Give the worker a clear phone conversation and photo workflow, the owner a review/Pareto/savings dashboard, and the factory a printable sealed register, all in Gawah's industrial visual language.

**Blocked by:** Audited L0 and integrated L1 Live core, L2 Witness and L3 Store on the integration branch. L5 measurements enrich content but do not block the core UI.

**Status:** blocked-by-L1-L2-L3

**Ownership:** Web screens and assets plus design documentation, excluding the Live audio engine, worklet and witness engine logic. Preserve their element IDs and tested hooks; coordinate behavior changes with their owners.

- [ ] Apply impeccable from written context and direction through build, critique and audit; record findings that remain. Use plain HTML, CSS and ES modules with no framework/build step.
- [ ] At 375 px, the operator shows a giant talk control and clear idle/listening/thinking/speaking states, live transcripts, large value boxes, Haan/Nahi, dial witness, downtime action and working typed/browser fallbacks.
- [ ] The dashboard shows records, witness thumbnails, flags, a needs-review queue, shift summary, inline SVG Pareto, savings lines/range/editable inputs and seal verification.
- [ ] Review actions appear only if a real audited endpoint exists; otherwise the queue is read-only and that limitation is documented. Show agent activity only if the integrated Live engine exposes it.
- [ ] The register prints with short hashes and verification footer. Home explains the product in one screen; demo fits operator and dashboard side by side at 1920×1080.
- [ ] Body text is at least 18 px, operator values at least 56 px, Devanagari fonts retain OFL notices, contrast meets WCAG AA, and reduced motion is respected.
- [ ] Every page loads without console errors, internal links resolve, existing tests stay green, and screenshots at 375 px and 1440 px are saved or an unavailable screenshot tool is documented.

**Integration edges:** Start after shared operator hooks and minimal register edits land. UI styling may adapt classes and CSS around frozen audio/photo logic; any needed message or endpoint contract change returns to the integrator. The deployed manual flow is a release gate beyond local screenshot checks.
