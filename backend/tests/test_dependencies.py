"""Unit tests for the Module 4 IT-Dependencies LLM layer (FR-4.2 / FR-6.8 / NFR-R3).

These exercise the narrative generator in isolation — no live Ollama, no DB:
  - graceful degradation (NFR-R3): unreachable Ollama -> source="manual", blank
    four-part draft, note carries the failure reason.
  - happy path parsing: a canned Ollama response is parsed into the four parts
    and labelled source="LLM".
  - the dependency system prompt is distinct from the exception one (FR-6.8).
  - empty / unparseable model output degrades to observation-only (fallback).
"""

from app.services import narrative
from app.services.narrative import OllamaNarrativeGenerator
from app.services.redaction import Redactor

REDACTOR = Redactor(enabled=False)

CANNED_RESPONSE = (
    "Observation: The revenue recognition report uses an undocumented 1.15 release factor.\n"
    "Risk: Misstated deferred revenue in the monthly close.\n"
    "Root Cause: Consultant-added logic never reviewed against accounting policy.\n"
    "Recommendation: Document and re-approve the factor; add a periodic review control."
)


class _FakeResponse:
    def __init__(self, payload: dict, status: int = 200):
        self._payload = payload
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self):
        return self._payload


def _patch_post(monkeypatch, payload: dict, status: int = 200):
    """Make httpx.Client.post return a canned response (or raise on connection)."""

    def fake_post(self, url, json=None):  # noqa: ARG001
        if status == -1:
            raise ConnectionError("connection refused (simulated)")
        return _FakeResponse(payload, status)

    monkeypatch.setattr("httpx.Client.post", fake_post)


def test_graceful_degradation_when_ollama_unreachable(monkeypatch):
    _patch_post(monkeypatch, {}, status=-1)
    gen = OllamaNarrativeGenerator(base_url="http://127.0.0.1:1", model="llama3.1:8b", timeout=2.0)
    draft, record = gen.generate_dependency_analysis("some doc text", "key_report", REDACTOR)
    assert draft.source == "manual"
    assert (
        draft.observation == ""
        and draft.risk == ""
        and draft.root_cause == ""
        and draft.recommendation == ""
    )
    assert draft.note and "unavailable" in draft.note.lower()
    assert record.success is False
    assert record.error  # logged for auditability (FR-6.6)


def test_happy_path_parses_four_parts(monkeypatch):
    payload = {"message": {"content": CANNED_RESPONSE}}
    _patch_post(monkeypatch, payload)
    gen = OllamaNarrativeGenerator(model="qwen2.5:7b")
    draft, record = gen.generate_dependency_analysis("doc text", "calcul_auto", REDACTOR)
    assert draft.source == "LLM"
    assert draft.model == "qwen2.5:7b"
    assert "1.15 release factor" in draft.observation
    assert "deferred revenue" in draft.risk
    assert "Consultant" in draft.root_cause
    assert "Document and re-approve" in draft.recommendation
    assert record.success is True
    assert record.raw_response == CANNED_RESPONSE


def test_unparseable_output_falls_back_to_observation(monkeypatch):
    payload = {"message": {"content": "no labels here, just prose about the report"}}
    _patch_post(monkeypatch, payload)
    gen = OllamaNarrativeGenerator()
    draft, _ = gen.generate_dependency_analysis("doc", "key_report", REDACTOR)
    # nothing parsed -> whole text dumped into observation (fallback in _parse_four_parts)
    assert draft.observation.startswith("no labels here")
    assert draft.risk == "" and draft.root_cause == "" and draft.recommendation == ""


def test_dependency_prompt_distinct_from_exception_prompt():
    assert narrative.DEPENDENCY_SYSTEM_PROMPT is not narrative.SYSTEM_PROMPT
    assert "Undocumented calculation logic" in narrative.DEPENDENCY_SYSTEM_PROMPT
    assert "it-dependency" in narrative.DEPENDENCY_SYSTEM_PROMPT.lower()
    assert "four labeled sections" in narrative.DEPENDENCY_SYSTEM_PROMPT


def test_redactor_applied_to_document_text(monkeypatch):
    """When PII redaction is on, the document text passed to the model is redacted."""
    captured: dict = {}

    def fake_post(self, url, json=None):  # noqa: ARG001
        captured["user_prompt"] = json["messages"][1]["content"]
        return _FakeResponse({"message": {"content": CANNED_RESPONSE}})

    monkeypatch.setattr("httpx.Client.post", fake_post)
    redactor = Redactor(enabled=True)
    # seed the redaction map with a known value that appears in the doc text
    redactor._map["name:Jane Doe"] = "name-001"
    gen = OllamaNarrativeGenerator()
    gen.generate_dependency_analysis("Reviewed by Jane Doe for the close.", "key_report", redactor)
    assert "name-001" in captured["user_prompt"]
    assert "Jane Doe" not in captured["user_prompt"]
