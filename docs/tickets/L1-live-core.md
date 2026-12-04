# L1: Save a production record through a guarded Live conversation

**What to build:** A worker holds the talk button, speaks a Hindi or Hinglish record, hears the parser's exact read-back, and says haan to save that draft. Browser speech and typed input remain usable fallbacks.

**Blocked by:** L0 Foundation, audited with frozen contracts and a green suite. L2 and L3 do not block the initial Live slice: witness and downtime tools use explicit unavailable/last-result stubs until integration.

**Status:** blocked-by-L0

**Ownership:** Live agent, tools, guards and prompt; WebSocket adapter; Live browser audio engine and worklet; Live tests; the requested manual smoke script. Coordinate only the minimal app mount and operator hook-up with the integrator. Contracts, protocol and schema remain frozen.

- [ ] A mocked WebSocket conversation emits transcripts and a draft, then saves exactly one row after confirmation of the same draft; nahi saves nothing.
- [ ] Guards refuse incomplete drafts, stale confirmations, unknown tools, repeated saves and save-before-haan. A draft change invalidates its prior confirmation.
- [ ] Tools use the existing parser and row-write interface, return parser read-back text unchanged, and expose the existing shift summary.
- [ ] Binary input is PCM16 16 kHz; output is PCM16 24 kHz. Push-to-talk uses manual activity signals and at least 500 ms trailing silence; interruption flushes playback.
- [ ] A configured Live engine is the default. Socket errors or timeouts show a useful fallback message and leave browser/typed entry working.
- [ ] The prompt follows the writing-for-agents skill and keeps replies brief, acknowledges the worker, verifies every number through the parser and waits for haan.
- [ ] Tests use small fake runners and no network. The full repo suite is green, and the manual smoke script is documented separately from CI.
- [ ] The report cites exact installed ADK/genai source for queue methods, run configuration, activity signals, transcription, compression and resumption; authentication is Vertex ADC only.

**Integration edges:** L2 provides `check_dial_for_session` without editing Live tools; L3 supplies the downtime implementation. The integrator wires those bodies after their individual tests pass. L4 starts after L1–L3 merge and preserves the audio engine's DOM hooks.

**Frozen protocol:** Follow `server/domain/live_protocol.py`: `draft` extends the parser response with `draft_id`, `saved` carries `row`, `witness` carries `result`/`photo_url`, `tool` carries `name`/`result`, and photo input carries base64 JPEG in `data`.
