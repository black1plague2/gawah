"""Read-only Owner Analyst. Tool evidence belongs to this request, never the model."""
import asyncio
import json
import logging
import os
import re
import time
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

from .. import config, usage
from . import analyst_tools

log = logging.getLogger("gawah.analyst")
APP_NAME = "gawah_analyst"
TIMEOUT_SECONDS = 40  # Live tail latency of the "why" question reached 20 s; one retry must fit.
LOCK_WAIT_SECONDS = 20  # A second asker queues this long before getting "busy".
HANDOVER_TIMEOUT_SECONDS = 30  # Past this the handover button falls back to the template, never to an error.
HANDOVER_LOCK_WAIT_SECONDS = 8
# A 5-sentence answer is about 300 tokens (a Hindi one about 600, thinking at LOW is a few hundred more).
# 2048 leaves about 2x headroom for the retry-able worst case; the old 4096 was never reached.
MAX_OUTPUT_TOKENS = 2048
ANALYST_MODEL = "gemini-3.8-flash"
_lock = Lock()


class Rejected(ValueError):
    """The model's answer broke an evidence rule. The reason is safe to log and to tell the model."""


class Unavailable(Exception):
    """Safe, plain service status for the HTTP adapter."""


def _ready():
    enterprise = os.environ.get("GOOGLE_GENAI_USE_ENTERPRISE")
    return config.live_configured() and (enterprise is None or enterprise.lower() in {"true", "1"})


def build_runner(functions, prompt="analyst.md"):
    """ADK owns its Vertex client; the explicit region leaves Live configuration alone."""
    agent = LlmAgent(
        name=APP_NAME,
        model=Gemini(model=ANALYST_MODEL, client_kwargs={"vertexai": True, "location": "global"}),
        instruction=Path(__file__).with_name("prompts").joinpath(prompt).read_text(encoding="utf-8"),
        tools=[FunctionTool(function) for function in functions],
        generate_content_config=types.GenerateContentConfig(
            temperature=0, max_output_tokens=MAX_OUTPUT_TOKENS,
            thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel.LOW)),
    )
    return Runner(app_name=APP_NAME, agent=agent, session_service=InMemorySessionService())


