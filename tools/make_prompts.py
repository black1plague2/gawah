"""Make the worker app's five spoken prompts with Gemini text-to-speech.

    python tools/make_prompts.py [--voice Kore] [--model gemini-2.5-flash-preview-tts] [--out web/worker/audio]

Run this by hand, once, after the voices are approved. Tests never run it.
It signs in with Application Default Credentials through Vertex AI, the same way server/agents does:
no API key is read or needed. Files land in web/worker/audio/*.wav, which .gitignore keeps out of commits.
"""
import argparse
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = ROOT / "web" / "worker" / "audio"
DEFAULT_MODEL = "gemini-2.5-flash-preview-tts"
DEFAULT_VOICE = "Kore"
SAMPLE_RATE = 24000  # Gemini TTS returns 16-bit mono PCM at 24 kHz

# key -> the Hindi sentence spoken. The keys match PROMPT_KEYS in server/worker/routes.py.
PROMPTS = {
    "boliye": "बोलिए",
    "phir_se_boliye": "फिर से बोलिए",
    "save_ho_gaya": "सेव हो गया",
    "abhi_nahi_bheja": "अभी नहीं भेजा, नेट आने पर भेज देंगे",
    "photo_lijiye": "फोटो लीजिए",
}


def write_wav(path: Path, pcm: bytes) -> None:
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(SAMPLE_RATE)
        f.writeframes(pcm)


def make_client():
    """One Vertex client on ADC, as server/agents/witness.py builds it (project and
    location come from the environment)."""
    from google import genai
    return genai.Client(vertexai=True)


def speak(client, model: str, voice: str, text: str) -> bytes:
    from google.genai import types
    response = client.models.generate_content(
        model=model,
        contents=f"Say clearly and calmly, in Hindi, in a friendly factory-floor voice: {text}",
        config=types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice))),
        ),
    )
    return response.candidates[0].content.parts[0].inline_data.data


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--voice", default=DEFAULT_VOICE)
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--only", choices=sorted(PROMPTS), nargs="*", help="make just these prompts")
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    client = make_client()
    for key in args.only or PROMPTS:
        target = args.out / f"{key}.wav"
        write_wav(target, speak(client, args.model, args.voice, PROMPTS[key]))
        print(f"wrote {target}")
    print("Listen to all five before anyone relies on them. They are ignored by git until approved.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
