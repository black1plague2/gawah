"""ADC-only narration and final-audio transcription for the narrated demo.

Run with the shared app Python (google-genai 3.7.0), never an API key:
  python ops/video/narration.py generate --out <external folder>/voiceover
  python ops/video/narration.py inspect <final.wav> --cut main --out <report.json>

Verified 5 Dec 2026: https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/gemini/3-8-flash-tts
uses speech_metadata.style, voice_config.voice, and complete WAV inline data.
Installed types.py supports those fields. genai.Client() uses Vertex environment
defaults and ADC; no application or credential files are opened by this tool.
"""
import argparse
import difflib
import io
import json
import os
import re
import wave
from pathlib import Path

MODEL = "gemini-3.8-flash-tts"
VOICE = "Kore"
TAGLINE = "बोलो। दिखाओ। गवाह है।"
TAGLINE_CAPTION = "Say it. Show it. Gawah is your witness."
ORIGINAL_HINDI = (
    "बैच चौदह, ओवन दो, एक सौ अस्सी डिग्री, तीन रिजेक्ट। "
    "बैच चौदह, ओवन दो, एक सौ अस्सी डिग्री, तीन रिजेक्ट, सही है? "
    "बैच पच्चीस, ओवन दो, दो सौ दस डिग्री, दो रिजेक्ट। "
    "बैच पच्चीस, ओवन दो, दो सौ दस डिग्री, दो रिजेक्ट। सही है?"
)
STYLE = ("Warm, clear conversational English with a natural Indian accent. "
         "Calm product demonstration, about 165 words per minute, concise pauses. "
         "Read exactly the supplied text. Gawah is pronounced guh-vaah; Haan is haan. "
         "Keep the same voice and delivery for every segment.")

# The first worker and Live read-back have a deliberately clear 12-25 s window.
# Durations are ceilings, never requests to truncate generated speech.
CUTS = {
    "main": [
        ("intro", 0, 7.7, "On a factory floor, a spoken number can get lost between the machine and the register. Meet Gawah."),
        ("live", 8, 3.7, "Hold to speak. Gawah reads the draft back."),
        ("confirm", 25, 8.7, "A Haan tap, or a plain spoken yes, saves the checked draft. A no discards it. The model cannot confirm for the worker."),
        ("witness", 34, 12.7, "Now the worker says two hundred and ten. The dial photo is read independently, without that spoken number. The mismatch sends the record to Needs review. We've cut the wait."),
        ("review", 47, 11.7, "The supervisor chooses the dial reading. That decision is sealed as a new review, preserving the original record. The register keeps both in a SHA two fifty six chain."),
        ("ask", 59, 13.7, "Ask Gawah answers the owner's question from saved records, with figures and the tools used. The dashboard also models potential savings. Those savings are assumptions, not measured results."),
        ("tamper", 73, 10.7, "Here's a separate local tamper test. Change a saved temperature behind the app, and the seal check reports the break. The history is tamper evident."),
        ("noise", 84, 8.7, "Beside a mixer grinder, eleven of twelve scripted lines were fully correct. One speaker; a real factory floor remains unproven."),
        ("architecture", 93, 11.7, "Underneath: Gemini Live through Google's Agent Development Kit, independent Gemini vision, and an owner analyst, all on Vertex AI with Application Default Credentials."),
        ("tagline", 105, 6.7, "बोलो। दिखाओ। गवाह है।"),
    ],
    "short": [
        ("intro", 0, 6.7, "Gawah turns a Hindi production log into a checked, witnessed record. Hold to speak."),
        ("confirm", 18, 6.7, "Hear the read-back, then tap Haan. Only the worker can confirm the draft."),
        ("witness", 25, 8.7, "A dial photo is read without the spoken temperature. A mismatch needs a supervisor's review. The wait is cut."),
        ("review", 34, 7.7, "The supervisor's decision becomes a new sealed review. The original record stays intact."),
        ("ask", 42, 6.7, "Ask Gawah answers from saved records. A separate local tamper test breaks the seal."),
        ("architecture", 49, 10.7, "Gemini Live, Google's Agent Development Kit, and vision on Vertex AI. बोलो। दिखाओ। गवाह है।"),
    ],
    "teaser": [
        ("intro", 0, 4.7, "Say it in Hindi. Hear it back. Haan saves."),
        ("witness", 13, 6.7, "Show the dial. A mismatch needs review. A sealed decision preserves the original."),
        ("tagline", 20, 4.7, "बोलो। दिखाओ। गवाह है।"),
    ],
}


def vertex_client():
    """One explicit ADC startup check; never accept a key-backed client."""
    import google.auth
    from google import genai
    if os.getenv("GOOGLE_GENAI_USE_VERTEXAI", "").upper() != "TRUE":
        raise RuntimeError("Set GOOGLE_GENAI_USE_VERTEXAI=TRUE for Vertex ADC")
    if not os.getenv("GOOGLE_CLOUD_PROJECT") or not os.getenv("GOOGLE_CLOUD_LOCATION"):
        raise RuntimeError("Set GOOGLE_CLOUD_PROJECT and GOOGLE_CLOUD_LOCATION")
    if os.getenv("GAWAH_GEMINI_LOCATION"):
        os.environ["GOOGLE_CLOUD_LOCATION"] = os.environ["GAWAH_GEMINI_LOCATION"]
    google.auth.default()
    client = genai.Client()
    if not client.vertexai:
        raise RuntimeError("Google client is not using Vertex AI")
    return client