class _Evidence:
    def __init__(self, station_id):
        self.station_id = station_id
        self.figures = {}
        self.tools_used = []
        self.calls = 0

    def register(self, figures_in):
        figures = []
        for figure in figures_in:
            key = next((key for key, existing in self.figures.items() if existing == figure), None)
            if key is None:
                if len(self.figures) >= 150:
                    raise ValueError("Evidence budget exceeded")
                key = f"F{len(self.figures) + 1}"
                self.figures[key] = figure
            figures.append({"id": key, **figure})
        return figures

    def call(self, name, *args):
        # Budget exhaustion is an error result for the model, not an exception: raising here
        # aborted the request as a 503 before the allowed retry could run.
        self.calls += 1
        if self.calls > 10:
            return {"error": "Tool budget exceeded; answer from the figures already returned."}
        try:
            result = getattr(analyst_tools, name)(*args, station_id=self.station_id)
            figures = self.register(result["figures"])
        except ValueError as exc:
            return {"error": str(exc)}
        if name not in self.tools_used:
            self.tools_used.append(name)
        return {**result, "figures": figures}

    def snapshot_message(self, question, snapshot):
        """Question plus the pre-read facts, as compact lines; date ranges are listed once as P1, P2..."""
        legend, lines = {}, []
        for _, result in snapshot:
            for figure in self.register(result["figures"]):
                ref = " vs ".join(legend.setdefault(part, f"P{len(legend) + 1}") for part in figure["period"].split(" vs "))
                lines.append(f'{figure["id"]} {figure["label"]} = {figure["value"]} @{ref}')
        if lines and "snapshot" not in self.tools_used:
            self.tools_used.insert(0, "snapshot")
        periods = "\n".join(f"{ref} = {text}" for text, ref in legend.items())
        return (f"Question: {question}\n\nSnapshot of the station's records. Each line is figure_id label = value @period; "
                "quote a period by its exact text below. These figure IDs are valid in figure_ids.\n"
                f"Periods:\n{periods}\nFigures:\n" + "\n".join(lines))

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

        def compare_periods(metric: str, period_a: str, period_b: str, group_by: str) -> dict:
            """Totals for period_a (the current period) and period_b (the baseline), their difference (a minus b) and per-group differences. Metric: rejects, batches, out_of_limit or downtime_minutes. group_by: machine, station, or reason (downtime_minutes only). Periods as in the other tools."""
            return self.call("compare_periods", metric, period_a, period_b, group_by)

        return [rejects_by, temperature_out_of_limit, downtime_by, review_flags, savings_summary, compare_periods]

    def response(self, text):
        fenced = re.fullmatch(r"\s*```(?:json)?\s*(.*?)\s*```\s*", text, re.DOTALL)
        try:
            result = json.loads(fenced.group(1) if fenced else text)
            answer, ids = result["answer"], result["figure_ids"]
        except (ValueError, KeyError, TypeError):
            raise Rejected("the reply was not a JSON object with answer and figure_ids") from None
        if not isinstance(answer, str) or not 1 <= len(answer.strip()) <= 1800:
            raise Rejected("answer must be text of 1 to 1800 characters")
        if not isinstance(ids, list) or len(ids) > 50 or not all(isinstance(key, str) for key in ids):
            raise Rejected("figure_ids must be a list of at most 50 figure ID strings")
        if len([s for s in re.split(r"[.!?।]+(?:\s+|$)", answer) if s.strip()]) > 5:
            raise Rejected("answer has more than 5 sentences")
        unknown = [key for key in ids if key not in self.figures]
        if unknown:
            raise Rejected(f"figure IDs {unknown[:3]} were not returned by any tool")
        figures = [self.figures[key] for key in dict.fromkeys(ids)]
        if not figures and answer.strip() not in {"I don't have that data.", "मेरे पास यह डेटा नहीं है।"}:
            raise Rejected("an answer without figure_ids must be exactly the missing-data sentence")
        prose = answer
        for figure in figures:
            # A change figure spans two date ranges ("A vs B"): both must appear.
            parts = figure["period"].split(" vs ")
            if not all(part in answer for part in parts):
                raise Rejected(f"date range {figure['period']!r} for {figure['label']!r} was not written exactly in the answer")
            for part in parts:
                prose = prose.replace(part, "")
        # Dates cannot accidentally authorize an unrelated quantity (e.g. 12 rejects).
        allowed = set()
        for figure in figures:
            allowed |= _numbers(str(figure["value"]))
        for figure in self.figures.values():  # Machine and station names carry digits.
            allowed |= _numbers(figure["label"])
        extra = sorted(_numbers(prose) - allowed)
        if extra:
            raise Rejected("number " + ", ".join(f"{n.normalize():f}" for n in extra[:3])
                           + " is not the value of any selected figure")
        return {"answer": answer.strip(), "figures": figures, "tools_used": self.tools_used}


def _numbers(text):
    # Sign-insensitive: "fell by 90" is the same quantity as -90.
    return {abs(Decimal(token.replace(",", ""))) for token in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}


async def _turn(runner, session_id, text):
    final = None
    with usage.track("analyst", ANALYST_MODEL) as call:  # usage meter: tokens, latency, failure reason
        async for event in runner.run_async(
            user_id="owner", session_id=session_id,
            new_message=types.Content(role="user", parts=[types.Part(text=text)]),
            run_config=RunConfig(max_llm_calls=8),
        ):
            call.observe(event)
            if event.error_code:
                log.warning("analyst model error: %s", event.error_code)
                call.note(f"error_code:{event.error_code}")
                raise ValueError("Model failed")
            if event.is_final_response() and event.content:
                final = "".join(part.text for part in event.content.parts if part.text and not part.thought)
    if not final:
        log.warning("analyst model returned no final answer")
        raise ValueError("No answer")
    return final


async def _converse(evidence, first_message, check, prompt="analyst.md", functions=None):
    """One model turn, one evidence check, and one retry that tells the model why it was rejected."""
    tools_fn = evidence.functions() if functions is None else functions
    async with build_runner(tools_fn, prompt) as runner:
        session_id = uuid4().hex
        await runner.session_service.create_session(app_name=APP_NAME, user_id="owner", session_id=session_id)
        final = await _turn(runner, session_id, first_message())
        try:
            return check(final)
        except Rejected as first:
            log.warning("analyst answer rejected (attempt 1): %s", first)
            retry = (f"Your answer was rejected: {first}. Answer the same question again as the JSON object. "
                     "Use only figure values and exact date-range strings from tool results; call tools again if needed.")
        final = await _turn(runner, session_id, retry)
        try:
            return check(final)
        except Rejected as second:
            log.warning("analyst answer rejected (attempt 2): %s", second)
            raise


async def _run(question, station_id):
    evidence = _Evidence(station_id)
    snapshot = await asyncio.to_thread(lambda: list(analyst_tools.snapshot(station_id)))
    return await _converse(evidence, lambda: evidence.snapshot_message(question, snapshot), evidence.response)


