"""LLM narrative layer — SRS FR-6.x.

Provider-isolated behind a `NarrativeGenerator` Protocol (SRS NFR-M1) so the
default Ollama implementation can be swapped without touching rule logic.

The default implementation calls a LOCAL Ollama model (no API key, no data leaves
the host). If Ollama is unavailable, we degrade gracefully (SRS NFR-R3): return a
`manual` draft with empty fields so the auditor can fill it in.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Protocol

import httpx

from app.config import settings
from app.services.redaction import Redactor

# ---------------------------------------------------------------------------
# Output types
# ---------------------------------------------------------------------------


@dataclass
class FindingDraft:
    observation: str = ""
    risk: str = ""
    root_cause: str = ""
    recommendation: str = ""
    source: str = "LLM"  # or "manual" on graceful degradation
    model: str | None = None
    note: str | None = None  # e.g. degradation message


@dataclass
class LlmCallRecord:
    success: bool
    duration_ms: int
    raw_response: str
    error: str | None = None
    provider: str = "local"  # "local" (Ollama runtime) | "ollama-cloud" (hosted)


# ---------------------------------------------------------------------------
# Protocol + Ollama implementation
# ---------------------------------------------------------------------------


class NarrativeGenerator(Protocol):
    def generate(
        self, exception_payload: dict, evidence: dict, redactor: Redactor
    ) -> tuple[FindingDraft, LlmCallRecord]: ...

    def generate_dependency_analysis(
        self, document_text: str, kind: str, redactor: Redactor
    ) -> tuple[FindingDraft, LlmCallRecord]: ...


SYSTEM_PROMPT = """You are an IT audit assistant drafting findings in the four-part audit format.
For the given ITGC control exception, produce EXACTLY four labeled sections:

Observation: <what was found, factual, citing the evidence>
Risk: <the audit/financial-reporting risk it creates>
Root Cause: <the most likely underlying cause>
Recommendation: <a concrete remediation the client can act on>

Rules:
- Stay strictly factual; do not invent facts beyond the evidence provided.
- Keep each section to 2-4 sentences.
- Do not include a preamble or closing; start directly with the four labels.
- Use plain language an audit manager can read quickly."""


# Module-specific tailoring preambles, keyed by control_id prefix. Each is
# prepended to the generic four-label contract above so the LLM frames the
# finding in the right control domain (SRS FR-6.1 module-aware narration).
_MODULE_FRAMINGS: dict[str, str] = {
    "1": (
        "This exception is from the Access Management module (ITGC). Frame the "
        "finding around access provisioning / deprovisioning governance, the "
        "principle of least privilege, and segregation of duties over user "
        "access rights.\n\n"
    ),
    "2": (
        "This exception is from the Change Management module (ITGC). Frame the "
        "finding around change approval governance, segregation of duties between "
        "the change requester and approver, and the integrity of pre-production "
        "test evidence for production changes.\n\n"
    ),
    "3": (
        "This exception is from the Computer Operations module (ITGC). Frame the "
        "finding around backup recoverability and restoration-test discipline, "
        "and/or incident-management SLA adherence and timely resolution.\n\n"
    ),
    "4": (
        "This exception is from the IT Dependencies module (ITGC). Frame the "
        "finding around interface reconciliation and data-integrity controls "
        "between source and target systems.\n\n"
    ),
}


def _system_prompt_for(control_id: str | None) -> str:
    """Select the system prompt for a control: the module-specific framing
    (by control_id prefix, e.g. '2' for '2.1') prepended to the generic
    four-label contract. Falls back to the generic SYSTEM_PROMPT when the
    control_id is missing or unmapped. Returns the cached prebuilt
    ``MODULE_SYSTEM_PROMPTS`` entry so callers can compare by identity.
    """
    if not control_id:
        return SYSTEM_PROMPT
    return MODULE_SYSTEM_PROMPTS.get(control_id[:1], SYSTEM_PROMPT)


# Pre-built prompts per module (resolved once at import for stable identity).
MODULE_SYSTEM_PROMPTS: dict[str, str] = {
    prefix: framing + SYSTEM_PROMPT for prefix, framing in _MODULE_FRAMINGS.items()
}


DEPENDENCY_SYSTEM_PROMPT = """You are an IT audit assistant reviewing an IT-dependency artifact for ITGC purposes.
The artifact is either a Key Report configuration document or a "Calcul auto" (automated calculation) formula sheet.
Your job is to flag control weaknesses in EXACTLY four labeled sections:

Observation: <what the document contains, factual; cite the specific logic/field/control you examined>
Risk: <the financial-reporting / operational risk if this logic or control is wrong or absent>
Root Cause: <the most likely underlying cause of the gap>
Recommendation: <a concrete remediation the client can act on>

