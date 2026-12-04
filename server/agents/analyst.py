"""Read-only Owner Analyst. Tool evidence belongs to this request, never the model."""
import asyncio
import json
import os
import re
from decimal import Decimal
from pathlib import Path
from threading import Lock
from uuid import uuid4

from google.adk.agents import LlmAgent
from google.adk.agents.run_config import RunConfig
from google.adk.models import Gemini
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.tools import FunctionTool
from google.genai import types

from .. import config
from . import analyst_tools

APP_NAME = "gawah_analyst"
TIMEOUT_SECONDS = 20
_lock = Lock()


class Unavailable(Exception):
    """Safe, plain service status for the HTTP adapter."""


def _ready():
    enterprise = os.environ.get("GOOGLE_GENAI_USE_ENTERPRISE")
    return config.live_configured() and (enterprise is None or enterprise.lower() in {"true", "1"})


def build_runner(functions):
    """ADK owns its Vertex client; the explicit region leaves Live configuration alone."""
    agent = LlmAgent(
        name=APP_NAME,
        model=Gemini(model="gemini-3.8-flash", client_kwargs={"vertexai": True, "location": "global"}),
        instruction=Path(__file__).with_name("prompts").joinpath("analyst.md").read_text(encoding="utf-8"),
        tools=[FunctionTool(function) for function in functions],
        generate_content_config=types.GenerateContentConfig(temperature=0, max_output_tokens=1200),
    )
    return Runner(app_name=APP_NAME, agent=agent, session_service=InMemorySessionService())


class _Evidence:
    def __init__(self, station_id):
        self.station_id = station_id
        self.figures = {}
        self.tools_used = []
        self.calls = 0

    def call(self, name, period, *args):
        self.calls += 1
        if self.calls > 10:
            raise ValueError("Tool budget exceeded")
        try:
            result = getattr(analyst_tools, name)(period, *args, station_id=self.station_id)
        except ValueError as exc:
            return {"error": str(exc)}
        if name not in self.tools_used:
            self.tools_used.append(name)
        figures = []
        for figure in result["figures"]:
            key = next((key for key, existing in self.figures.items() if existing == figure), None)
            if key is None:
                if len(self.figures) >= 100:
                    raise ValueError("Evidence budget exceeded")
                key = f"F{len(self.figures) + 1}"
                self.figures[key] = figure
            figures.append({"id": key, **figure})
        return {**result, "figures": figures}

    def functions(self):
        # The station is request-owned and never part of a model tool argument.
        def rejects_by(period: str, group_by: str) -> dict:
            """Rejects by day, machine or station. Period: today/yesterday/last_7_days/this_week/last_week or YYYY-MM-DD/YYYY-MM-DD (31 days max)."""
            return self.call("rejects_by", period, group_by)

        def temperature_out_of_limit(period: str) -> dict:
            """Temperature flag counts. Period: named day/week or YYYY-MM-DD/YYYY-MM-DD, maximum 31 days."""
            return self.call("temperature_out_of_limit", period)

        def downtime_by(period: str, group_by: str) -> dict:
            """Downtime minutes by reason or machine. Period: named day/week or YYYY-MM-DD/YYYY-MM-DD, maximum 31 days."""
            return self.call("downtime_by", period, group_by)

        def review_flags(period: str) -> dict:
            """Counts of overlapping review flags. Period: named day/week or YYYY-MM-DD/YYYY-MM-DD, maximum 31 days."""
            return self.call("review_flags", period)

        def savings_summary(period: str) -> dict:
            """Monthly savings estimates and assumptions. Period: named day/week or YYYY-MM-DD/YYYY-MM-DD, maximum 31 days."""
            return self.call("savings_summary", period)

        return [rejects_by, temperature_out_of_limit, downtime_by, review_flags, savings_summary]

    def response(self, text):
        # Models often wrap the JSON object in a markdown fence; accept only that wrapper.
        fenced = re.fullmatch(r"\s*```(?:json)?\s*(.*?)\s*```\s*", text, re.DOTALL)
        result = json.loads(fenced.group(1) if fenced else text)
        answer, ids = result["answer"], result["figure_ids"]
        if (not isinstance(answer, str) or not 1 <= len(answer.strip()) <= 1800
                or not isinstance(ids, list) or len(ids) > 50 or not all(isinstance(key, str) for key in ids)):
            raise ValueError("Invalid answer shape")
        if len([s for s in re.split(r"[.!?।]+(?:\s+|$)", answer) if s.strip()]) > 5:
            raise ValueError("Answer is too long")
        figures = [self.figures[key] for key in dict.fromkeys(ids)]
        if not figures and answer.strip() not in {"I don't have that data.", "मेरे पास यह डेटा नहीं है।"}:
            raise ValueError("No evidence for answer")
        prose = answer
        for figure in figures:
            if figure["period"] not in answer:
                raise ValueError("Missing date range")
            prose = prose.replace(figure["period"], "")
        # Dates cannot accidentally authorize an unrelated quantity (e.g. 12 rejects).
        allowed = set()
        for figure in figures:
            allowed |= _numbers(str(figure["value"])) | _numbers(figure["label"])
        if not _numbers(prose) <= allowed:
            raise ValueError("Number not supplied by tools")
        return {"answer": answer.strip(), "figures": figures, "tools_used": self.tools_used}


def _numbers(text):
    return {Decimal(token.replace(",", "")) for token in re.findall(r"-?\d[\d,]*(?:\.\d+)?", text)}


async def _run(question, station_id):
    evidence = _Evidence(station_id)
    async with build_runner(evidence.functions()) as runner:
        session_id = uuid4().hex
        await runner.session_service.create_session(app_name=APP_NAME, user_id="owner", session_id=session_id)
        final = None
        async for event in runner.run_async(
            user_id="owner", session_id=session_id,
            new_message=types.Content(role="user", parts=[types.Part(text=question)]),
            run_config=RunConfig(max_llm_calls=8),
        ):
            if event.error_code:
                raise ValueError("Model failed")
            if event.is_final_response() and event.content:
                final = "".join(part.text for part in event.content.parts if part.text and not part.thought)
        if not final:
            raise ValueError("No answer")
        return evidence.response(final)


async def answer(question: str, station_id: str) -> dict:
    if not _ready():
        raise Unavailable("Owner Analyst is not configured.")
    if not _lock.acquire(blocking=False):
        raise Unavailable("Owner Analyst is busy. Please try again.")
    task = asyncio.create_task(_run_locked(question, station_id))
    try:
        done, _ = await asyncio.wait({task}, timeout=TIMEOUT_SECONDS)
        if not done:
            task.cancel()
            task.add_done_callback(_consume)
            raise Unavailable("Owner Analyst timed out. Please try again.")
        return task.result()
    except asyncio.CancelledError:
        task.cancel()
        task.add_done_callback(_consume)
        raise


def _consume(task):
    # A timeout returns immediately; cleanup retains the process lock until done.
    if not task.cancelled():
        task.exception()


async def _run_locked(question, station_id):
    try:
        return await _run(question, station_id)
    except Exception:
        raise Unavailable("Owner Analyst is unavailable. Please try again.") from None
    finally:
        _lock.release()