def synthesize(client, text, destination):
    """Write complete WAV data returned by current Gemini TTS; return duration."""
    response = client.models.generate_content(
        model=MODEL,
        contents=[{"role": "user", "parts": [{"text": text, "speech_metadata": {"style": STYLE}}]}],
        config={"response_modalities": ["AUDIO"], "speech_config": {"voice_config": {"voice": VOICE}}},
    )
    chunks = [p.inline_data.data for c in response.candidates or []
              for p in c.content.parts or [] if p.inline_data and p.inline_data.data]
    if len(chunks) != 1:
        raise ValueError("Expected one complete WAV response, refusing ambiguous audio")
    data = chunks[0]
    with wave.open(io.BytesIO(data), "rb") as wav:
        if wav.getnframes() == 0:
            raise ValueError("TTS returned empty audio")
        duration = wav.getnframes() / wav.getframerate()
    Path(destination).write_bytes(data)
    return duration


def generate(out, client, cuts=None):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    manifest_path = out / "manifest.json"
    previous = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    manifest = {"voice": VOICE, "model": MODEL, "sample_rate": 24000, "cuts": dict(previous.get("cuts", {}))}
    for cut, lines in CUTS.items():
        if cuts and cut not in cuts:
            continue
        manifest["cuts"][cut] = []
        for name, start, ceiling, text in lines:
            filename = f"{cut}-{name}.wav"
            dst = out / filename
            cached = next((it for it in previous.get("cuts", {}).get(cut, []) if it["id"] == name), {})
            if (dst.exists() and cached.get("text") == text
                    and previous.get("model") == MODEL and previous.get("voice") == VOICE):
                with wave.open(str(dst)) as wav:
                    duration = wav.getnframes() / wav.getframerate()
            else:
                duration = synthesize(client, text, dst)
            item = dict(id=name, start=start, text=text,
                        display_text=text.replace(TAGLINE, TAGLINE_CAPTION).replace("SHA two fifty six", "SHA-256"), file=filename,
                        duration=round(duration, 3), slot=ceiling)
            manifest["cuts"][cut].append(item)
            print(f"{cut}/{name}: {duration:.3f}s / {ceiling:.1f}s", flush=True)
            (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
            if duration > ceiling:
                raise ValueError(f"{filename} exceeds slot by {duration-ceiling:.2f}s; shorten copy, never clip words")
    return manifest


def compare_transcript(expected, actual):
    """A reproducible text diff, not a claim of perceptual voice quality."""
    norm = lambda s: re.findall(r"[\w]+", s.casefold(), flags=re.UNICODE)
    e, a = norm(expected), norm(actual)
    matcher = difflib.SequenceMatcher(None, e, a, autojunk=False)
    return {"word_similarity": round(matcher.ratio(), 4),
            "differences": [{"kind": tag, "expected": " ".join(e[i:j]), "heard": " ".join(a[k:l])}
                            for tag, i, j, k, l in matcher.get_opcodes() if tag != "equal"]}


def inspect(audio, cut, out, client):
    """Transcribe actual final audio blind, then diff; preserve all Hindi speech."""
    from google.genai import types
    data = Path(audio).read_bytes()
    response = client.models.generate_content(
        model="gemini-3.8-flash",
        contents=[types.Part.from_bytes(data=data, mime_type="audio/wav"),
                  "Transcribe all audible speech verbatim in chronological order. Include English and Hindi speakers. "
                  "Write Hindi in Devanagari. Include no headings, timestamps, explanations, or inferred words. "
                  "If speech is masked or clipped, put [unclear] at that point."],
        config={"temperature": 0},
    )
    heard = response.text or ""
    expected = ORIGINAL_HINDI if cut == "backup" else " ".join(row[3] for row in CUTS[cut])
    report = dict(audio=str(audio), cut=cut, model="gemini-3.8-flash", transcript=heard,
                  expected_narration="" if cut == "backup" else expected,
                  expected_original_speech=ORIGINAL_HINDI if cut == "backup" else None,
                  intentional_narration_absence=cut == "backup", **compare_transcript(expected, heard),
                  listening_review="Naturalness, joins and pronunciation require direct listening; transcription alone cannot approve them.")
    Path(out).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    gen = sub.add_parser("generate")
    gen.add_argument("--out", required=True)
    gen.add_argument("--cuts", help="comma-separated cut names")
    check = sub.add_parser("inspect")
    check.add_argument("audio")
    check.add_argument("--cut", choices=[*CUTS, "backup"], required=True)
    check.add_argument("--out", required=True)
    args = parser.parse_args()
    client = vertex_client()
    try:
        if args.command == "generate":
            generate(args.out, client, args.cuts.split(",") if args.cuts else None)
        else:
            report = inspect(args.audio, args.cut, args.out, client)
            print(f"Transcription written: word similarity {report['word_similarity']}; inspect differences manually")
    finally:
        client.close()


if __name__ == "__main__":
    main()
