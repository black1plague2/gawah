"""The service worker is served from the site root so it can cover the operator page."""


def test_service_worker_is_served_from_the_root_with_site_wide_scope():
    from fastapi.testclient import TestClient
    from server.main import app

    r = TestClient(app).get("/sw.js")
    assert r.status_code == 200
    assert r.headers["service-worker-allowed"] == "/"
    assert r.headers["cache-control"] == "no-cache"
    assert "javascript" in r.headers["content-type"]
    assert "request.method !== \"GET\"" in r.text  # it never touches a POST: saving is the outbox's job
    assert "gawah-operator-v5" in r.text
    assert '"/shared/auth.js"' in r.text
    # the worker app: its page files, the QR scanner, and the /s/<station> sticker page work offline
    for path in ("/worker-ui/worker.js", "/worker-ui/state.js", "/worker-ui/worker.css", "/vendor/jsqr.js"):
        assert f'"{path}"' in r.text, path
    assert '"/s/"' in r.text and "fresh.redirected" in r.text
    # the factory logo is behind sign-in and per factory: always the network, never the saved copy
    assert "/branding" not in r.text and "/api/branding" not in r.text


def test_every_service_worker_shell_file_exists():
    """A path in SHELL that the server does not serve would just fail to cache, silently: catch it here."""
    import re
    from fastapi.testclient import TestClient
    from server.main import app

    c = TestClient(app)
    text = c.get("/sw.js").text
    shell = re.search(r"const SHELL = \[(.*?)\];", text, flags=re.S).group(1)
    for path in re.findall(r'"(/[^"]+)"', shell):
        assert c.get(path, follow_redirects=False).status_code == 200, path
