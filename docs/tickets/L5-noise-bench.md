# L5: Measure record accuracy as factory noise rises

**What to build:** Reproduce a noise experiment from a known speech corpus through transcription and the production parser, then publish field accuracy, all-correct rate and latency without confusing synthetic clips with real floor recordings.

**Blocked by:** Audited L0 with parser/data moves and installed Gemini dependencies. L3 blocks only the optional downtime scoring extension; production record scoring can start independently.

**Status:** blocked-by-L0

**Ownership:** Noise-bench package/CLI/readme, bench data and manifest, recording script, tests, measurements document and generated report chart. Respect the brief's audio-size policy; coordinate any dependency addition with the integrator.

- [ ] A manifest describes the five existing sample clips, reference transcripts/languages and expected production fields. A real-recording folder/CSV convention and 30-line Hindi/Hinglish/English script are ready for Garv.
- [ ] Synthetic motor hum, fan, impact clatter and compressor noise are generated reproducibly, and user-provided real noise WAVs are accepted.
- [ ] The mixer writes 16 kHz mono PCM at 20/10/5/0 dB using speech-active RMS. Unit tests measure each target SNR within 0.5 dB.
- [ ] Live and Flash transcription adapters share one small interface, use Vertex ADC, and skip clearly when unconfigured. Installed genai API names and any modality limits are verified and cited.
- [ ] Scoring uses the existing parser, reports exact accuracy per field, all-fields-correct per utterance and WER, plus Live latency measured from activity-end to final transcription.
- [ ] The CLI supports engine/SNR selection, limit, hard maximum call count, dry run and resume-safe result caching. Tests use a fake engine and no network or credentials.
- [ ] `run --engines fake --snr 20,0` and report generation work end to end. The report contains engine-by-SNR tables and a chart, explicitly labels synthetic voices and identifies real recordings.
- [ ] The full suite is green; model-backed measurements and real floor data remain clearly distinguished from offline validation.

**Integration edges:** Consume L0 parser and samples rather than copying parsing logic. Add downtime scoring only after L3's public parser is integrated. L4 can link measured results once a report exists; fake-engine output is pipeline evidence, not model accuracy evidence.
