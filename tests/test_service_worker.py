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
    assert "gawah-operator-v2" in r.text
    assert '"/shared/auth.js"' in r.text
