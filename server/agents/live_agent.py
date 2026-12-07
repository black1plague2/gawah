"""One Live agent; the runner factory is the offline conversation test seam."""
import functools
import os
from pathlib import Path

from google.adk.agents import LlmAgent
from google.adk.agents.run_config import RunConfig, StreamingMode
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.models import Gemini
from google.adk.tools import FunctionTool
from google.genai import types

from .. import config
from ..registers import voice as register_voice

APP_NAME = "gawah_live"


def live_model():
    """ADK constructs the Vertex client with a Live-only region and ADC."""
    return Gemini(model=os.environ.get("GAWAH_LIVE_MODEL", "gemini-3.8-live"),
                  client_kwargs={"location": os.environ.get("GAWAH_LIVE_LOCATION", "us-central1").strip() or "us-central1",
                                 "vertexai": True})


def build_run_config(station: dict, lang: str = "hi", template=None) -> RunConfig:
    """`template` is the station's register when it is not the original production one; its field names, units
    and choices become the speech hints."""
    pack = config.get_lang(lang)
    if template is not None:
        terms = register_voice.vocabulary(template, station)
        terms += [word for words in pack["keywords"].values() for word in words]
    else:
        terms = [m["name"] for m in station["machines"]]
        terms += [word for words in station["machine_aliases"].values() for word in words]
        terms += [word for words in pack["keywords"].values() for word in words]
        terms += ["batch", "reject", "degree"]
    terms += [word for words in pack["numbers"]["words"].values() for word in words.split()]
    return RunConfig(
        streaming_mode=StreamingMode.BIDI,
        response_modalities=[types.Modality.AUDIO],
        speech_config=types.SpeechConfig(language_code=pack["locale"]),
        input_audio_transcription=types.AudioTranscriptionConfig(
            custom_vocabulary=list(dict.fromkeys(terms))[:100]),
        output_audio_transcription=types.AudioTranscriptionConfig(),
        realtime_input_config=types.RealtimeInputConfig(
            automatic_activity_detection=types.AutomaticActivityDetection(disabled=True)),
        session_resumption=types.SessionResumptionConfig(transparent=True) if config.live_video_enabled() else None,
        context_window_compression=types.ContextWindowCompressionConfig(
            sliding_window=types.SlidingWindow()) if config.live_video_enabled() else None,
    )


def _described(function, text: str):
    """The same tool under the same name with a different description, so the model sees this register."""
    @functools.wraps(function)
    def wrapper(*args, **kwargs):
        return function(*args, **kwargs)

    wrapper.__doc__ = text
    return wrapper


def build_runner(*, model=None, runner_factory=None, template=None, station=None):
    """Build without opening a connection. Tests may replace the model or runner. With a register `template`
    (and its `station`) the instructions and the propose_record description list that register's fields."""
    from .guards import before_tool_callback
    from .tools import propose_record, confirm, save_record, log_downtime, check_dial, shift_status

    if template is not None:
        propose_record = _described(propose_record, (
            "Read the worker's exact words into this station's register. Pass every number and word as said; the "
            "server finds the values. Returns the question to ask or the read-back to speak.\n\n"
            + register_voice.instruction_block(template, station)))
    functions = [propose_record, confirm, save_record, log_downtime, check_dial, shift_status]
    adk_tools = []
    for function in functions:
        tool = FunctionTool(function)
        tool.behavior = types.Behavior.NON_BLOCKING
        tool.response_scheduling = types.FunctionResponseScheduling.WHEN_IDLE
        adk_tools.append(tool)
    agent = LlmAgent(
        name=APP_NAME,
        model=model or live_model(),
        instruction=instruction(template, station),
        tools=adk_tools,
        before_tool_callback=before_tool_callback,
    )
    return (runner_factory or Runner)(
        app_name=APP_NAME, agent=agent, session_service=InMemorySessionService())


def instruction(template=None, station=None) -> str:
    """The Live prompt; the camera rule is added only when dial view is on. A register adds its field list."""
    prompts = Path(__file__).with_name("prompts")
    if template is not None:
        text = (prompts.joinpath("live_register.md").read_text(encoding="utf-8") + "\n"
                + register_voice.instruction_block(template, station) + "\n")
    else:
        text = prompts.joinpath("live_hi.md").read_text(encoding="utf-8")
    if config.live_video_enabled():
        text += "\n" + prompts.joinpath("live_video.md").read_text(encoding="utf-8")
    return text


def vertex_ready() -> bool:
    """Use the startup ADC cache, refusing the SDK's conflicting backend override."""
    enterprise = os.environ.get("GOOGLE_GENAI_USE_ENTERPRISE")
    return config.live_configured() and (
        enterprise is None or enterprise.lower() in {"true", "1"})
