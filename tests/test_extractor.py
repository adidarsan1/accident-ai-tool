"""Extractor tests with a fake Gemini client (no network)."""

from types import SimpleNamespace

import pytest

import gemini_extractor as ge
from config import DEFAULT_STATION, FALLBACK_MODEL, PRIMARY_MODEL

pytestmark = pytest.mark.unit


class FakeModels:
    def __init__(self, result, fail_models=()):
        self.result, self.fail_models, self.calls = result, set(fail_models), []

    def generate_content(self, model, contents, config):
        self.calls.append(model)
        if model in self.fail_models:
            raise ValueError("boom")
        return SimpleNamespace(parsed=self.result, text=None)


class FakeFiles:
    def __init__(self):
        self.deleted = []

    def upload(self, file, config):
        return SimpleNamespace(name="files/1", uri="gs://x", display_name=config.display_name,
                               state=SimpleNamespace(name="ACTIVE"))

    def delete(self, name):
        self.deleted.append(name)


def install_fake(monkeypatch, result, fail_models=()):
    client = SimpleNamespace(models=FakeModels(result, fail_models), files=FakeFiles())
    monkeypatch.setattr(ge.genai, "Client", lambda api_key: client)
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
    assert used == FALLBACK_MODEL
    assert client.models.calls == [PRIMARY_MODEL, FALLBACK_MODEL]
    assert any("fallback" in m for m in messages)


def test_all_models_fail(monkeypatch, extraction):
    install_fake(monkeypatch, extraction, fail_models={PRIMARY_MODEL, FALLBACK_MODEL})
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
    assert used == FALLBACK_MODEL
