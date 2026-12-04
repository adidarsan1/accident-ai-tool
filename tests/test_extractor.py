"""Extractor tests with a fake Gemini client (no network)."""

from types import SimpleNamespace

import pytest

from google.genai import errors as genai_errors

import gemini_extractor as ge
from config import DEFAULT_STATION, FALLBACK_MODEL, FALLBACK_MODELS, PRIMARY_MODEL

NEXT_MODEL = FALLBACK_MODELS[0]


def busy(code=503):
    return genai_errors.ServerError(code, {"error": {"code": code, "message": "busy",
                                                     "status": "UNAVAILABLE"}})


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(ge, "_sleep", lambda _s: None)

pytestmark = pytest.mark.unit


class FakeModels:
    def __init__(self, result, fail_models=(), error=None):
        self.result, self.fail_models, self.calls = result, set(fail_models), []
        self.error = error or (lambda: ValueError("boom"))

    def generate_content(self, model, contents, config):
        self.calls.append(model)
        if model in self.fail_models:
            raise self.error()
        return SimpleNamespace(parsed=self.result, text=None)


class FakeFiles:
    def __init__(self):
        self.deleted = []

    def upload(self, file, config):
        return SimpleNamespace(name="files/1", uri="gs://x", display_name=config.display_name,
                               state=SimpleNamespace(name="ACTIVE"))

    def delete(self, name):
        self.deleted.append(name)


def install_fake(monkeypatch, result, fail_models=(), error=None):
    client = SimpleNamespace(models=FakeModels(result, fail_models, error), files=FakeFiles())
    monkeypatch.setattr(ge.genai, "Client", lambda **_kw: client)
    return client


def test_primary_model_success(monkeypatch, extraction):
    client = install_fake(monkeypatch, extraction)
    docs = [ge.make_doc("cd.pdf", b"%PDF-1.4")]
    result, used = ge.extract_case("key", PRIMARY_MODEL, docs, DEFAULT_STATION)
    assert result is extraction and used == PRIMARY_MODEL
    assert client.models.calls == [PRIMARY_MODEL]


def test_falls_back_to_flash(monkeypatch, extraction):
    client = install_fake(monkeypatch, extraction, fail_models={PRIMARY_MODEL})
    messages = []
    _, used = ge.extract_case("key", PRIMARY_MODEL, [ge.make_doc("a.png", b"x")],
                              DEFAULT_STATION, progress=messages.append)
    assert used == NEXT_MODEL
    assert client.models.calls == [PRIMARY_MODEL, NEXT_MODEL]
    assert any("trying next model" in m for m in messages)


def test_all_models_fail(monkeypatch, extraction):
    install_fake(monkeypatch, extraction, fail_models={PRIMARY_MODEL, *FALLBACK_MODELS})
    with pytest.raises(ge.ExtractionError, match="all models"):
        ge.extract_case("key", PRIMARY_MODEL, [ge.make_doc("a.png", b"x")], DEFAULT_STATION)


def test_large_upload_uses_file_api_and_cleans_up(monkeypatch, extraction):
    client = install_fake(monkeypatch, extraction)
    monkeypatch.setattr(ge, "INLINE_BYTES_LIMIT", 1)
    ge.extract_case("key", FALLBACK_MODEL, [ge.make_doc("cd.pdf", b"%PDF-big")], DEFAULT_STATION)
    assert client.files.deleted == ["files/1"]


def test_missing_key_or_docs():
    with pytest.raises(ge.ExtractionError, match="API key"):
        ge.extract_case(" ", PRIMARY_MODEL, [ge.make_doc("a.png", b"x")], DEFAULT_STATION)
    with pytest.raises(ge.ExtractionError, match="Upload"):
        ge.extract_case("key", PRIMARY_MODEL, [], DEFAULT_STATION)


def test_network_error_triggers_fallback(monkeypatch, extraction):
    client = install_fake(monkeypatch, extraction)
    original = client.models.generate_content

    def flaky(model, contents, config):
        if model == PRIMARY_MODEL:
            raise ConnectionError("Server disconnected without sending a response.")
        return original(model, contents, config)

    client.models.generate_content = flaky
    _, used = ge.extract_case("key", PRIMARY_MODEL, [ge.make_doc("a.png", b"x")], DEFAULT_STATION)
    assert used == NEXT_MODEL


def test_busy_model_is_retried_then_succeeds(monkeypatch, extraction):
    client = install_fake(monkeypatch, extraction)
    original, attempts = client.models.generate_content, []

    def busy_twice(model, contents, config):
        attempts.append(model)
        if len(attempts) <= 2:
            raise busy(503)
        return original(model, contents, config)

    client.models.generate_content = busy_twice
    _, used = ge.extract_case("key", PRIMARY_MODEL, [ge.make_doc("a.png", b"x")], DEFAULT_STATION)
    assert used == PRIMARY_MODEL and attempts == [PRIMARY_MODEL] * 3


def test_all_busy_gives_friendly_message(monkeypatch, extraction):
    client = install_fake(monkeypatch, extraction, fail_models={PRIMARY_MODEL, *FALLBACK_MODELS},
                          error=lambda: busy(503))
    with pytest.raises(ge.ExtractionError, match="busy right now"):
        ge.extract_case("key", PRIMARY_MODEL, [ge.make_doc("a.png", b"x")], DEFAULT_STATION)
    per_model = 1 + ge.RETRIES_PER_MODEL
    assert len(client.models.calls) == per_model * (1 + len(FALLBACK_MODELS))


def test_quota_429_skips_to_next_model_without_retry(monkeypatch, extraction):
    client = install_fake(monkeypatch, extraction, fail_models={PRIMARY_MODEL},
                          error=lambda: busy(429))
    _, used = ge.extract_case("key", PRIMARY_MODEL, [ge.make_doc("a.png", b"x")], DEFAULT_STATION)
    assert used == NEXT_MODEL and client.models.calls == [PRIMARY_MODEL, NEXT_MODEL]


def test_glitched_draft_triggers_repair_call(monkeypatch, extraction):
    bad = extraction.statements[0].model_copy(update={"statement_paragraphs": ["சாலை समीपத்தில்."]})
    client = install_fake(monkeypatch, extraction.model_copy(update={"statements": [bad]}))
    ge.extract_case("key", PRIMARY_MODEL, [ge.make_doc("a.png", b"x")], DEFAULT_STATION)
    assert client.models.calls == [PRIMARY_MODEL, PRIMARY_MODEL]  # draft + repair
