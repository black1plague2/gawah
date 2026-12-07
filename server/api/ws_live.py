"""Thin PCM/JSON adapter between the frozen protocol and ADK Live events."""
import asyncio
import base64
import binascii
import inspect
import re
from urllib.parse import urlsplit
from collections import deque
from contextlib import aclosing, suppress
from time import monotonic
from uuid import uuid4

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from google.adk.live.live_request_queue import LiveRequestQueue
from google.genai import types
from pydantic import ValidationError

from .. import config, usage
from ..auth import settings as auth_settings
from ..accuracy import consent as accuracy_consent
from ..agents import live_agent, tools
from ..domain import live_protocol as protocol
from ..domain import parser
from ..registers import store as register_store
from ..store import witness_store
from ..tenancy import current_factory_id, legacy_station
from . import limits

router = APIRouter()
IDLE_TIMEOUT = 120
SESSION_TIMEOUT = 1800
MAX_SESSIONS = 6  # Each live socket is a billed Gemini Live session on a 1 GiB instance.
_active = 0
MAX_FRAME_BYTES = 150 * 1024
MAX_FRAME_MESSAGE = 4 * ((MAX_FRAME_BYTES + 2) // 3) + 1024


FRAME_PREFIX = re.compile(r'\s*\{\s*"type"\s*:\s*"frame"')


async def _invalid_frame(socket):
    """A bad dial-view frame is dropped; the session carries on."""
    await socket.send_json(protocol.Error(error="invalid_frame", message=
        "Dial view frame was not accepted.").model_dump())


class ProtocolError(ValueError):
    pass


class PhotosUnavailable(ProtocolError):
    pass


class Conversation:
    """Bind an observed answer to the draft actually shown on this socket."""

    def __init__(self, token, queue):
        self.token = token
        self.queue = queue
        self.visible_id = None
        self.lock = asyncio.Lock()
        self.transcript = ""
        self.spoken_draft_id = None

    async def answer(self, socket, text):
        async with self.lock:
            state = tools.get_session_state(self.token)
            draft = state.get("draft") or {}
            if (not self.visible_id or state.get("draft_id") != self.visible_id
                    or draft.get("status") not in {"complete", "confirm_machine"}):
                return False
            pack = parser.PACKS[state.get("lang", "hi")]
            words = parser.tokenize(text)
            # Only an answer, not a correction containing a yes/no word, can save.
            if not words or any(word not in pack.yes | pack.no | parser.TAG_NA for word in words):
                return False
            if parser.confirm(text, state.get("lang", "hi")) not in {"yes", "no"}:
                return False
            self.visible_id = None
            context = tools.trusted_context(self.token)
            result = tools.confirm(text, context)
            await socket.send_json(protocol.Tool(name="confirm", result=result).model_dump(mode="json"))
            if result.get("status") == "discarded":
                return True
            if "fields" in result:
                draft = protocol.Draft.model_validate(result)
                await self.show_draft(socket, draft)
                self.request_speech(draft)
                return True
            if result.get("answer") == "yes" and result.get("confirmed_draft_id"):
                is_record = state.get("draft_kind") not in ("downtime", "entry")
                row = tools.save_record(context)
                await socket.send_json(protocol.Tool(name="save_record", result=row).model_dump(mode="json"))
                if is_record and "id" in row:
                    await socket.send_json(protocol.Saved(row=row).model_dump(mode="json"))
            return True

    async def show_draft(self, socket, draft):
        await socket.send_json(draft.model_dump(mode="json"))
        self.visible_id = draft.draft_id

    async def show_downtime(self, socket, result, name="log_downtime"):
        """Downtime and register drafts have no frozen Draft message; the tool result carries them."""
        self.visible_id = result["draft_id"]
        await socket.send_json(protocol.Tool(name=name, result=result).model_dump(mode="json"))
        self.speak(result["say"].get("text") or result["say"]["hi"])

    def request_speech(self, draft):
        self.speak(draft.say.text or draft.say.hi)

    def speak(self, say):
        followup = types.Content(role="user", parts=[types.Part(text=(
            "Speak this read-back exactly as written, then wait for the worker: " + say))])
        # ADK enqueues its tool response after yielding this event.
        asyncio.get_running_loop().call_soon(self.queue.send_content, followup)


async def _upstream(socket, queue, conversation):
    active = False
    audio_started = False
    frame_times = deque()
    while True:
        message = await asyncio.wait_for(socket.receive(), IDLE_TIMEOUT)
        if message["type"] == "websocket.disconnect":
            return
        if message.get("bytes") is not None:
            pcm = message["bytes"]
            if not active or not 640 <= len(pcm) <= 1280 or len(pcm) % 2:
                raise ProtocolError("Send 20–40 ms PCM16 frames inside a talk activity.")
            state = tools.get_session_state(conversation.token)
            state["input_source"] = "live"  # spoken, so a voice record
            if accuracy_consent.is_enabled(state.get("factory_id", "default")):
                buf = state.get("accuracy_audio_pcm")
                if buf is None:
                    buf = bytearray()
                    state["accuracy_audio_pcm"] = buf
                if len(buf) + len(pcm) <= 2 * 1024 * 1024:
                    buf.extend(pcm)
            if not audio_started:
                queue.send_activity_start()
                audio_started = True
            queue.send_realtime(types.Blob(data=pcm, mime_type="audio/pcm;rate=16000"))
            continue
        text = message.get("text", "")
        frame_text = config.live_video_enabled() and FRAME_PREFIX.match(text[:64]) is not None
        if len(text) > MAX_FRAME_MESSAGE:
            if frame_text:
                await _invalid_frame(socket)
                continue
            raise ProtocolError("Live message is too large.")
        try:
            event = protocol.ClientMessage.model_validate_json(text).root
        except ValidationError:
            if frame_text:
                await _invalid_frame(socket)
                continue
            raise
        if not isinstance(event, protocol.Frame) and len(text) > 8192:
            raise ProtocolError("Live text message is too large.")
        if isinstance(event, protocol.End):
            return
        if isinstance(event, protocol.ActivityStart):
            if active:
                raise ProtocolError("A talk activity is already open.")
            active = True
            audio_started = False
            conversation.transcript = ""
            conversation.spoken_draft_id = conversation.visible_id
        elif isinstance(event, protocol.ActivityEnd):
            if not active:
                raise ProtocolError("Start a talk activity before ending it.")
            active = False
            if audio_started:
                queue.send_activity_end()
            audio_started = False
        elif isinstance(event, protocol.Frame):
            if not config.live_video_enabled():
                raise PhotosUnavailable()
            try:
                jpeg = base64.b64decode(event.jpeg_b64, validate=True)
            except (ValueError, binascii.Error):
                await _invalid_frame(socket)
                continue
            if len(jpeg) > MAX_FRAME_BYTES or not jpeg.startswith(b"\xff\xd8"):
                await _invalid_frame(socket)
                continue
            now = monotonic()
            while frame_times and now - frame_times[0] >= 1:
                frame_times.popleft()
            if len(frame_times) < 2:
                frame_times.append(now)
                queue.send_realtime(types.Blob(data=jpeg, mime_type="image/jpeg"))
        elif isinstance(event, protocol.TextMessage):
            if active:
                raise ProtocolError("Finish the talk activity before sending text.")
            tools.get_session_state(conversation.token)["input_source"] = "typed"  # keyboard words, not a voice
            if not await conversation.answer(socket, event.text):
                # A correction invalidates the last displayed read-back immediately.
                conversation.visible_id = None
                queue.send_content(types.Content(role="user", parts=[types.Part(text=event.text)]))
        elif isinstance(event, protocol.WitnessAttach):
            state = tools.get_session_state(conversation.token)
            try:  # The station comes from the session; the reading stays server-held.
                witness_store.resolve(event.witness_id, state["station_id"], None, state.get("factory_id", "default"))
                received = witness_store.received_at(event.witness_id)
                if received is None or received < state.get("last_closed_at", 0.0):
                    raise ValueError("Photo upload started before the last record was closed")
            except ValueError:
                await socket.send_json(protocol.Error(error="invalid_witness", message=
                    "That dial photo cannot be used. Take it again.").model_dump())
            else:
                state["witness_id"] = event.witness_id
        else:
            raise PhotosUnavailable()


def event_messages(event):
    """Translate every event part, preserving parser read-back and frozen shapes."""
    if event.error_code:
        # Provider exceptions can include request details. Send only our fixed message.
        raise RuntimeError("Live provider returned an error")
    if event.interrupted:
        yield protocol.Interrupted()
    for attr, cls in (("input_transcription", protocol.TranscriptIn),
                      ("output_transcription", protocol.TranscriptOut)):
        transcription = getattr(event, attr)
        if transcription is not None:
            yield cls(text=transcription.text or "", finished=bool(transcription.finished))
    for part in event.content.parts if event.content else []:
        blob = part.inline_data
        if blob and blob.data and (blob.mime_type or "").startswith("audio/pcm"):
            yield blob.data
        response = part.function_response
        if response is None:
            continue
        result = response.response or {}
        yield protocol.Tool(name=response.name, result=result)
        if response.name in {"propose_record", "confirm"} and "draft_id" in result and "fields" in result:
            yield protocol.Draft.model_validate(result)
            if any(result.get("flags", {}).values()):
                yield protocol.Flag(flags=result["flags"], message=result["say"].get("text") or result["say"]["hi"])
        elif response.name == "save_record" and "batch_no" in result:
            yield protocol.Saved(row=result)


async def _downstream(socket, runner, session, queue, run_config, conversation):
    async with aclosing(runner.run_live(
        user_id=session.user_id, session_id=session.id,
        live_request_queue=queue, run_config=run_config,
    )) as stream:
        async for event in stream:
            usage.observe(event)  # usage meter: add this event's tokens to the session being metered
            if event.go_away:
                return  # Close cleanly; the client's reconnect path takes over.
            transcription = event.input_transcription
            if transcription:
                conversation.transcript += transcription.text or ""
                if transcription.finished:
                    answer = conversation.transcript
                    conversation.transcript = ""
                    handled = (conversation.spoken_draft_id is not None
                               and conversation.visible_id == conversation.spoken_draft_id
                               and await conversation.answer(socket, answer))
                    if not handled and conversation.visible_id == conversation.spoken_draft_id:
                        conversation.visible_id = None
            for message in event_messages(event):
                if isinstance(message, bytes):
                    await socket.send_bytes(message)
                else:
                    if isinstance(message, protocol.Draft):
                        async with conversation.lock:
                            state = tools.get_session_state(conversation.token)
                            if state.get("draft_id") != message.draft_id:
                                continue
                            await conversation.show_draft(socket, message)
                            conversation.request_speech(message)
                    elif (isinstance(message, protocol.Tool) and message.result.get("draft_id")
                          and (message.name == "log_downtime"
                               or (message.name in {"propose_record", "confirm"} and "values" in message.result))):
                        async with conversation.lock:
                            state = tools.get_session_state(conversation.token)
                            if state.get("draft_id") == message.result["draft_id"]:
                                await conversation.show_downtime(socket, message.result, message.name)
                    else:
                        await socket.send_json(message.model_dump(mode="json"))


def _call_with_factory(fn, *args, factory_id=None, **kwargs):
    params = inspect.signature(fn).parameters
    if "factory_id" in params or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()):
        kwargs["factory_id"] = factory_id
    return fn(*args, **kwargs)


