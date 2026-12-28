"""Optional PII redaction (SRS FR-6.5 / SEC-4).

Off by default — the LLM runs locally via Ollama, so data never leaves the host.
When enabled, direct identifiers are replaced with stable pseudonyms so findings
can be de-anonymized later using the retained map.
"""

from __future__ import annotations

from dataclasses import dataclass, field

_PII_KEYS = ("employee_id", "account_name", "name", "full_name", "display_name", "email")


@dataclass
class Redactor:
    enabled: bool = False
    _map: dict[str, str] = field(default_factory=dict)
    _counter: int = 0

    def _pseudo(self, kind: str, value: str) -> str:
        key = f"{kind}:{value}"
        if key not in self._map:
            self._counter += 1
            self._map[key] = f"{kind}-{self._counter:03d}"
        return self._map[key]

    def redact_dict(self, d: dict) -> dict:
        if not self.enabled:
            return d
        out = {}
        for k, v in d.items():
            if k in _PII_KEYS and v:
                kind = "user" if k in ("employee_id", "account_name") else "name"
                out[k] = self._pseudo(kind, str(v))
            else:
                out[k] = v
        return out

    def redact_text(self, text: str) -> str:
        """Replace any mapped identifier values that appear in free text."""
        if not self.enabled or not text:
            return text
        redacted = text
        # longest values first to avoid partial overlaps
        for original, pseudo in sorted(self._map.items(), key=lambda kv: len(kv[0]), reverse=True):
            kind, value = original.split(":", 1)
            if value and value in redacted:
                redacted = redacted.replace(value, pseudo)
        return redacted

    @property
    def map(self) -> dict[str, str]:
        return dict(self._map)
