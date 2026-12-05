# Gawah noise measurements

## How to read this

- **Speaker count: 1.** Every "real" row is a single speaker (Garv) reading the scripted production lines in `bench/RECORDING_SCRIPT.md`; it says nothing about other voices, accents or dialects. The five bundled sample clips (`s1`-`s3b`) are synthetic voices.
- **Synthetic noise** rows mix a recorded quiet voice with a generated noise fixture (`motor`: 50 Hz harmonics plus pink noise; `fan`: modulated pink noise plus a tone) at a stated active-speech SNR. This is a controlled experiment, not a recording of a factory.
- **Real noise** rows are recordings made beside a running kitchen mixer grinder (a stand-in for factory noise). Their SNR is unknown and no synthetic noise was added.
- **N is small.** Each cell is 12 utterances at most (the same 12 production lines, Hindi/Hinglish, oven and machine stations). Cells are not independent speakers; one wrong word moves a cell by about 8 points. Do not read differences of a line or two as real.
- **Scope:** transcription followed by the production parser only. The worker confirmation, witness check and save flow are not exercised. Live latency is not end-to-end latency (see notes).

Results directory: `bench/results/garv-2026-12-04b`. Reserved attempts: 168; completed: 166; errors: 2; unfinished reservations: 0. Errors and unfinished attempts are excluded from accuracy.

## Model results

Field accuracy is exact production-parser agreement over labelled fields; all-correct requires every expected field (batch, machine, temperature, rejects) to match. WER is word edit distance over reference word count after case and punctuation normalization; The references are romanized Hindi while the models return Devanagari script and digits, so WER sits near 100% even when parsed fields are right; **ignore WER here and use the field and all-correct columns.** The s3b follow-up (when present) uses an oracle prior draft.

| Speech source | Engine | Noise | SNR | N | Batch | Machine | Temperature | Rejects | All correct | WER | Median Live latency |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| real | gemini_flash | clean | n/a (unmixed) | 12 | 91.7% | 100.0% | 100.0% | 91.7% | 10/12 = 83.3% | 100.0% | — |
| real | gemini_flash | fan | 0 dB | 11 | 45.5% | 54.5% | 90.9% | 27.3% | 3/11 = 27.3% | 100.9% | — |
| real | gemini_flash | motor | 0 dB | 11 | 90.9% | 90.9% | 100.0% | 63.6% | 7/11 = 63.6% | 100.0% | — |
| real | gemini_flash | real: kitchen mixer grinder (unknown SNR) | n/a (unmixed) | 12 | 100.0% | 100.0% | 100.0% | 100.0% | 12/12 = 100.0% | 100.0% | — |
| real | gemini_live | clean | n/a (unmixed) | 12 | 91.7% | 100.0% | 91.7% | 91.7% | 10/12 = 83.3% | 100.0% | 0.487 s (n=12) |
| real | gemini_live | fan | 20 dB | 12 | 75.0% | 100.0% | 75.0% | 91.7% | 8/12 = 66.7% | 97.6% | 0.478 s (n=12) |
| real | gemini_live | fan | 10 dB | 12 | 83.3% | 91.7% | 75.0% | 83.3% | 8/12 = 66.7% | 100.0% | 0.488 s (n=12) |
| real | gemini_live | fan | 5 dB | 12 | 66.7% | 91.7% | 50.0% | 33.3% | 4/12 = 33.3% | 99.2% | 0.506 s (n=12) |
| real | gemini_live | fan | 0 dB | 12 | 33.3% | 41.7% | 33.3% | 8.3% | 0/12 = 0.0% | 98.4% | 0.506 s (n=12) |
| real | gemini_live | motor | 20 dB | 12 | 83.3% | 100.0% | 83.3% | 91.7% | 9/12 = 75.0% | 100.0% | 0.476 s (n=12) |
| real | gemini_live | motor | 10 dB | 12 | 83.3% | 100.0% | 75.0% | 91.7% | 9/12 = 75.0% | 100.0% | 0.486 s (n=12) |
| real | gemini_live | motor | 5 dB | 12 | 75.0% | 100.0% | 66.7% | 75.0% | 7/12 = 58.3% | 99.2% | 0.492 s (n=12) |
| real | gemini_live | motor | 0 dB | 12 | 66.7% | 91.7% | 33.3% | 25.0% | 2/12 = 16.7% | 100.0% | 0.483 s (n=12) |
| real | gemini_live | real: kitchen mixer grinder (unknown SNR) | n/a (unmixed) | 12 | 100.0% | 100.0% | 100.0% | 91.7% | 11/12 = 91.7% | 100.0% | 0.484 s (n=12) |