async def _guarded(make_run, timeout, lock_wait):
    """Run one analyst job at a time per process, within one overall time budget."""
    started = time.monotonic()
    while not _lock.acquire(blocking=False):
        if time.monotonic() - started >= lock_wait:
            raise Unavailable("Owner Analyst is busy. Please try again.")
        await asyncio.sleep(0.05)
    # Waiting counts against the overall budget so the caller never waits longer than the timeout.
    remaining = max(timeout - (time.monotonic() - started), 0.01)
    task = asyncio.create_task(_run_locked(make_run))
    try:
        done, _ = await asyncio.wait({task}, timeout=remaining)
        if not done:
            task.cancel()
            task.add_done_callback(_consume)
            raise Unavailable("Owner Analyst timed out. Please try again.")
        return task.result()
    except asyncio.CancelledError:
        task.cancel()
        task.add_done_callback(_consume)
        raise


async def answer(question: str, station_id: str) -> dict:
    if not _ready():
        raise Unavailable("Owner Analyst is not configured.")
    return await _guarded(lambda: _run(question, station_id), TIMEOUT_SECONDS, LOCK_WAIT_SECONDS)


def _consume(task):
    # A timeout returns immediately; cleanup retains the process lock until done.
    if not task.cancelled():
        task.exception()


async def _run_locked(make_run):
    try:
        return await make_run()
    except Exception as exc:
        if not isinstance(exc, Rejected):
            log.warning("analyst failed: %s", type(exc).__name__)
        raise Unavailable("Owner Analyst is unavailable. Please try again.") from None
    finally:
        _lock.release()


# ---------- Shift handover ----------
LANGUAGES = {"en": "English", "hi": "Hindi"}
_HI_REASONS = {"mould_change": "मोल्ड बदलना", "breakdown": "ब्रेकडाउन", "no_material": "माल उपलब्ध नहीं",
               "power_cut": "बिजली कटौती", "cleaning": "सफाई", "no_operator": "ऑपरेटर उपलब्ध नहीं",
               "quality_hold": "क्वालिटी होल्ड", "other": "अन्य"}


def _batch_list(batches, more):
    text = ", ".join(f"{batch} ({machine})" for batch, machine in batches)
    return text + (f" +{more}" if more else "")