Focus on, and explicitly call out when present:
- Undocumented calculation logic (a formula or mapping with no documented basis).
- Missing controls (no approval, no review, no exception handling, no reconciliation).
- Unvalidated inputs (user-supplied or interface-fed values used without validation).

Rules:
- Stay strictly factual; do not invent facts beyond the document text provided.
- If the document is well-controlled, say so plainly in the Observation and keep Risk/Root Cause minimal.
- Keep each section to 2-4 sentences.
- Start directly with the four labels; no preamble or closing.
- Use plain language an audit manager can read quickly."""


def _build_user_prompt(exception_payload: dict, evidence: dict) -> str:
    import json

    return (
        "Control exception:\n"
        f"{json.dumps(exception_payload, indent=2, default=str)}\n\n"
        "Supporting evidence rows:\n"
        f"{json.dumps(evidence, indent=2, default=str)}\n\n"
        "Draft the four-part finding now."
    )


def _parse_four_parts(text: str) -> dict[str, str]:
    """Extract Observation/Risk/Root Cause/Recommendation from the model output."""
    sections = {"observation": "", "risk": "", "root_cause": "", "recommendation": ""}
    keys = {
        "observation": "Observation",
        "risk": "Risk",
        "root_cause": "Root Cause",
        "recommendation": "Recommendation",
    }
    # find each header and capture text until the next header
    import re

    pattern = re.compile(
        r"(Observation|Risk|Root Cause|Recommendation)\s*[:\-]\s*(.*?)(?=\n\s*(?:Observation|Risk|Root Cause|Recommendation)\s*[:\-]|\Z)",
        re.DOTALL | re.IGNORECASE,
    )
    matches = {
        m.group(1).lower().replace(" ", "_"): m.group(2).strip() for m in pattern.finditer(text)
    }
    # normalize "rootcause" -> "root_cause"
    if "rootcause" in matches:
        matches["root_cause"] = matches.pop("rootcause")
    for canon, _label in keys.items():
        if canon in matches:
            sections[canon] = matches[canon].strip()
    # fallback: if nothing parsed, dump whole text into observation
    if not any(sections.values()) and text.strip():
        sections["observation"] = text.strip()[:4000]
    return sections


class OllamaNarrativeGenerator:
    """Default NarrativeGenerator — calls Ollama (local runtime or Ollama Cloud).

    Provider selection is driven by ``ollama_api_key``:
    - Key set  -> Ollama Cloud, OpenAI-compatible ``/v1/chat/completions`` with a
      ``Bearer`` token and an OpenAI chat body; response parsed from
      ``choices[0].message.content``. Provider tag: ``ollama-cloud``.
    - No key   -> local Ollama runtime ``/api/chat`` (legacy path, still works for
      keyless local dev). Provider tag: ``local``.

    Both paths share one HTTP helper (``_call_llm``) and reuse ``_parse_four_parts``.
    """

    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        api_key: str | None = None,
        timeout: float = 120.0,
    ):
        self.base_url = base_url or settings.ollama_base_url
        self.model = model or settings.ollama_model
        self.api_key = api_key if api_key is not None else settings.ollama_api_key
        self.timeout = timeout

    @property
    def provider(self) -> str:
        return "ollama-cloud" if self.api_key else "local"

    # -- provider adapter ---------------------------------------------------

    def _endpoint(self) -> str:
        if self.api_key:
            return f"{self.base_url}/v1/chat/completions"
        return f"{self.base_url}/api/chat"

    def _headers(self) -> dict[str, str]:
        # Only the cloud path needs auth; the legacy path must stay header-free
        # so the existing /api/chat contract (and the mock signatures in tests)
        # are unchanged.
        return {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}

    def _build_body(self, system_prompt: str, user_prompt: str) -> dict:
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        if self.api_key:
            # OpenAI chat-completions body shape (Ollama Cloud is OpenAI-compatible)
            return {"model": self.model, "messages": messages, "temperature": 0.2}
        # Legacy Ollama /api/chat body
        return {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": 0.2},  # low for consistency (FR-6.7)
        }

    def _extract_content(self, data: dict) -> str:
        if self.api_key:
            choices = data.get("choices") or [{}]
            return choices[0].get("message", {}).get("content", "")
        return data.get("message", {}).get("content", "")

    def _call_llm(self, system_prompt: str, user_prompt: str) -> tuple[str, LlmCallRecord]:
        """Send one chat completion; return (content, record). No exception leaks.

        On failure the record carries the error string so the caller can build a
        graceful-degradation draft (NFR-R3) without re-catching.
        """
        body = self._build_body(system_prompt, user_prompt)
        start = time.perf_counter()
        try:
            with httpx.Client(timeout=self.timeout) as client:
                if self.api_key:
                    resp = client.post(self._endpoint(), json=body, headers=self._headers())
                else:
                    resp = client.post(self._endpoint(), json=body)
                resp.raise_for_status()
                data = resp.json()
            duration_ms = int((time.perf_counter() - start) * 1000)
            content = self._extract_content(data)
            return content, LlmCallRecord(
                success=True, duration_ms=duration_ms, raw_response=content, provider=self.provider
            )
        except Exception as exc:
            duration_ms = int((time.perf_counter() - start) * 1000)
            return "", LlmCallRecord(
                success=False,
                duration_ms=duration_ms,
                raw_response="",
                error=str(exc),
                provider=self.provider,
            )

    # -- NarrativeGenerator protocol ---------------------------------------

    def generate(
        self, exception_payload: dict, evidence: dict, redactor: Redactor
    ) -> tuple[FindingDraft, LlmCallRecord]:
        payload = redactor.redact_dict(exception_payload)
        ev = redactor.redact_dict(evidence)
        user_prompt = redactor.redact_text(_build_user_prompt(payload, ev))
        system_prompt = _system_prompt_for(exception_payload.get("control_id"))

        content, record = self._call_llm(system_prompt, user_prompt)
        if not record.success:
            # Graceful degradation (NFR-R3)
            return (
                FindingDraft(
                    source="manual",
                    model=self.model,
                    note=f"LLM provider unavailable ({self.provider}): {record.error}. "
                    "Findings left blank for manual entry.",
                ),
                record,
            )
        parts = _parse_four_parts(content)
        return (
            FindingDraft(
                observation=parts["observation"],
                risk=parts["risk"],
                root_cause=parts["root_cause"],
                recommendation=parts["recommendation"],
                source="LLM",
                model=self.model,
            ),
            record,
        )

    def generate_dependency_analysis(
        self, document_text: str, kind: str, redactor: Redactor
    ) -> tuple[FindingDraft, LlmCallRecord]:
        """Module 4 — IT Dependencies document review (FR-4.2 / FR-6.8).

        Reads an uploaded Key Report config / Calcul auto formula sheet and
        flags undocumented logic, missing controls, or unvalidated inputs. The
        output is AI-assisted (NOT a deterministic test) and requires auditor
        sign-off downstream (FR-4.4).
        """
        kind_label = (
            "Key Report configuration"
            if kind == "key_report"
            else "Calcul auto (automated calculation) formula sheet"
        )
        user_prompt = redactor.redact_text(
            f"You are reviewing a {kind_label}.\n\n"
            f'Document content:\n"""\n{document_text}\n"""\n\n'
            "Draft the four-part IT-dependency review now."
        )

        content, record = self._call_llm(DEPENDENCY_SYSTEM_PROMPT, user_prompt)
        if not record.success:
            return (
                FindingDraft(
                    source="manual",
                    model=self.model,
                    note=f"LLM provider unavailable ({self.provider}): {record.error}. "
                    "AI analysis left blank for manual entry.",
                ),
                record,
            )
        parts = _parse_four_parts(content)
        return (
            FindingDraft(
                observation=parts["observation"],
                risk=parts["risk"],
                root_cause=parts["root_cause"],
                recommendation=parts["recommendation"],
                source="LLM",
                model=self.model,
            ),
            record,
        )


def get_narrative_generator() -> NarrativeGenerator:
    """Factory — single place to swap providers (SRS NFR-M1)."""
    return OllamaNarrativeGenerator()


def probe_model() -> tuple[bool, str, str | None]:
    """Lightweight reachability probe for the configured Ollama provider.

    Hits the model-list endpoint with a short timeout (no generation cost):
      - Ollama Cloud (api key set) -> OpenAI-compatible ``/v1/models``.
      - Local Ollama runtime       -> ``/api/tags``.

    Returns ``(reachable, provider, error)``. ``reachable`` is False on any
    connection error, non-2xx, or a timeout. Used by ``/health`` to surface the
    model status in the UI so the auditor knows up front whether narratives will
    be LLM-drafted or fall back to blank manual entry (NFR-R3).
    """
    gen = OllamaNarrativeGenerator()
    endpoint = f"{gen.base_url}/v1/models" if gen.api_key else f"{gen.base_url}/api/tags"
    try:
        with httpx.Client(timeout=3.0) as client:
            resp = client.get(endpoint, headers=gen._headers())
            return (
                resp.is_success,
                gen.provider,
                None if resp.is_success else f"HTTP {resp.status_code}",
            )
    except Exception as exc:  # connection refused, DNS, timeout — all non-fatal
        return False, gen.provider, str(exc)
