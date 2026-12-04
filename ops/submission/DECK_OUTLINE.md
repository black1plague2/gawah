# Gawah deck outline (10 slides)

Use only if Hack2skill asks for a deck. Text below is the exact slide text. Brackets are filled on Sunday. Speaker note lines are not on the slide.

---

## Slide 1. Title
**Gawah**
Bolo. Dikhao. Gawah hai.
A Hindi voice logbook for small factories, built on Gemini Live and ADK.
Garv Bansal | Build with Google Gemini
[LIVE URL]

## Slide 2. The problem
**Paper registers nobody trusts**
- Operators write numbers late, or copy them.
- Supervisors compile by hand: up to 4 hours a shift (L2L 2025).
- Logging and reporting eat 21 minutes per shift (OFS).
- Owners cannot tell which numbers are real.

## Slide 3. Why now, and the gap
**Compliance is arriving. The tools are not**
- Revised Schedule M applies to MSME pharma from 1 Jan 2026 (about 8,500 units).
- FSSAI licences require daily production records.
- 10.26 crore Udyam registrations.
- Global tools are English-first and priced for large plants. Indian voice AI serves banking. We found no Indian product for voice production logging with a dial photo check.

## Slide 4. How it works
**Bolo. Dikhao. Gawah hai.**
1. **Bolo:** hold to talk, speak the record in Hindi.
2. **Read-back:** Gawah repeats it. The worker says "haan".
3. **Dikhao:** attach a photo of the dial. Camera and voice must agree.
4. **Gawah hai:** the row is sealed. Edit it later and the seal breaks.

## Slide 5. Live demo
**Operator phone + owner dashboard**
[SCREENSHOT: /demo split view]
Video: [VIDEO URL] (about 105 seconds)
Hindi log, read-back, haan. Dial mismatch. Downtime by voice. Tamper test.

## Slide 6. Built on Gemini
- **Gemini Live native audio:** Hindi speech in and out, push-to-talk, barge-in.
- **ADK `run_live` agent:** tools to propose, save, log downtime, check the dial. A guard callback blocks saving without "haan".
- **Gemini Flash vision:** reads the dial as structured JSON.
- **Vertex AI on Cloud Run:** server-side auth, no keys in the browser.
Numbers are checked by a rule parser, not left to the model's memory.

## Slide 7. Architecture
[MERMAID DIAGRAM from SUBMISSION_TEXT.md, exported as an image]
Worker phone > FastAPI on Cloud Run > ADK agent > Gemini Live / Rule parser / Flash vision > Hash-chained database > Owner dashboard

## Slide 8. Tested in noise
**Accuracy by noise level**
[NOISE CHART: 20 / 10 / 5 / 0 dB]
[ACCURACY TABLE]
Real recordings with mixer-grinder noise: 11 of 12 records fully right; not a factory floor (early test, 4 Dec, before integration)
What failed: "nau" (nine) heard as "no" in 2 of 42 clips, and the word "batch" lost in 3 of 22 quiet clips (early test, 4 Dec, before integration)
Mixed-noise clips are a proxy. Real-floor numbers are reported separately.

## Slide 9. What it is worth
**Savings model: A + B + C + D**
A scrap avoided, B downtime recovered, C logging time, D supervisor time. Every input editable. Shown at 0.5x and 2x.
- Bakery example: about Rs 27,500 per month [CONFIRM FROM APP]
- Moulding example (10 machines): about Rs 87,000 per month [CONFIRM FROM APP]
These are modelled from cited benchmarks and stated assumptions. Not measured yet.

## Slide 10. Roadmap and what is not proven
**Next**
WhatsApp | Offline Gemma | Shift handover | Drift predictor | Worker-to-owner relay | SOP coach | Gemini Enterprise registration

**Not proven yet**
- No real-factory pilot. Next step: 2 weeks of paper vs 2 weeks of Gawah.
- The dial check shows disagreement, not truth. The seal shows edits, not truth.
- Hindi and Hinglish tested; other languages are beta.

Bolo. Dikhao. Gawah hai.
