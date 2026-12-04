"""Vertex transcription adapters with one request/session per transcribe call.

Verified against google-genai 3.7.0 installed source: live.py AsyncLive.connect,
AsyncSession.send_realtime_input/receive; types.py LiveConnectConfig,
AudioTranscriptionConfig, Transcription.finished, HttpRetryOptions.attempts,
Part.from_bytes and GenerateContentConfig. Input transcription is independent
of model turns, so a turn_complete alone cannot finalize the transcript.
Models: https://adk.dev/live/models/ and
https://aistudio.google.com/docs/models/gemini-3.8-flash.
Live requests AUDIO output for compatibility and discards generated audio.
"""
import asyncio
import io
import os
import time
import wave

from google import genai
from google.genai import types

from server import config


class EngineUnavailable(RuntimeError):
    """The process cannot safely use the required Vertex ADC configuration."""


def _client():
    # Check presence only: never inspect or expose key values.
    if any(name in os.environ for name in ("GOOGLE_API_KEY", "GEMINI_API_KEY")):
        raise EngineUnavailable("Remove API-key environment variables; this bench requires Vertex ADC.")
    enterprise = os.environ.get("GOOGLE_GENAI_USE_ENTERPRISE")
    if enterprise is not None and enterprise.lower() not in ("true", "1"):
        raise EngineUnavailable("GOOGLE_GENAI_USE_ENTERPRISE conflicts with Vertex ADC.")
    if not config.live_configured():
        raise EngineUnavailable("Vertex ADC unavailable: set Vertex flag, project and location, then configure ADC.")
    return genai.Client(http_options=types.HttpOptions(
        timeout=90000, retry_options=types.HttpRetryOptions(attempts=1)))


def _pcm(pcm):
    if not isinstance(pcm, bytes) or not pcm or len(pcm) % 2:
        raise ValueError("Audio must be nonempty mono PCM16 LE at 16 kHz.")


def _wav(pcm):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        wav.writeframes(pcm)
    return buffer.getvalue()


class GeminiFlash:
    name = "gemini_flash"

    def __init__(self, client=None, model="gemini-3.8-flash"):
        self.client = client if client is not None else _client()
        self.model = model
        self.latency_s = None

    def transcribe(self, pcm16_16k: bytes, lang: str) -> str:
        _pcm(pcm16_16k)
        response = self.client.models.generate_content(
            model=self.model,
            contents=[
                f"Transcribe the recording verbatim. Language hint: {lang}. "
                "Return only the words spoken, preserving languages and numbers. "
                "Return an empty string for silence.",
                types.Part.from_bytes(data=_wav(pcm16_16k), mime_type="audio/wav"),
            ],
            config=types.GenerateContentConfig(
                temperature=0,
                http_options=types.HttpOptions(retry_options=types.HttpRetryOptions(attempts=1)),
                automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            ),
        )
        if response.text is None:
            raise RuntimeError("Flash returned no transcript.")
        return response.text.strip()


class GeminiLive:
    name = "gemini_live"

    def __init__(self, client=None, model="gemini-3.8-live", timeout_s=90, grace_s=1.5):
        location = (os.environ.get("GAWAH_GEMINI_LOCATION", "").strip()
                    or os.environ.get("GOOGLE_CLOUD_LOCATION", "").strip())
        if client is None and location.lower() == "global":
            raise EngineUnavailable("Gemini Live requires a regional Vertex location, such as us-central1.")
        self.client = client if client is not None else _client()
        self.model = model
        self.timeout_s = timeout_s
        self.grace_s = grace_s
        self.latency_s = None

    def transcribe(self, pcm16_16k: bytes, lang: str) -> str:
        _pcm(pcm16_16k)
        self.latency_s = None
        return asyncio.run(self._transcribe(pcm16_16k, lang))

    async def _transcribe(self, pcm, lang):
        live_config = types.LiveConnectConfig(
            response_modalities=[types.Modality.AUDIO],
            input_audio_transcription=types.AudioTranscriptionConfig(),
            realtime_input_config=types.RealtimeInputConfig(
                automatic_activity_detection=types.AutomaticActivityDetection(disabled=True)),
            system_instruction=(
                f"Listen to the factory production utterance in {lang}. "
                "Always acknowledge each utterance briefly."),
        )
        async with asyncio.timeout(self.timeout_s):
            async with self.client.aio.live.connect(model=self.model, config=live_config) as session:
                ended_at = None
                final_at = None
                pieces = []

                async def send():
                    nonlocal ended_at
                    await session.send_realtime_input(activity_start=types.ActivityStart())
                    for offset in range(0, len(pcm), 640):
                        chunk = pcm[offset:offset + 640]
                        await session.send_realtime_input(audio=types.Blob(
                            data=chunk, mime_type="audio/pcm;rate=16000"))
                        await asyncio.sleep(len(chunk) / 32000)
                    ended_at = time.perf_counter()
                    await session.send_realtime_input(activity_end=types.ActivityEnd())

                async def receive():
                    # Verified live (gemini-3.8-live, Vertex us-central1): input transcription
                    # arrives as chunks and `finished` is never set. After the first model
                    # turn_complete, wait grace_s for stragglers, then take the last chunk time.
                    nonlocal final_at
                    loop = asyncio.get_running_loop()
                    last_piece_at = None
                    try:
                        async with asyncio.timeout(None) as grace:
                            while True:
                                async for message in session.receive():
                                    content = message.server_content
                                    if content is None:
                                        continue
                                    transcript = content.input_transcription
                                    if transcript is not None:
                                        if transcript.text:
                                            pieces.append(transcript.text)
                                            last_piece_at = time.perf_counter()
                                            if grace.when() is not None:
                                                grace.reschedule(loop.time() + self.grace_s)
                                        if transcript.finished:
                                            final_at = time.perf_counter()
                                            return
                                    if content.turn_complete and pieces and grace.when() is None:
                                        grace.reschedule(loop.time() + self.grace_s)
                                # receive() ends at a model turn; transcription can arrive later.
                                await asyncio.sleep(0)
                    except TimeoutError:
                        final_at = last_piece_at

                async with asyncio.TaskGroup() as tasks:
                    tasks.create_task(send())
                    tasks.create_task(receive())
                # A final marker preceding activity_end cannot provide this latency.
                if final_at is not None and ended_at is not None and final_at >= ended_at:
                    self.latency_s = final_at - ended_at
                return "".join(pieces).strip()
