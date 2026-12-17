"""The Gemini call itself, with only the SDK client replaced."""

from types import SimpleNamespace

import httpx2
import pytest
from google import genai
from google.genai import errors

from invoice_checker import extraction
from invoice_checker.extraction import ExtractionError, gemini_generate


def api_error(code):
    return errors.APIError(code, {"error": {"code": code, "message": "secret detail", "status": "X"}})


@pytest.fixture
def gemini(monkeypatch):
    """Give it a list of outcomes; it returns the list of models that were tried."""
    monkeypatch.setenv("GEMINI_API_KEY", "\ufeff test-key ")
    monkeypatch.setenv("GEMINI_MODELS", "gemini-3.5-flash-lite, gemini-2.5-flash")
    monkeypatch.setattr(extraction.time, "sleep", lambda _: None)

    def script(*outcomes):
        tried, left = [], list(outcomes)

        def generate_content(model, contents, config):
            tried.append(model)
            outcome = left.pop(0)
            if isinstance(outcome, Exception):
                raise outcome
            return SimpleNamespace(text=outcome)

        def client(api_key, http_options):
            assert api_key == "test-key"
            return SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))

        monkeypatch.setattr(genai, "Client", client)
        return tried

    return script


def test_first_model_answers(gemini):
    tried = gemini("{}")
    assert gemini_generate("s", "u", {}) == ("{}", "gemini-3.5-flash-lite") and len(tried) == 1


@pytest.mark.parametrize("problem", [api_error(429), api_error(503), httpx2.ReadTimeout("slow"), httpx2.ConnectError("down")])
def test_busy_or_unreachable_model_falls_through_to_the_next(gemini, problem):
    gemini(problem, "{}")
    assert gemini_generate("s", "u", {}) == ("{}", "gemini-2.5-flash")


def test_gives_up_with_a_clear_message_after_three_rounds(gemini):
    tried = gemini(*[api_error(429)] * 6)
    with pytest.raises(ExtractionError, match="busy or its free quota"):
        gemini_generate("s", "u", {})
    assert len(tried) == 6


def test_rejected_key_stops_at_once_and_hides_details(gemini):
    tried = gemini(api_error(400))
    with pytest.raises(ExtractionError) as e:
        gemini_generate("s", "u", {})
    assert len(tried) == 1 and "secret detail" not in str(e.value)
