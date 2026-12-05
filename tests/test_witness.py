import pytest

from server.agents.witness import compare
from server.domain.contracts import WitnessResult


def observation(**changes):
    return WitnessResult(reading=165, unit="C", legible=True, reason="Needle visible",
                         status="none", **changes)


@pytest.mark.parametrize("spoken, expected", [
    (160, "match"), (170, "match"), (159, "mismatch"), (171, "mismatch"),
    (165, "match"), (None, "unreadable"),
])
def test_compare_temperature_tolerance(spoken, expected):
    assert compare(spoken, observation()) == expected


@pytest.mark.parametrize("changes", [{"reading": None}, {"legible": False}, {"unit": "F"}])
def test_uncertain_or_non_celsius_observation_is_unreadable(changes):
    result = observation().model_copy(update=changes)
    assert compare(165, result) == "unreadable"


def test_read_dial_uses_one_structured_call_text_before_image(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import MagicMock
    from server.agents import witness

    client = MagicMock()
    client.__enter__.return_value = client
    client.models.generate_content.return_value = SimpleNamespace(text=observation().model_dump_json())
    monkeypatch.setattr(witness, "_client", client)
    monkeypatch.setattr(witness.config, "live_configured", MagicMock(return_value=True))
    result = witness.read_dial(b"image", "image/png")
    assert result.reading == 165 and result.status == "none"
    client.models.generate_content.assert_called_once()
    call = client.models.generate_content.call_args.kwargs
    assert call["model"] == "gemini-3.8-flash"
    assert isinstance(call["contents"][0], str)
    assert call["contents"][1].inline_data.data == b"image"
    assert call["config"].response_schema is witness.DialReading
    assert call["config"].response_mime_type == "application/json"


@pytest.mark.parametrize("changes", [{"reading": None}, {"legible": False}, {"unit": "F"}])
def test_read_dial_normalizes_uncertainty(monkeypatch, changes):
    from types import SimpleNamespace
    from unittest.mock import MagicMock
    from server.agents import witness

    client = MagicMock()
    client.__enter__.return_value = client
    client.models.generate_content.return_value = SimpleNamespace(
        text=observation().model_copy(update=changes).model_dump_json())
    monkeypatch.setattr(witness, "_client", client)
    monkeypatch.setattr(witness.config, "live_configured", MagicMock(return_value=True))
    assert witness.read_dial(b"image", "image/png").status == "unreadable"


def test_station_hint_reaches_model_prompt(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import MagicMock
    from server.agents import witness

    client = MagicMock()
    client.__enter__.return_value = client
    client.models.generate_content.return_value = SimpleNamespace(text=observation().model_dump_json())
    monkeypatch.setattr(witness, "_client", client)
    monkeypatch.setattr(witness.config, "live_configured", MagicMock(return_value=True))
    hint = witness.config.get_station("oven-line")["dial_hint"]
    witness.read_dial(b"image", "image/png", dial_hint=hint)
    assert hint in client.models.generate_content.call_args.kwargs["contents"][0]


@pytest.mark.parametrize("value", ["", "false", "0"])
def test_conflicting_enterprise_setting_never_constructs_non_vertex_client(monkeypatch, value):
    from unittest.mock import MagicMock
    from server.agents import witness

    monkeypatch.setenv("GOOGLE_GENAI_USE_ENTERPRISE", value)
    monkeypatch.setattr(witness.config, "live_configured", MagicMock(return_value=True))
    client = MagicMock()
    monkeypatch.setattr(witness.genai, "Client", client)
    with pytest.raises(witness.NotConfigured):
        witness.read_dial(b"image", "image/png")
    client.assert_not_called()


def test_one_client_is_reused_with_a_timeout_low_thinking_and_token_cap(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import MagicMock
    from server.agents import witness

    made = []
    client = MagicMock()
    client.models.generate_content.return_value = SimpleNamespace(text=observation().model_dump_json())
    monkeypatch.setattr(witness, "_client", None)
    monkeypatch.setattr(witness.genai, "Client", lambda **kw: made.append(kw) or client)
    monkeypatch.setattr(witness.config, "live_configured", MagicMock(return_value=True))
    witness.read_dial(b"a", "image/png")
    witness.read_dial(b"b", "image/png")
    assert len(made) == 1
    assert made[0]["http_options"].timeout == witness.REQUEST_TIMEOUT_S * 1000
    cfg = client.models.generate_content.call_args.kwargs["config"]
    assert cfg.thinking_config is None  # model default thinking: LOW made the d10 demo photo unreadable
    assert cfg.max_output_tokens == witness.MAX_OUTPUT_TOKENS


@pytest.mark.parametrize("error", [__import__("httpx").ReadTimeout("slow"), TimeoutError()])
def test_slow_gemini_becomes_dial_timeout(monkeypatch, error):
    from unittest.mock import MagicMock
    from server.agents import witness

    client = MagicMock()
    client.models.generate_content.side_effect = error
    monkeypatch.setattr(witness, "_client", client)
    monkeypatch.setattr(witness.config, "live_configured", MagicMock(return_value=True))
    with pytest.raises(witness.DialTimeout):
        witness.read_dial(b"image", "image/png")


def test_other_errors_are_not_reported_as_timeouts(monkeypatch):
    from unittest.mock import MagicMock
    from server.agents import witness

    client = MagicMock()
    client.models.generate_content.side_effect = ValueError("bad")
    monkeypatch.setattr(witness, "_client", client)
    monkeypatch.setattr(witness.config, "live_configured", MagicMock(return_value=True))
    with pytest.raises(ValueError):
        witness.read_dial(b"image", "image/png")
