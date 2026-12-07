"""A real browser, a real operator page, a real (stoppable) server: save a record with no signal, bring
the signal back, and find exactly one saved copy.

Needs Playwright and a Chromium-family browser (Playwright's own, or Edge/Chrome already on the machine).
Skipped when either is missing, so the plain suite still passes anywhere.

The /api/rows route is wrapped in a stand-in for the server-side Idempotency-Key support (workstream A):
the first request with a key is saved, a repeat gets the first answer back and saves nothing.
"""
import socket
import threading
import time

import httpx
import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright  # noqa: E402
import uvicorn  # noqa: E402

from server.main import app  # noqa: E402


class FakeIdempotency:
    """ASGI wrapper: POST /api/rows with an Idempotency-Key header is saved once per key."""

    def __init__(self, inner):
        self.inner, self.seen, self.keys = inner, {}, []

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["method"] == "POST" and scope["path"] == "/api/rows":
            key = dict(scope["headers"]).get(b"idempotency-key")
            self.keys.append(key.decode() if key else None)
            if key and key in self.seen:
                for message in self.seen[key]:
                    await send(message)
                return
            captured = []

            async def capture(message):
                captured.append(message)
                await send(message)

            await self.inner(scope, receive, capture)
            if key:
                self.seen[key] = captured
            return
        await self.inner(scope, receive, send)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Server:
    def __init__(self):
        self.port = free_port()
        self.wrapper = FakeIdempotency(app)
        self.server = self.thread = None

    @property
    def url(self):
        return f"http://127.0.0.1:{self.port}"

    def start(self):
        config = uvicorn.Config(self.wrapper, host="127.0.0.1", port=self.port, log_level="error", lifespan="on",
                                timeout_graceful_shutdown=1)
        self.server = uvicorn.Server(config)
        self.thread = threading.Thread(target=self.server.run, daemon=True)
        self.thread.start()
        for _ in range(100):
            try:
                if httpx.get(self.url + "/api/health").status_code == 200:
                    return
            except httpx.HTTPError:
                time.sleep(0.1)
        raise RuntimeError("server did not start")

    def stop(self):
        self.server.should_exit = True
        self.thread.join(10)

    def rows(self, batch):
        data = httpx.get(self.url + "/api/rows?limit=200").json()["rows"]
        return [r for r in data if r["batch_no"] == batch]


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    # Its own empty data folder, so the saved test rows never reach the other tests' database.
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("DATA_DIR", str(tmp_path_factory.mktemp("offline-e2e")))
        # Like every other test: no Google credentials lookup, so no Gemini and no waiting on the network.
        import google.auth
        from google.auth.exceptions import DefaultCredentialsError
        from server import config

        def unavailable():
            raise DefaultCredentialsError("ADC is mocked in unit tests")

        mp.setattr(google.auth, "default", unavailable)
        config.live_configured.cache_clear()
        s = Server()
        s.start()
        yield s
        s.stop()
        config.live_configured.cache_clear()


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        browser = None
        for options in ({}, {"channel": "msedge"}, {"channel": "chrome"}):
            try:
                browser = p.chromium.launch(**options)
                break
            except Exception:  # noqa: BLE001  no such browser here: try the next
                continue
        if browser is None:
            pytest.skip("no Chromium, Edge or Chrome available to Playwright")
        yield browser
        browser.close()


@pytest.fixture()
def page(browser, server):
    context = browser.new_context(service_workers="allow")
    page = context.new_page()
    page.goto(server.url + "/operator")
    page.wait_for_selector("#manual-open")
    # Wait for the service worker to take control so a reload can work with no network at all.
    page.evaluate("navigator.serviceWorker.ready.then(() => true)")
    page.wait_for_function("navigator.serviceWorker.controller !== null", timeout=15000)
    page.wait_for_timeout(500)  # let the install finish caching the shell
    yield page
    context.close()


def fill_and_save(page, batch):
    page.click("#manual-open")
    page.fill("#manual-batch_no", str(batch))
    page.select_option("#manual-machine", "Oven 1")
    page.fill("#manual-temperature_c", "180")
    page.fill("#manual-rejects", "2")
    page.click("#manual-save")


def wait_until(page, check, seconds=20):
    """Poll through Playwright (not time.sleep): the sync API only runs route handlers while it is called."""
    deadline = time.time() + seconds
    while time.time() < deadline:
        if check():
            return True
        page.wait_for_timeout(250)
    return False


def test_manual_entry_offline_then_online_saves_exactly_one_copy(page, server):
    batch = 4101
    page.context.set_offline(True)
    page.reload()  # the page itself opens with no signal, from the service worker
    page.wait_for_selector("#manual-open")
    fill_and_save(page, batch)
    page.wait_for_selector("#unsent-badge:not([hidden])")
    assert "Not sent yet (1)" in page.inner_text("#unsent-badge")
    assert "not sent yet" in page.inner_text("#saved-text").lower()
    assert server.rows(batch) == []

    page.context.set_offline(False)  # the browser fires "online"; the outbox sends
    assert wait_until(page, lambda: len(server.rows(batch)) == 1), "the record never arrived"
    page.wait_for_selector("#unsent-badge", state="hidden")
    page.wait_for_timeout(1500)
    assert len(server.rows(batch)) == 1


def test_queued_record_survives_a_reload_and_a_server_that_was_down(page, server):
    batch = 4102
    server.stop()  # bad internet: the page still thinks it is online, so retries use the backoff
    try:
        page.reload()  # the shell and the station list come from the service worker
        page.wait_for_selector("#manual-open")
        fill_and_save(page, batch)
        page.wait_for_selector("#unsent-badge:not([hidden])")
        page.reload()  # the record is in IndexedDB, not in memory
        page.wait_for_selector("#unsent-badge:not([hidden])")
        assert "Not sent yet (1)" in page.inner_text("#unsent-badge")
    finally:
        server.start()  # the signal is back
    assert wait_until(page, lambda: len(server.rows(batch)) == 1, seconds=40), "the record never arrived"
    page.wait_for_selector("#unsent-badge", state="hidden")
    page.wait_for_timeout(1500)
    assert len(server.rows(batch)) == 1
    assert len(set(server.wrapper.keys[-6:]) - {None}) >= 1


def test_a_lost_answer_is_retried_with_the_same_key_and_saves_once(page, server):
    batch = 4103
    before = len(server.wrapper.keys)
    state = {"first": True}

    def lose_first_answer(route):
        if state["first"]:
            state["first"] = False
            route.fetch()  # the server gets it and saves it ...
            route.abort("connectionreset")  # ... but the phone never hears back
        else:
            route.continue_()

    page.route("**/api/rows", lambda route: lose_first_answer(route) if route.request.method == "POST" else route.continue_())
    fill_and_save(page, batch)
    assert wait_until(page, lambda: len(server.wrapper.keys) - before >= 2, seconds=30), "no retry was made"
    page.wait_for_selector("#unsent-badge", state="hidden", timeout=30000)
    new = server.wrapper.keys[before:]
    assert len(new) >= 2 and len(set(new)) == 1 and new[0] is not None  # every attempt carried the same key
    assert len(server.rows(batch)) == 1
