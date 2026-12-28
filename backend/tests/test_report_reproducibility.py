"""FR-5.4 reproducibility — the PDF report embeds each input file's SHA-256 hash
and the rule-pack version so a reviewer can re-run the same inputs against the
same rule pack and reproduce the result set. build_report_pdf is a pure function
over ORM objects, so we test it directly with detached instances (no DB needed).
"""

from datetime import datetime
from io import BytesIO

from pypdf import PdfReader

from app.models import Engagement, ExceptionModel, Extract
from app.services.report import build_report_pdf
from app.services.rule_engine import RULE_PACK_VERSION

KNOWN_SHA256 = "ab12cd34" * 8  # 64 hex chars — a realistic SHA-256 digest


def _pdf_text(pdf_bytes: bytes) -> str:
    """Extract concatenated text from every page (reportlab compresses content
    streams, so a raw byte substring search would miss the text)."""
    reader = PdfReader(BytesIO(pdf_bytes))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def _fake_engagement() -> Engagement:
    return Engagement(
        id="eng-1",
        client_label="Repro Co",
        period="2026H1",
        auditor="A. Auditor",
        run_configs={"1.2": {"restoration_lookback_days": 14}},
    )


def _fake_exception() -> ExceptionModel:
    return ExceptionModel(
        id="exc-1",
        engagement_id="eng-1",
        control_id="1.2",
        rule_id="test_1_2.active_account",
        exception_type="active_account",
        severity="High",
        status="open",
        evidence_rows={"account": "jdoe"},
        evidence_refs=[],
        summary={"account_name": "jdoe"},
        created_at=datetime(2026, 1, 1, 12, 0, 0),
    )


def _fake_extract() -> Extract:
    return Extract(
        id="ext-1",
        engagement_id="eng-1",
        module="access_management",
        source_system="AD",
        filename="users.csv",
        file_hash=KNOWN_SHA256,
        row_count=42,
        stored_path="/tmp/uploads/ext-1/users.csv",
        is_mapped=True,
    )


def _build():
    return build_report_pdf(
        _fake_engagement(),
        [_fake_exception()],
        findings_by_exception={},
        remediations_by_exception={},
        extracts=[_fake_extract()],
        rule_pack_version=RULE_PACK_VERSION,
    )


def test_pdf_is_valid_pdf_with_reproducibility_appendix():
    pdf = _build()
    assert isinstance(pdf, bytes)
    assert pdf.startswith(b"%PDF")
    text = _pdf_text(pdf)
    assert "Reproducibility" in text


def test_pdf_embeds_input_file_sha256():
    text = _pdf_text(_build())
    # The known SHA-256 of the input file appears verbatim in the appendix.
    assert KNOWN_SHA256 in text
    assert "users.csv" in text
    assert "42" in text  # row count


def test_pdf_embeds_rule_pack_version():
    text = _pdf_text(_build())
    assert RULE_PACK_VERSION in text


def test_pdf_embeds_saved_run_config():
    text = _pdf_text(_build())
    # The saved per-control config override key + value are rendered.
    assert "restoration_lookback_days" in text
    assert "14" in text


def test_pdf_renders_without_extracts():
    # No extracts should not crash; the appendix just notes no input files.
    pdf = build_report_pdf(
        _fake_engagement(),
        [],
        findings_by_exception={},
        remediations_by_exception={},
        extracts=[],
        rule_pack_version=RULE_PACK_VERSION,
    )
    assert pdf.startswith(b"%PDF")
    assert "No input files" in _pdf_text(pdf)
