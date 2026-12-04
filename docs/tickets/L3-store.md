# L3: Record downtime and show verifiable savings

**What to build:** A worker logs a stopped machine with its duration and reason. The owner sees rejects and downtime Pareto summaries and editable savings estimates, while the register verifies the seal over production records and downtime.

**Blocked by:** L0 Foundation, audited with frozen downtime/savings/seal contracts, additive schema and a public storage interface. L1 and L2 are not needed for direct HTTP and store tests.

**Status:** blocked-by-L0

**Ownership:** Seal, downtime and savings store modules; their routes; downtime/Pareto event additions; downtime parser and corresponding tests. Coordinate route mounts, insert transaction integration and the minimal register hash/footer change with the integrator. Contracts and schema remain frozen.

- [ ] TDD covers the seal, downtime parser, storage and savings through public interfaces without Gemini or network calls.
- [ ] One chain covers production records, downtime and seeds in insert order. Its hash includes canonical sorted compact JSON and the photo digest, with a 64-zero genesis predecessor.
- [ ] The seal is assigned in the insert transaction under concurrent SQLite and Postgres writes. Verification reports checked count and the first broken observation; a test detects a changed rejects value.
- [ ] At least 15 Hindi, Hinglish and English downtime utterances exercise machine aliases, number parsing, missing fields and station reason codes.
- [ ] Downtime POST validates, seals and saves; GET filters the requested day. Pareto returns sorted rejects by machine and downtime by reason with cumulative percentages.
- [ ] Savings lines A–D follow the market research formulas, expose every input and assumption, accept overrides, use available measurements, and report 0.5×/2× bounds. Zero inputs give zero.
- [ ] Bakery and moulding worked examples are reproducible from explicit input fixtures; reconcile missing research assumptions with the integrator before claiming the approximate ₹27,500/₹87,000 totals.
- [ ] The printed register shows each short seal and a verification footer. Full-suite tests pass and tampering/concurrent insertion evidence is in the report.

**Integration edges:** L1 replaces its downtime stub only after this interface lands. Confirm L0 supplies transaction hooks and station savings defaults; otherwise request integrator-owned changes to shared files. L2's photo digest must refer to stored photo bytes. L4 starts after the routes and minimal register integration are audited.
