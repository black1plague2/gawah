The L1 brief is already committed on `gawah/l1` as **`cea2749` — Add guarded live conversations**. The worktree was clean, so no additional commit was needed.

The full suite passed again:

```text
921 passed, 17 skipped in 136.33s
```

The baseline was **869 passed, 17 skipped**. The committed changes cover the Live agent, tools, guards and WebSocket; browser audio and operator hooks; Live tests and smoke script; and the handoff and work log.

The implementation uses `GAWAH_LIVE_LOCATION=us-central1` by default for Live, while leaving the general Google Cloud location available for vision. It sends the parser’s exact read-back as a draft and queues a separate speech request. Offline tests cover both, plus Haan/Nahi confirmation and guarded saving.

I verified the installed ADK queue and activity methods in `google/adk/live/live_request_queue.py:93–111`, `Runner.run_live` in `google/adk/runners.py:1697`, and Live configuration in `google/adk/agents/run_config.py:83`. The installed source supports `NON_BLOCKING` and `WHEN_IDLE`; the configuration and offline declarations work, but their behavior with the provider has not been tested.

The remaining release checks are a real Gemini audio smoke, microphone and live-URL verification, and integration checks. Spoken read-back is best effort; spoken Haan depends on Live returning a finished input transcript. The supplied probe did not establish either behavior after a tool call.