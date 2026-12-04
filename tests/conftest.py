import os
import sys
import tempfile
from pathlib import Path

import pytest

# Tests never touch the developer's ./.data: point DATA_DIR at a fresh temp folder before the app is imported.
os.environ.setdefault("DATA_DIR", tempfile.mkdtemp(prefix="bolo-test-"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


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