@router.websocket("/ws/live")
async def live(socket: WebSocket, station: str = "", lang: str = "hi", register: str = ""):
    global _active
    origin = socket.headers.get("origin")
    host = socket.headers.get("host", "")
    if origin is not None and (not host or urlsplit(origin).netloc != host):
        # A page on another site must not open billed Live sessions. No Origin = CLI tool, allowed.
        await socket.close(code=1008)
        return
    role = getattr(socket.state, "role", "anonymous" if auth_settings.auth_required() else "demo")
    if role not in ("demo", "worker", "supervisor", "owner"):
        await socket.close(code=1008)
        return
    await socket.accept()
    ip = limits.client_ip(socket)
    if _active >= MAX_SESSIONS or not limits.ws_gate.acquire(ip):
        # The client treats any non-witness/frame error as "fall back to browser speech".
        await socket.send_json(protocol.Error(error="busy", message=
            "Gemini Live is busy. Use browser speech or typed input.").model_dump())
        with suppress(WebSocketDisconnect, RuntimeError, OSError):
            await socket.close(code=1013)
        return
    _active += 1
    tasks, runner, session, token = [], None, None, None
    meter = None  # usage meter for this Live session
    queue = LiveRequestQueue()
    code = 1000
    try:
        factory_id = current_factory_id(socket)
        station_data = legacy_station(socket, station)  # the original production stations: the original flow
        template = register_session = None
        if station_data is None and config.get_lang(lang) is not None:
            station_data = register_store.get_station(factory_id, station)
            register_id = register or (station_data["register_ids"][0] if station_data else "")
            template = station_data and register_store.template_for_station(factory_id, station_data, register_id)
            if template is None:
                station_data = None
            else:
                register_session = {"factory_id": factory_id, "template": template, "station": station_data,
                                    "worker_id": getattr(socket.state, "user_id", None)}
        if station_data is None or config.get_lang(lang) is None:
            raise ProtocolError("Choose a known station and language.")
        if not live_agent.vertex_ready():
            await socket.send_json(protocol.Error(error="not_configured", message=
                "Gemini Live is unavailable. Use browser speech or typed input.").model_dump())
            code = 1013
            return
        runner = (_call_with_factory(live_agent.build_runner, template=template, station=station_data, factory_id=factory_id)
                  if template is not None
                  else _call_with_factory(live_agent.build_runner, factory_id=factory_id))
        prompt_ver = live_agent.prompt_version(template=template, station=station_data, factory_id=factory_id)
        token = tools.register_session({"station_id": station, "lang": lang, "factory_id": factory_id,
                                        "prompt_version": prompt_ver,
                                        **({"register_session": register_session} if register_session else {})})
        conversation = Conversation(token, queue)
        session = await runner.session_service.create_session(
            app_name=live_agent.APP_NAME, user_id=uuid4().hex,
            state={"station_id": station, "lang": lang, "live_session_token": token},
        )
        meter = usage.start_live(usage.live_model_name())  # before the tasks, so the reader task sees it
        run_cfg = (_call_with_factory(live_agent.build_run_config, station_data, lang, template, factory_id=factory_id)
                   if template is not None
                   else _call_with_factory(live_agent.build_run_config, station_data, lang, factory_id=factory_id))
        tasks = [asyncio.create_task(_upstream(socket, queue, conversation)),
                 asyncio.create_task(_downstream(socket, runner, session, queue, run_cfg, conversation))]
        done, _ = await asyncio.wait(tasks, timeout=SESSION_TIMEOUT, return_when=asyncio.FIRST_COMPLETED)
        if not done:
            raise TimeoutError
        for task in done:
            task.result()
    except PhotosUnavailable:
        code = 1008
        await socket.send_json(protocol.Error(error="invalid_message", message=
            "Live photos are not available; use the witness photo upload.").model_dump())
    except (ProtocolError, ValidationError):
        code = 1008
        await socket.send_json(protocol.Error(error="invalid_message", message=
            "Invalid Live message. Use browser speech or typed input.").model_dump())
    except TimeoutError:
        code = 1013
        await socket.send_json(protocol.Error(error="timeout", message=
            "Live session timed out. Use browser speech or typed input.").model_dump())
    except WebSocketDisconnect:
        pass
    except Exception:
        code = 1011
        with suppress(WebSocketDisconnect, RuntimeError, OSError):
            await socket.send_json(protocol.Error(error="live_failed", message=
                "Gemini Live disconnected. Use browser speech or typed input.").model_dump())
    finally:
        if meter is not None:
            meter.finish(ok=code not in (1011, 1013), reason={1011: "live_failed", 1013: "timeout"}.get(code))
        _active -= 1
        limits.ws_gate.release(ip)
        queue.close()
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        if token is not None:
            tools.drop_session(token)
        if runner is not None:
            if session is not None:
                await runner.session_service.delete_session(
                    app_name=live_agent.APP_NAME, user_id=session.user_id, session_id=session.id)
            if hasattr(runner, "close"):
                await runner.close()
        with suppress(WebSocketDisconnect, RuntimeError, OSError):
            await socket.close(code=code)