def handover_template(facts, lang="en"):
    """Five plain lines built only from the tool results; the fallback that makes the button never fail."""
    n, out, rev = facts["records"], facts["out_of_limit"], facts["needs_review"]
    period = facts["period"]
    reason = facts["top_reason"]
    out_list = _batch_list(facts["out_batches"], facts["out_more"])
    rev_list = _batch_list(facts["review_batches"], facts["review_more"])
    first_machine = facts["out_batches"][0][1] if facts["out_batches"] else None
    is_register = bool(facts.get("has_entries") or facts.get("register_id") not in (None, "production"))
    if is_register:
        reg_en = str(facts.get("register_name") or "records").replace(".", " ")
        reg_hi = str(facts.get("register_name_hi") or reg_en).replace("।", " ").replace(".", " ")
        if lang == "hi":
            reason_hi = _HI_REASONS.get(reason, str(reason).replace("_", " ")) if reason else None
            check = (f"सुझाई गई जाँच: अगली शिफ्ट से पहले {first_machine} के फ्लैग किए गए रिकॉर्ड जाँचें।" if first_machine else
                     "सुझाई गई जाँच: जाँच बाकी रिकॉर्ड पहले देखकर निपटाएँ।" if rev else
                     f"सुझाई गई जाँच: {reason_hi} की वजह टीम से पूछें।" if reason else
                     f"सुझाई गई जाँच: {reg_hi} के अगले रिकॉर्ड और रीडिंग मिलाएँ।")
            return [f"{reg_hi} के दर्ज रिकॉर्ड: {period} में {n}।",
                    f"फ्लैग या सीमा से बाहर रिकॉर्ड: {out}" + (f", {out_list}।" if out else "।"),
                    f"जाँच बाकी रिकॉर्ड: {rev}" + (f", {rev_list}।" if rev else "।"),
                    (f"सबसे ज़्यादा डाउनटाइम: {reason_hi}, {facts['top_minutes']} मिनट।" if reason else
                     "आज कोई डाउनटाइम दर्ज नहीं हुआ।"),
                    check]
        reason_en = str(reason).replace("_", " ") if reason else None
        check = (f"Suggested check: inspect the flagged {reg_en} readings on {first_machine} before the next shift." if first_machine else
                 "Suggested check: clear the records waiting for review first." if rev else
                 f"Suggested check: ask the crew what caused the {reason_en} stoppage." if reason else
                 f"Suggested check: walk the line and confirm the next {reg_en} entries.")
        return [f"Records logged ({reg_en}): {n} in {period}.",
                f"Out-of-limit or flagged records: {out}" + (f", {out_list}." if out else "."),
                f"Needs review: {rev}" + (f", {rev_list}." if rev else "."),
                (f"Top downtime reason: {reason_en}, {facts['top_minutes']} minutes." if reason else
                 "No downtime was logged today."),
                check]
    if lang == "hi":
        reason_hi = _HI_REASONS.get(reason, str(reason).replace("_", " ")) if reason else None
        check = (f"सुझाई गई जाँच: अगले बैच से पहले {first_machine} का तापमान डायल जाँचें।" if first_machine else
                 "सुझाई गई जाँच: जाँच बाकी रिकॉर्ड पहले देखकर निपटाएँ।" if rev else
                 f"सुझाई गई जाँच: {reason_hi} की वजह टीम से पूछें।" if reason else
                 "सुझाई गई जाँच: लाइन पर घूमकर अगले बैच का डायल रीडिंग मिलाएँ।")
        return [f"दर्ज रिकॉर्ड: {period} में {n}।",
                f"सीमा से बाहर रिकॉर्ड: {out}" + (f", बैच {out_list}।" if out else "।"),
                f"जाँच बाकी रिकॉर्ड: {rev}" + (f", बैच {rev_list}।" if rev else "।"),
                (f"सबसे ज़्यादा डाउनटाइम: {reason_hi}, {facts['top_minutes']} मिनट।" if reason else
                 "आज कोई डाउनटाइम दर्ज नहीं हुआ।"),
                check]
    reason_en = str(reason).replace("_", " ") if reason else None
    check = (f"Suggested check: confirm the temperature dial on {first_machine} before the next batch." if first_machine else
             "Suggested check: clear the records waiting for review first." if rev else
             f"Suggested check: ask the crew what caused the {reason_en} stoppage." if reason else
             "Suggested check: walk the line and match the next batch's dial reading.")
    return [f"Records logged: {n} in {period}.",
            f"Out-of-limit records: {out}" + (f", batches {out_list}." if out else "."),
            f"Needs review: {rev}" + (f", batches {rev_list}." if rev else "."),
            (f"Top downtime reason: {reason_en}, {facts['top_minutes']} minutes." if reason else
             "No downtime was logged today."),
            check]


def _handover_message(evidence, facts, lang):
    figures = evidence.register(facts["figures"])
    lines = "\n".join(f'{f["id"]} {f["label"]} = {f["value"]}' for f in figures)
    reg_hint = f" for {facts['register_name']}" if facts.get("register_name") else ""
    return (f"Write the shift handover{reg_hint} in {LANGUAGES[lang]}.\n\nPeriod (write it exactly, once, in line 1) = {facts['period']}\n"
            f"Figures (each line is figure_id label = value; all are valid in figure_ids):\n{lines}")


def _handover_check(evidence):
    def check(text):
        result = evidence.response(text)
        lines = [line.strip() for line in result["answer"].splitlines() if line.strip()]
        if len(lines) != 5:
            raise Rejected("the handover must be exactly 5 lines, one sentence per line")
        return {**result, "lines": lines}
    return check


async def handover(station_id: str | None, lang: str = "en", *, factory_id: str = "default",
                   register_id: str | None = None) -> dict:
    """Five-line handover for the next supervisor. The model writes it under the same evidence check as
    Ask Gawah; any failure (not configured, busy, timeout, rejected figures) returns the template instead."""
    lang = lang if lang in LANGUAGES else "en"
    try:
        from . import handover_register
        facts = await asyncio.to_thread(
            lambda: handover_register.facts_for(station_id, factory_id=factory_id, register_id=register_id))
    except Exception as exc:
        raise Unavailable("The records could not be read just now") from exc
    template = {"lines": handover_template(facts, lang), "figures": facts["figures"], "source": "template", "lang": lang}
    if not _ready():
        return template
    evidence = _Evidence(station_id)
    tools_fn = [] if facts.get("has_entries") else None

    async def run():
        return await _converse(evidence, lambda: _handover_message(evidence, facts, lang),
                               _handover_check(evidence), "analyst_handover.md", functions=tools_fn)
    try:
        result = await _guarded(run, HANDOVER_TIMEOUT_SECONDS, HANDOVER_LOCK_WAIT_SECONDS)
    except Exception:
        return template
    return {"lines": result["lines"], "figures": result["figures"], "source": "model", "lang": lang}
