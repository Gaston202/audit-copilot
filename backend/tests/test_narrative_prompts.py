"""Unit tests for module-specific LLM prompts (Workstream D / SRS FR-6.1).

Verifies that the system prompt sent to Ollama is tailored to the control's
module (Access / Change / Computer Ops / IT Dependencies) and falls back to
the generic prompt when the control_id is missing or unmapped. No live Ollama,
no DB — httpx is monkeypatched so the system message can be inspected.
"""

from app.services.narrative import (
    MODULE_SYSTEM_PROMPTS,
    SYSTEM_PROMPT,
    OllamaNarrativeGenerator,
    _system_prompt_for,
)
from app.services.redaction import Redactor

REDACTOR = Redactor(enabled=False)

CANNED_RESPONSE = (
    "Observation: Factual statement citing evidence.\n"
    "Risk: Audit risk statement.\n"
    "Root Cause: Likely underlying cause.\n"
    "Recommendation: Concrete remediation."
)


class _FakeResponse:
    def __init__(self, payload: dict):
        self._payload = payload
        self.status_code = 200

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


def _capture_system_prompt(monkeypatch) -> dict:
    """Monkeypatch httpx so the system message sent to Ollama is captured."""
    captured: dict = {}

    def fake_post(self, url, json=None):  # noqa: ARG001
        captured["system_prompt"] = json["messages"][0]["content"]
        return _FakeResponse({"message": {"content": CANNED_RESPONSE}})

    monkeypatch.setattr("httpx.Client.post", fake_post)
    return captured


def test_module_prompts_distinct_from_generic():
    for prefix in ("1", "2", "3", "4"):
        prompt = MODULE_SYSTEM_PROMPTS[prefix]
        assert prompt is not SYSTEM_PROMPT
        # each tailored prompt still carries the four-label contract
        assert "four labeled sections" in prompt.lower() or "four labeled" in prompt.lower()


def test_each_module_has_unique_framing():
    framings = {prefix: MODULE_SYSTEM_PROMPTS[prefix] for prefix in ("1", "2", "3", "4")}
    # the four module framings are mutually distinct
    assert len(set(framings.values())) == 4
    assert "Access" in framings["1"]
    assert "Change" in framings["2"]
    assert "backup" in framings["3"].lower() or "operations" in framings["3"].lower()
    assert "interface" in framings["4"].lower() or "reconciliation" in framings["4"].lower()


def test_system_prompt_for_by_control_prefix():
    # 2.x and 3.x resolve to their module prompt
    assert _system_prompt_for("2.1") is MODULE_SYSTEM_PROMPTS["2"]
    assert _system_prompt_for("2.2") is MODULE_SYSTEM_PROMPTS["2"]
    assert _system_prompt_for("3.1") is MODULE_SYSTEM_PROMPTS["3"]
    assert _system_prompt_for("3.2") is MODULE_SYSTEM_PROMPTS["3"]
    assert _system_prompt_for("4.3") is MODULE_SYSTEM_PROMPTS["4"]
    assert _system_prompt_for("1.1") is MODULE_SYSTEM_PROMPTS["1"]


def test_system_prompt_for_falls_back_when_missing():
    assert _system_prompt_for(None) is SYSTEM_PROMPT
    assert _system_prompt_for("") is SYSTEM_PROMPT
    # unmapped prefix (no module framing) -> generic
    assert _system_prompt_for("9.9") is SYSTEM_PROMPT


def test_generate_uses_module_prompt_for_module2(monkeypatch):
    captured = _capture_system_prompt(monkeypatch)
    gen = OllamaNarrativeGenerator(model="qwen2.5:7b")
    gen.generate(
        {"control_id": "2.1", "exception_type": "change_no_test_evidence"},
        {"change_id": "CHG-1001"},
        REDACTOR,
    )
    assert captured["system_prompt"] is MODULE_SYSTEM_PROMPTS["2"]
    assert "Change Management" in captured["system_prompt"]


def test_generate_uses_module_prompt_for_module3(monkeypatch):
    captured = _capture_system_prompt(monkeypatch)
    gen = OllamaNarrativeGenerator()
    gen.generate(
        {"control_id": "3.2", "exception_type": "incident_sla_breach"},
        {"incident_id": "INC-001"},
        REDACTOR,
    )
    assert captured["system_prompt"] is MODULE_SYSTEM_PROMPTS["3"]


def test_generate_uses_module_prompt_for_module4(monkeypatch):
    captured = _capture_system_prompt(monkeypatch)
    gen = OllamaNarrativeGenerator()
    gen.generate(
        {"control_id": "4.3", "exception_type": "interface_no_reconciliation"},
        {"source_system": "ERP"},
        REDACTOR,
    )
    assert captured["system_prompt"] is MODULE_SYSTEM_PROMPTS["4"]


def test_generate_falls_back_to_generic_without_control_id(monkeypatch):
    captured = _capture_system_prompt(monkeypatch)
    gen = OllamaNarrativeGenerator()
    gen.generate({"exception_type": "active_account"}, {"account": "svc-1"}, REDACTOR)
    assert captured["system_prompt"] is SYSTEM_PROMPT
