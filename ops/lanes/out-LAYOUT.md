The layout implementation is in place on `gawah/layout`, but **the lane is unfinished**: the full suite is red, and browser verification was unavailable.

The operator, dashboard and demo were reorganized around the primary tasks. Settings, samples, assumptions and previews use dialogs or disclosures; the register now shares the site navigation. Existing operator and dashboard IDs were retained, including `engine`, `samples`, `tester`, `sv-inputs` and `sv-lines`, which moved into dialogs or disclosures.

Validation:

- Baseline: **1,138 passed, 17 skipped**.
- Latest full run: **1 failed, 1,137 passed, 17 skipped in 30.86s**. The Live witness test expected one in-memory session but found more than one; it failed in two full runs and passed in isolation (**9 passed**). Server files are outside this lane and were not changed.
- Changed JavaScript files passed `node --check`; local page and embed URLs returned HTTP 200.
- The browser access host was unavailable. The required viewport captures, scroll measurements, dialog keyboard and focus checks, and real microphone and camera flows remain unverified. Existing captures were not refreshed.

The existing records endpoint returns at most the newest 200 records and has no older-record pagination. The dashboard labels that limit; the requested historical “all records” view needs an out-of-lane API change.

Changed files:

- `web/operator.html`, `web/station/station.css`, `web/station/station.js`, `web/shared/tour.js`
- `web/dashboard.html`, `web/dashboard/dashboard.css`, `web/dashboard/dashboard.js`
- `web/demo.html`, `web/audit.html`, `web/audit/audit.css`
- `tests/test_live_browser.py` — updated its simulated DOM for the new dialog markup and methods
- `docs/design.md`, `docs/HANDOFF.md`, `docs/WORK_LOG.md`

I checked the existing rows API and storage source for the pagination limit. No Gemini or ADK APIs or model settings were changed. No commit, push or merge was made.