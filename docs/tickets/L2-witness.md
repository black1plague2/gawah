# L2: Attach a dial photo and flag records needing review

**What to build:** The worker takes a dial photo, sees its independently read temperature, and saves the witness result with the production record. A mismatch or unreadable dial requires supervisor review.

**Blocked by:** L0 Foundation, audited with witness contracts and schema. L1 is not needed for the HTTP photo path.

**Status:** blocked-by-L0

**Ownership:** Witness agent, HTTP witness adapter, browser photo engine, witness tests and dial fixtures, plus the requested evaluation script. Coordinate minimal app/DOM hook-up with the integrator; do not edit Live tools or frozen contracts/schema.

- [ ] The vision call requests structured output, validates it with Pydantic, and reports unreadable for missing or illegible readings rather than guessing.
- [ ] Pure comparison tests cover a 5 °C tolerance at both boundaries, mismatch, missing spoken value and unreadable observations.
- [ ] HTTP uploads accept JPEG/PNG/WebP with verified magic bytes up to 5 MB, store safe unique photo names, and return the witness result plus a served photo URL.
- [ ] Route tests cover successful upload, 503 unconfigured, 502 vision failure, 413 oversized and 415 unsupported input with a mocked client and no network.
- [ ] Store tests prove mismatched or unreadable records have `needs_review=true` even when a client requests false; reuse the L0 store enforcement and extend its tests without editing the shared write path.
- [ ] The phone camera control uploads the photo, displays the reading and a clear Hindi mismatch message, and carries witness fields into the saved record.
- [ ] Six synthetic gauges include known readings, blur, a missing needle and rotation. Evaluation has an offline `--dry-run`; real model evaluation is a separate manual action.
- [ ] The full suite is green, and the report cites installed genai source for structured-output parameters. The client uses Vertex ADC only.

**Integration edges:** Expose `check_dial_for_session(session_state)` for L1 to call. Test the HTTP path independently; send photo messages over Live only after L1 integration. L4 preserves the witness engine's DOM hooks. L0 already enforces the server review rule. Photo URLs accept JPEG/PNG/WebP filenames.
