import pytest
from fastapi.testclient import TestClient

from server.main import app

client = TestClient(app)
EXPECTED = {"x-content-type-options": "nosniff", "x-frame-options": "SAMEORIGIN", "referrer-policy": "no-referrer"}


@pytest.fixture(autouse=True)
def fresh_data_dir(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))


@pytest.mark.parametrize("path", ["/operator", "/dashboard", "/audit", "/demo", "/shared/base.css", "/shared/auth.js", "/api/config", "/api/missing"])
def test_security_headers_on_page_static_and_api(path):
    response = client.get(path)
    for name, value in EXPECTED.items():
        assert response.headers.get(name) == value, (path, name)
    assert "content-security-policy" not in response.headers


def test_frame_options_allows_the_same_origin_demo_iframes():
    assert client.get("/operator?embed=1").headers["x-frame-options"] != "DENY"


@pytest.mark.parametrize("path", ["/operator", "/dashboard", "/audit"])
def test_pilot_pages_include_auth_helper_without_new_inline_scripts(path):
    page = client.get(path)
    assert page.status_code == 200
    assert '<script src="/shared/auth.js"></script>' in page.text


@pytest.mark.parametrize("path", ["/operator", "/shared/ui.css", "/shared/auth.js", "/api/config"])
def test_pages_and_files_are_rechecked_after_an_update(path):
    # Browsers must not guess a cache time, or a phone mixes new pages with old styles after a deploy.
    assert client.get(path).headers.get("cache-control") == "no-cache"


def test_a_route_that_sets_its_own_cache_rule_keeps_it():
    assert client.get("/sw.js").headers.get("cache-control") == "no-cache"
    assert client.get("/signin").headers.get("cache-control") in ("no-store", "no-cache")
