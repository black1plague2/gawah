import os
import sys
import tempfile
from pathlib import Path

import pytest

# Tests never touch the developer's ./.data: point DATA_DIR at a fresh temp folder before the app is imported.
os.environ.setdefault("DATA_DIR", tempfile.mkdtemp(prefix="bolo-test-"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def pytest_sessionstart(session):
    """Tests are offline. A real key in the environment could turn one into a billed Gemini call."""
    if os.environ.get("GOOGLE_API_KEY"):
        pytest.exit("GOOGLE_API_KEY is set in the environment. The tests never call Gemini; "
                    "unset it (and never put keys in CI) before running pytest.", returncode=3)


@pytest.fixture(autouse=True)
def offline_google_auth(monkeypatch):
    """A developer's configured ADC must never leak into unit-test startup."""
    import google.auth
    from google.auth.exceptions import DefaultCredentialsError
    from server import config

    def unavailable():
        raise DefaultCredentialsError("ADC is mocked in unit tests")

    monkeypatch.setattr(google.auth, "default", unavailable)
    config.live_configured.cache_clear()
    yield
    config.live_configured.cache_clear()