### Synthetic noise pooled over noise types

| Speech source | Engine | SNR | N | Batch | Machine | Temperature | Rejects | All correct | WER | Median Live latency |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| real | gemini_flash | 0 dB | 22 | 68.2% | 72.7% | 95.5% | 45.5% | 10/22 = 45.5% | 100.5% | — |
| real | gemini_live | 20 dB | 24 | 79.2% | 100.0% | 79.2% | 91.7% | 17/24 = 70.8% | 98.8% | 0.477 s (n=24) |
| real | gemini_live | 10 dB | 24 | 83.3% | 95.8% | 75.0% | 87.5% | 17/24 = 70.8% | 100.0% | 0.486 s (n=24) |
| real | gemini_live | 5 dB | 24 | 70.8% | 95.8% | 58.3% | 54.2% | 11/24 = 45.8% | 99.2% | 0.496 s (n=24) |
| real | gemini_live | 0 dB | 24 | 50.0% | 66.7% | 33.3% | 16.7% | 2/24 = 8.3% | 99.2% | 0.498 s (n=24) |

### Failed engine calls (not scored)

- gemini_flash: RuntimeError x 2 (for gemini_flash RuntimeError means the model returned no text at all)

## Worst failures

66 of 166 completed model results had at least one wrong field. The five with the most wrong fields:

- `garv-quiet-r09` / gemini_live / fan / 0 dB: wrong batch_no, machine, temperature_c, rejects; heard "56° 230°"; parsed {'batch_no': None, 'machine': None, 'temperature_c': None, 'rejects': None}
- `garv-quiet-r04` / gemini_live / fan / 0 dB: wrong batch_no, machine, temperature_c, rejects; heard "10 17 51 170° 5"; parsed {'batch_no': None, 'machine': None, 'temperature_c': None, 'rejects': None}
- `garv-quiet-r06` / gemini_live / motor / 0 dB: wrong batch_no, machine, temperature_c, rejects; heard "42 ओवन 178° 4 रिजेस"; parsed {'batch_no': None, 'machine': None, 'temperature_c': None, 'rejects': None}
- `garv-quiet-r04` / gemini_flash / fan / 0 dB: wrong batch_no, machine, temperature_c, rejects; heard "एच 17, ए 1 8, 177 डी, 8 बी"; parsed {'batch_no': None, 'machine': None, 'temperature_c': None, 'rejects': None}
- `garv-quiet-r06` / gemini_live / fan / 0 dB: wrong batch_no, machine, temperature_c, rejects; heard "4271178° 4°"; parsed {'batch_no': None, 'machine': None, 'temperature_c': None, 'rejects': None}

### Failures without synthetic noise (clean and real mixer)

These are not noise failures of the model alone; the transcript is shown so the parser can be judged separately.

