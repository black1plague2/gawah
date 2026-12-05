# Gawah narrated demo: spoken script

English narrator: Google prebuilt **Kore**, `gemini-3.8-flash-tts`, Vertex AI `global`, ADC. One narrator and the same source recording across all four main styles. Main runtime 112 s; short 60 s; vertical teaser 25 s. All timings below are output timecodes. Narration segments were measured after synthesis; pauses are deliberate and words must never be clipped to fit.

## Source ledger

| Claim | Verified source |
|---|---|
| Worker confirmation alone authorizes save; no discards | `ops/lanes/FINAL-VERDICT.md`, guard staging gate |
| Dial independently read, mismatch requires review, d10+r14 reliable | `ops/lanes/STATUS.md`, 5 Dec dial bench and release smoke |
| Review is a new sealed decision preserving the original; SHA-256 chain | `README.md`, `ops/lanes/FINAL-VERDICT.md` review gate |
| Owner Analyst reads saved records; savings are modeled | `README.md` owner and Measured sections |
| Mixer grinder 11/12, one speaker, factory floor unproven | `README.md` Measured |
| ADK + Gemini Live + independent Gemini vision on Vertex ADC | `README.md`, latest release checks in `ops/lanes/STATUS.md` |

## Verified voice and API

- [Official Gemini 3.8 Flash TTS model and current Python request](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/gemini/3-8-flash-tts): model ID, global region, `speech_metadata.style`, `voice_config.voice`, complete WAV inline data. Checked 5 Dec 2026; real synthesis succeeded with ADC.
- Installed `google-genai==3.7.0`: `types.py:1632` SpeechMetadata, `:5971` VoiceConfig.voice, `:6053` SpeechConfig, `:2841` Part.from_bytes; `models.py:6054` generate_content. Authentication uses default `genai.Client()` with documented Vertex environment settings.
- [Google TTS documentation](https://docs.cloud.google.com/text-to-speech/docs/gemini-tts) distinguishes the newer 3.8 WAV API from earlier 2.5 raw PCM examples. No third-party voice service or real-person voice cloning.

## Pronunciation ledger

| Term | Direction |
|---|---|
| Gawah / गवाह | guh-vaah, Hindi word for witness |
| Haan / हाँ | long aa; the worker confirmation |
| ADK | Spoken out as Google's Agent Development Kit |
| SHA-256 | Spoken SHA two fifty six |
| Tagline | बोलो। दिखाओ। गवाह है। / Bolo. Dikhao. Gawah hai. |

## Narration timecodes

### Main

| Start-end | Line |
|---|---|
| 00:00.000 - 00:06.280 | On a factory floor, a spoken number can get lost between the machine and the register. Meet Gawah. |
| 00:08.000 - 00:11.400 | Hold to speak. Gawah reads the draft back. |
| 00:25.000 - 00:32.960 | A Haan tap, or a plain spoken yes, saves the checked draft. A no discards it. The model cannot confirm for the worker. |
| 00:34.000 - 00:45.600 | Now the worker says two hundred and ten. The dial photo is read independently, without that spoken number. The mismatch sends the record to Needs review. We've cut the wait. |
| 00:47.000 - 00:57.440 | The supervisor chooses the dial reading. That decision is sealed as a new review, preserving the original record. The register keeps both in a SHA two fifty six chain. |
| 00:59.000 - 01:10.200 | Ask Gawah answers the owner's question from saved records, with figures and the tools used. The dashboard also models potential savings. Those savings are assumptions, not measured results. |
| 01:13.000 - 01:22.280 | Here's a separate local tamper test. Change a saved temperature behind the app, and the seal check reports the break. The history is tamper evident. |
| 01:24.000 - 01:31.840 | Beside a mixer grinder, eleven of twelve scripted lines were fully correct. One speaker; a real factory floor remains unproven. |
| 01:33.000 - 01:43.120 | Underneath: Gemini Live through Google's Agent Development Kit, independent Gemini vision, and an owner analyst, all on Vertex AI with Application Default Credentials. |
| 01:45.000 - 01:48.480 | बोलो। दिखाओ। गवाह है। |

### Short

| Start-end | Line |
|---|---|
| 00:00.000 - 00:05.680 | Gawah turns a Hindi production log into a checked, witnessed record. Hold to speak. |
| 00:18.000 - 00:22.920 | Hear the read-back, then tap Haan. Only the worker can confirm the draft. |
| 00:25.000 - 00:31.520 | A dial photo is read without the spoken temperature. A mismatch needs a supervisor's review. The wait is cut. |
| 00:34.000 - 00:39.320 | The supervisor's decision becomes a new sealed review. The original record stays intact. |
| 00:42.000 - 00:47.360 | Ask Gawah answers from saved records. A separate local tamper test breaks the seal. |
| 00:49.000 - 00:56.760 | Gemini Live, Google's Agent Development Kit, and vision on Vertex AI. बोलो। दिखाओ। गवाह है। |

### Teaser

| Start-end | Line |
|---|---|
| 00:00.000–00:04.080 | Say it in Hindi. Hear it back. Haan saves. |
| 00:13.000–00:18.640 | Show the dial. A mismatch needs review. A sealed decision preserves the original. |
| 00:20.000–00:23.240 | बोलो। दिखाओ। गवाह है। |

## Original Hindi audio and English captions

Keep the recorded worker and Live read-back. Let the first exchange play in the clear; duck original audio only when narration overlaps. The source lines are verified in external `voice/lines.json`; confirm the captured read-back from the actual final audio during QA.

| Output window | Audible source | English caption |
|---|---|---|
| Main 00:12–00:25; short 00:07–00:19.766; teaser 00:00–00:13 | Worker r01: बैच चौदह, ओवन दो, एक सौ अस्सी डिग्री, तीन रिजेक्ट | Batch 14. Oven 2. 180 degrees. 3 rejects. |
| Within the same window, following worker | Live: बैच चौदह, ओवन दो, एक सौ अस्सी डिग्री, तीन रिजेक्ट, सही है? | Batch 14. Oven 2. 180 degrees. 3 rejects. Is that correct? |
| Main witness beat, starting 00:34 | Worker r14: बैच पच्चीस, ओवन दो, दो सौ दस डिग्री, दो रिजेक्ट | Batch 25. Oven 2. 210 degrees. 2 rejects. |
| Following r14 | Live: बैच पच्चीस, ओवन दो, दो सौ दस डिग्री, दो रिजेक्ट। सही है? | Batch 25. Oven 2. 210 degrees. 2 rejects. Is that correct? |
| Main 01:45; short approximately 00:54; teaser00:20 | Narrated Hindi tagline | Say it. Show it. Gawah is your witness. |

The Haan save in the recording is a screen tap. The original two Live read-backs were separately extracted and transcribed by Gemini on Vertex: 5.910 s and 5.880 s. Both contain the expected values and confirmation question, with no saved acknowledgement or clipped words reported. The actual dial observation was 175 degrees against spoken 210; it is shown on screen, not spoken by Live.

The teaser preserves the full first worker clip at 00:00–00:06.656, ducked under the opening narration, then the two original Live read-back chunks at 00:06.776–00:07.406 and 00:07.486–00:12.766. Main places that worker at 00:12 and its read-back at 00:18.776–00:24.766. Short places the worker at 00:07 and its read-back at 00:13.776–00:19.766, ducking the original speech when the confirmation narration starts at 00:18. The caption-only backup intentionally omits the English narration and retains the original Hindi speech; its transcript check uses those Hindi lines as the expected audio.

## Inspection record

Generated segments are complete WAV files, checked for nonzero frames and measured against their slots. A machine audition of narration with long silence removed reported a consistent clear Indian English voice, no clipping or audio glitches, and uncertain emphasis on Needs review. It described SHA pronounced as "shah" rather than spelling the letters; that is a pronunciation preference and remains intelligible. This is machine-only review. Direct human listening remains unrun.

Final-audio transcription is intentionally blind: Gemini receives the exported WAV and transcribes it before a deterministic word diff. Extra Hindi worker/read-back words and numeral formatting need manual reconciliation of that diff; a similarity score never proves completeness. One narration-only audition hallucinated Hindi in a verified all-zero silence gap, so final verification must also compare the actual spoken source segments. Machine transcription does not prove perceptual naturalness.
