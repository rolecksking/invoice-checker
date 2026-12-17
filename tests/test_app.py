"""Drives the real interface with a temporary database and no network."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from invoice_checker.text import plain

APP = str(Path(__file__).parent.parent / "app.py")


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "app.db"))
    monkeypatch.setenv("GEMINI_API_KEY", "")  # also stops .env from being used
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    return at


def text(at):
    return " ".join(m.value for group in (at.markdown, at.success, at.warning, at.error, at.info) for m in group)


def test_clean_sample_is_approved(app):
    app.button(key="run-clean").click().run()
    assert not app.exception and "All checks passed" in text(app)


@pytest.mark.parametrize("key,reason", [("math_error", "460"), ("rate_above_contract", "above the agreed rate"), ("duplicate", "already recorded"), ("currency_mismatch", "in EUR, but the contract is in USD"), ("terms_mismatch", "“Net 15”, but the contract says “Net 30”")])
def test_problem_samples_need_review_with_a_reason(app, key, reason):
    app.button(key=f"run-{key}").click().run()
    assert not app.exception and "Needs review" in text(app) and reason in text(app)


def test_upload_note_is_shown(app):
    assert "Use sample or dummy documents only. Free-tier AI processing." in text(app)


def test_samples_come_from_a_real_model_run(app):
    assert any("saved from a real Gemini run" in c.value for c in app.caption)


def test_live_buttons_are_off_without_a_key(app):
    assert app.button(key="live-clean").disabled


def test_text_from_documents_is_escaped():
    assert plain("![x](http://a.b)\n<b> $1") == r"\!\[x\]\(http\://a\.b\) \<b\> \$1"