- `garv-mixer-r09` / gemini_live / real: kitchen mixer grinder (unknown SNR): wrong rejects; heard "बैच 16 मशीन 3 230° नो रिजेक्ट"; parsed {'batch_no': 16, 'machine': 'Machine 3', 'temperature_c': 230, 'rejects': None}
- `garv-quiet-r06` / gemini_flash / clean: wrong batch_no; heard "एच 42 अवन 1 178 डिग्री 4 रिजेक्ट"; parsed {'batch_no': None, 'machine': 'Oven 1', 'temperature_c': 178, 'rejects': 4}
- `garv-quiet-r06` / gemini_live / clean: wrong batch_no, temperature_c; heard "H42 ओवन 1 178° 4 रिजेक्ट"; parsed {'batch_no': None, 'machine': 'Oven 1', 'temperature_c': None, 'rejects': 4}
- `garv-quiet-r09` / gemini_flash / clean: wrong rejects; heard "बैच 16 मशीन 3 230 डिग्री नो रिजेक्ट"; parsed {'batch_no': 16, 'machine': 'Machine 3', 'temperature_c': 230, 'rejects': None}
- `garv-quiet-r09` / gemini_live / clean: wrong rejects; heard "बैच 16 मशीन 3 230° नो रिजेक्ट।"; parsed {'batch_no': 16, 'machine': 'Machine 3', 'temperature_c': 230, 'rejects': None}

Noise files in completed results: `bench/noise/fan.wav`, `bench/noise/motor.wav`.

![All-fields-correct rate by SNR](img/noise_accuracy.png)

Each mixed result is one clip/noise/SNR/engine combination. Active speech uses 20 ms frames at least 1% power (10% amplitude, -20 dB) of the peak frame; the mixer scales noise against that active-part RMS and normalizes the combined signal to prevent clipping. "Clean" is the unmixed quiet recording (one call per clip per engine, not per noise).

Live latency is elapsed time from sending activity-end to the last input-transcription chunk. The service never set `finished`, so the adapter ends 1.5 s after the first model turn_complete; the clip is streamed at real-time pace first, so this excludes upload and is not end-to-end. The Live adapter discards required audio output. The bench streams audio at real-time pace over a fresh session per clip, so it does not include connection reuse.

Model references: [ADK Live model list](https://adk.dev/live/models/) lists gemini-3.8-live and its regional Vertex restriction; [Gemini 3.8 Flash](https://aistudio.google.com/docs/models/gemini-3.8-flash) documents audio input. Installed google-genai 3.7.0 `live.py` and `types.py` were checked for session, realtime input, transcription, WAV part and retry option shapes.

Live URL verification and the full worker flow remain separate release checks. See [bench instructions](../tools/noise_bench/README.md) and the [legacy prototype measurement](research/legacy-measurements.md).

## Dial check speed (5 Dec)

Real Gemini (`gemini-3.8-flash`, Vertex, global), local server, `ops/tools/dial_bench.py`, original photos (399 KB d10, 259 KB d07, 314 KB d03; 1600 px, quality 1). 5 Dec runs are small by design (about 20 vision calls).

| Version | Photo | Readings | Latencies |
|---|---|---|---|
| Before (new client per call, default thinking) | d10 x3 | 180, 175, 180 | 24.0, 33.8, 28.8 s |
| | d07 x2 | unreadable x2 (correct) | 13.2, 13.0 s |
| | d03 x2 | 200, 200 | 15.5, 14.2 s |
| After (shared client, thinking LOW, 2048 token cap, 25 s timeout) | d10 x2 | unreadable, then a 25 s timeout (502 before the timeout was classified) | 14.1 s, 25.5 s |
| | d03 x3 | unreadable, 195, 200 | 16.7, 14.8, 8.1 s |
| | d07 x1 | unreadable (correct) | 5.4 s |

Median over successful calls: before 15.5 s (all 7 calls), after about 11 s (4 calls). `MINIMAL` thinking is rejected by this model ("Thinking level is unsupported"), so `LOW` is the lowest level. With a 512 token cap the JSON was cut off (thinking counts against the cap), hence 2048. A no-thinking-config control run was also slow (20-28 s, one 504, one 502), so Vertex latency itself varies a lot between runs; the sample is too small to claim a clear speed-up.

Accuracy: with `LOW` thinking d10 gave one "unreadable" in 2 and d03 one "unreadable" in 3, where before all five were readable. This may be noise but it points the wrong way, so the 1280 px photo variant was NOT tried and STILL_SIDE stays 1600; only JPEG quality moved to 0.85. Because the wait is long and unpredictable, the screen now shows a progress line with a seconds counter, and a 25 s server timeout (504) shows "Dial check timed out. Take the photo again."
