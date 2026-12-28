"""Provider-adapter tests (spec §4.5) — Ollama Cloud vs local Ollama.

These exercise the provider selection in ``OllamaNarrativeGenerator`` without any
network (httpx is monkeypatched):

- Key present  -> POST ``{base_url}/v1/chat/completions`` with an ``Authorization:
                  Bearer`` header and an OpenAI chat-completions body; the response
                  is parsed from ``choices[0].message.content``; provider tag is
                  ``ollama-cloud``.
- Key absent   -> legacy ``{base_url}/api/chat`` path, no auth header, Ollama body
                  (``stream``/``options``), provider tag ``local``.

The adapter is shared by ``generate()`` and ``generate_dependency_analysis()``, so
both are covered.
"""

from app.services.narrative import OllamaNarrativeGenerator
from app.services.redaction import Redactor

REDACTOR = Redactor(enabled=False)

CANNED = "Observation: o.\nRisk: r.\nRoot Cause: rc.\nRecommendation: rec."


class _FakeResponse:
    def __init__(self, payload: dict):
        self._payload = payload
        self.status_code = 200

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


def _patch_post(monkeypatch, payload: dict, captured: dict):
    """Monkeypatch httpx.Client.post, capturing url/headers/body."""

    def fake_post(self, url, json=None, headers=None):  # noqa: ARG001
        captured["url"] = url
        captured["headers"] = headers
        captured["body"] = json
        return _FakeResponse(payload)

    monkeypatch.setattr("httpx.Client.post", fake_post)


# ---------------------------------------------------------------------------
# Cloud path (key present)
# ---------------------------------------------------------------------------


def test_cloud_path_targets_openai_endpoint_with_bearer(monkeypatch):
    captured: dict = {}
    _patch_post(monkeypatch, {"choices": [{"message": {"content": CANNED}}]}, captured)

    gen = OllamaNarrativeGenerator(
        base_url="https://ollama-cloud.example.com", model="qwen3:8b", api_key="sk-test"
    )
    draft, record = gen.generate({"control_id": "1.1"}, {"x": 1}, REDACTOR)

    # request shape
    assert captured["url"].endswith("/v1/chat/completions")
    assert captured["headers"] == {"Authorization": "Bearer sk-test"}
    body = captured["body"]
    assert body["model"] == "qwen3:8b"
    assert body["messages"][0]["role"] == "system"
    assert body["messages"][1]["role"] == "user"
    # OpenAI body — no Ollama-specific fields
    assert "stream" not in body
    assert "options" not in body

    # provider recorded + parsed from choices[0]
    assert record.provider == "ollama-cloud"
    assert record.success is True
    assert draft.source == "LLM"
    assert draft.observation == "o."
    assert draft.model == "qwen3:8b"  # draft.model stays the raw model name


def test_cloud_path_dependency_review_uses_openai_endpoint(monkeypatch):
    captured: dict = {}
    _patch_post(monkeypatch, {"choices": [{"message": {"content": CANNED}}]}, captured)

    gen = OllamaNarrativeGenerator(api_key="sk-test")
    draft, record = gen.generate_dependency_analysis("doc text", "key_report", REDACTOR)

    assert captured["url"].endswith("/v1/chat/completions")
    assert captured["headers"]["Authorization"] == "Bearer sk-test"
    assert record.provider == "ollama-cloud"
    assert draft.source == "LLM"


def test_cloud_degradation_records_provider_and_keeps_model_raw(monkeypatch):
    def fake_post(self, url, json=None, headers=None):  # noqa: ARG001
        raise ConnectionError("cloud unreachable")

    monkeypatch.setattr("httpx.Client.post", fake_post)

    gen = OllamaNarrativeGenerator(
        base_url="https://ollama-cloud.example.com", api_key="sk-test", timeout=2.0
    )
    draft, record = gen.generate({"control_id": "1.1"}, {}, REDACTOR)

    assert record.success is False
    assert record.provider == "ollama-cloud"  # provider recorded even on failure
    assert draft.source == "manual"
    assert draft.model == gen.model  # raw model name, never provider-tagged
    assert "unavailable" in draft.note.lower()


# ---------------------------------------------------------------------------
# Legacy path (no key)
# ---------------------------------------------------------------------------


def test_legacy_path_targets_api_chat_without_auth(monkeypatch):
    captured: dict = {}
    _patch_post(monkeypatch, {"message": {"content": CANNED}}, captured)

    gen = OllamaNarrativeGenerator(base_url="http://localhost:11434", model="llama3.1:8b")
    draft, record = gen.generate({"control_id": "1.1"}, {"x": 1}, REDACTOR)

    # request shape
    assert captured["url"].endswith("/api/chat")
    assert captured["headers"] is None  # no auth header on the legacy path
    body = captured["body"]
    assert "stream" in body  # Ollama legacy field present
    assert "options" in body

    # provider recorded
    assert record.provider == "local"
    assert draft.source == "LLM"
    assert draft.model == "llama3.1:8b"


def test_provider_defaults_to_settings_value(monkeypatch):
    """When api_key is not passed, the provider is decided by settings.ollama_api_key."""
    captured: dict = {}
    _patch_post(monkeypatch, {"message": {"content": CANNED}}, captured)

    # No api_key kwarg -> falls back to settings.ollama_api_key (None in test env)
    gen = OllamaNarrativeGenerator()
    assert gen.provider == "local"
    gen.generate({"control_id": "1.1"}, {}, REDACTOR)
    assert captured["url"].endswith("/api/chat")
