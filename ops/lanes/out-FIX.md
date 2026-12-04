Implemented and committed the FIX lane on `gawah/fix` as **`f302a11`**. The worktree is clean.

1. **Single voice — done.** Sample and Live playback stop each other; Live also stops browser speech. Witness warnings remain visible but are spoken only in browser mode. Tests cover both playback directions, warning modes, and delayed voice loading.
2. **Live samples — done.** Samples stream as paced mono PCM16 frames with the 25-frame silence tail; decoding failure falls back to text. Tests cover 44.1 and 48 kHz input, downmixing, frame size and count, pacing, and fallback.
3. **Rejected photos — done.** `invalid_witness` clears the attachment and shows the requested message without ending Live; other server errors remain fatal.
4. **Held photos — done.** The latest ID is reattached on a new connection and cleared on save, discard, or rejection. After a socket drop, the page falls back to browser mode and clears the draft; selecting Live again reattaches the held photo. Tests cover that operator flow.
5. **Polish — done in code.** Witness warnings use `var(--danger)`, and sample button content stacks on narrow screens. The 375 px layout has not been visually verified.

The full suite changed from **1117 passed, 17 skipped** before to:

```text
1136 passed, 17 skipped in 30.94s
```

The 27 focused browser-fake checks passed after the full suite, and `node --check` passed on all four changed JavaScript files. The skipped checks include Postgres integration coverage.

Changed files are [live.js](<C:/Users/GARV BANSAL/Documents/gawah-wt/fix/web/station/live.js>), [station.js](<C:/Users/GARV BANSAL/Documents/gawah-wt/fix/web/station/station.js>), [witness.js](<C:/Users/GARV BANSAL/Documents/gawah-wt/fix/web/station/witness.js>), [speech.js](<C:/Users/GARV BANSAL/Documents/gawah-wt/fix/web/station/speech.js>), [station.css](<C:/Users/GARV BANSAL/Documents/gawah-wt/fix/web/station/station.css>), [test_live_browser.py](<C:/Users/GARV BANSAL/Documents/gawah-wt/fix/tests/test_live_browser.py>), [test_fix_witness_browser.py](<C:/Users/GARV BANSAL/Documents/gawah-wt/fix/tests/test_fix_witness_browser.py>), [HANDOFF.md](<C:/Users/GARV BANSAL/Documents/gawah-wt/fix/docs/HANDOFF.md>), and [WORK_LOG.md](<C:/Users/GARV BANSAL/Documents/gawah-wt/fix/docs/WORK_LOG.md>).

I checked the installed ADK queue source and the server’s PCM and activity handling, the [official ADK model list](https://adk.dev/live/models/) for `gemini-3.8-live`, and the [decodeAudioData reference](https://developer.mozilla.org/en-US/docs/Web/API/BaseAudioContext/decodeAudioData). Real Gemini/ADC, real browser audio and camera behavior, the live URL, and the 375 px layout remain unverified. Those are the outstanding release checks; there are no other open questions.