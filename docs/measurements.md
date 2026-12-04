# Gawah noise measurements

The five bundled sample clips use synthetic voices. Real-recording rows, when present, are explicitly labelled real; no real recording is implied by a blank table.

**Fake engine rows are offline pipeline checks, not recognition accuracy or model results.** No Gemini model accuracy is established unless its own rows appear below.

Results directory: `bench/results/2026-12-04`. Reserved attempts: 40; completed: 40; errors: 0; unfinished reservations: 0. Errors and unfinished attempts are excluded from accuracy.

Each utterance is mixed with each selected noise at the requested SNR. Active speech uses 20 ms frames at least 10% of the peak frame RMS. The mixer normalizes the combined signal to prevent clipping. Each result is one clip/noise/SNR/engine combination; repeated noise conditions are not independent speakers.

Field accuracy is exact production-parser agreement over labelled fields; all-correct requires all expected fields to match. WER is word edit distance divided by reference word count after case and punctuation normalization. Latin/Devanagari and word/digit differences can increase WER despite matching fields. The s3b follow-up uses an oracle prior draft, so its carried fields do not measure prior recognition errors. Downtime scoring awaits the L3 parser.

| Speech source | Engine | SNR | N | Batch | Machine | Temperature | Rejects | All correct | WER | Median Live latency |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| synthetic | fake | 0 dB | 20 | 20.0% | 80.0% | 20.0% | 20.0% | 20.0% | 79.5% | — |
| synthetic | fake | 20 dB | 20 | 20.0% | 80.0% | 20.0% | 20.0% | 20.0% | 79.5% | — |

Noise files in completed results: `bench/noise/clatter.wav`, `bench/noise/compressor.wav`, `bench/noise/fan.wav`, `bench/noise/motor.wav`.

![All-fields-correct rate by SNR](img/noise_accuracy.png)

Live latency is elapsed time from sending activity-end to receipt of the final input transcription; it excludes clip upload and is unavailable if the final marker arrives before activity-end. The Live adapter discards required audio output.

Model references: [ADK Live model list](https://adk.dev/live/models/) lists gemini-3.8-live and its regional Vertex restriction; [Gemini 3.8 Flash](https://aistudio.google.com/docs/models/gemini-3.8-flash) documents audio input. Installed google-genai 3.7.0 `live.py` and `types.py` were checked for session, realtime input, transcription, WAV part and retry option shapes. Actual account/model access is not verified by an offline run.

Real Gemini/ADC, real factory-floor recordings, and live URL verification remain separate release checks. See [bench instructions](../tools/noise_bench/README.md) and the [legacy prototype measurement](research/legacy-measurements.md).
