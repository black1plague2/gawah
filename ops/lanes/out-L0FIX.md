Completed L0FIX and committed as `d468dc8` on `gawah/l0`. Working tree is clean; nothing pushed or merged.

- **Changes:** Server-only witness/photo metadata, computed review state, photo digest migration, atomic seal hooks, once-per-process Postgres migration, CSV evidence columns, savings defaults, and configuration cleanups.
- **Files changed:** `.env.example`, `README.md`, `docker-compose.yml`; `docs/{HANDOFF,WORK_LOG}.md`, ADR 0004; contracts, stations, config, CSV route, store `{db,events,seal}`; tests `{events,export,foundation,rows_pg}`.
- **Tests before:** 864 passed, 17 skipped.
- **Final output:** `869 passed, 17 skipped in 13.92s`.
- **Flow verified:** Local Uvicorn startup without ADC; three pages; typed parse → haan → save → list → CSV. Forged witness fields were ignored.
- **Source verified:** Installed genai Vertex environment handling and `google.auth.default()` interface.
- **Open questions/risks:** Moulding savings assumptions are documented. Real Postgres, Docker, Gemini/ADC, and live URL checks remain unverified. Sealing remains the requested L3 stub.