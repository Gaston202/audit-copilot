"""Audit report PDF generator (SRS FR-5.x — export).

Builds a self-contained PDF audit report for an engagement using reportlab
(pure Python, no system libraries — runs in the ACA container). The report has:

  1. Cover page — engagement identity, period, auditor, generated-at.
  2. Executive summary — counts by severity and status.
  3. Per-control sections — every control that has exceptions, with each
     exception's evidence identity, severity, status, the LLM/manual finding
     (Observation / Risk / Root Cause / Recommendation) and the remediation
     audit trail.
  4. Reproducibility appendix (FR-5.4) — input file SHA-256 hashes + row counts,
     the controls that produced exceptions, the saved per-control run configs,
     and the rule-pack version. Lets a reviewer re-run the same inputs against
     the same rule pack and reproduce the result set.

The generator is a pure function over ORM objects so it is straightforward to
unit-test without a running app. All PII handling follows the rest of the app:
evidence rows are rendered verbatim (this is an internal audit artifact, not an
LLM prompt, so the redaction layer does not apply here).
"""

from __future__ import annotations

import io
import json
from datetime import datetime
from typing import Iterable

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.models import Engagement, ExceptionModel, Extract, Finding, RemediationAction

# Accent colour, used for headings and table header fills.
_ACCENT = colors.HexColor("#1D4ED8")
_ACCENT_DARK = colors.HexColor("#1E3A8A")
_INK = colors.HexColor("#1A1A1A")
_MUTED = colors.HexColor("#6B6B6B")
_LINE = colors.HexColor("#D4D4D8")
_ROW_ALT = colors.HexColor("#F7F7F7")
_HIGH = colors.HexColor("#FEE2E2")
_MED = colors.HexColor("#FEF3C7")
_LOW = colors.HexColor("#E0F2FE")

_SEVERITY_FILL = {"High": _HIGH, "Medium": _MED, "Low": _LOW}

_STATUS_LABEL = {
    "open": "Open",
    "accepted": "Accepted",
    "rejected": "Rejected",
    "closed": "Remediated",
    "draft": "Draft",
}


def _styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "title",
            parent=base["Title"],
            fontName="Helvetica-Bold",
            fontSize=22,
            leading=26,
            textColor=_ACCENT_DARK,
            alignment=TA_LEFT,
            spaceAfter=4,
        ),
        "subtitle": ParagraphStyle(
            "subtitle",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=11,
            leading=15,
            textColor=_MUTED,
            spaceAfter=2,
        ),
        "h1": ParagraphStyle(
            "h1",
            parent=base["Heading1"],
            fontName="Helvetica-Bold",
            fontSize=14,
            leading=18,
            textColor=_ACCENT_DARK,
            spaceBefore=10,
            spaceAfter=6,
        ),
        "h2": ParagraphStyle(
            "h2",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=11,
            leading=14,
            textColor=_INK,
            spaceBefore=8,
            spaceAfter=3,
        ),
        "body": ParagraphStyle(
            "body",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9.5,
            leading=13,
            textColor=_INK,
            spaceAfter=3,
        ),
        "muted": ParagraphStyle(
            "muted",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8.5,
            leading=11,
            textColor=_MUTED,
        ),
        "cell": ParagraphStyle(
            "cell",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8.5,
            leading=11,
            textColor=_INK,
        ),
        "cellbold": ParagraphStyle(
            "cellbold",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8.5,
            leading=11,
            textColor=_INK,
        ),
        "cover_meta": ParagraphStyle(
            "cover_meta",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=11,
            leading=16,
            textColor=_INK,
        ),
        "cover_footer": ParagraphStyle(
            "cover_footer",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8.5,
            leading=11,
            textColor=_MUTED,
            alignment=TA_CENTER,
        ),
    }


def _escape(text: object) -> str:
    """Escape for reportlab Paragraph XML and coerce to string."""
    if text is None:
        return ""
    s = str(text)
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _identity_summary(exc: ExceptionModel) -> str:
    """One-line human identity for an exception from its summary dict."""
    s = exc.summary or {}
    for key in (
        "account_name",
        "employee_id",
        "change_id",
        "incident_id",
        "backup_job_id",
        "interface",
        "privileged_role",
    ):
        v = s.get(key)
        if v:
            return str(v)
    # Fallback: join the first couple of summary values.
    vals = [str(v) for v in s.values() if v not in (None, "", [], {})]
    return " · ".join(vals[:3]) if vals else exc.rule_id


def _format_dt(dt: datetime | None) -> str:
    return dt.strftime("%Y-%m-%d %H:%M UTC") if dt else "—"


def build_report_pdf(
    engagement: Engagement,
    exceptions: Iterable[ExceptionModel],
    findings_by_exception: dict[str, Finding],
    remediations_by_exception: dict[str, list[RemediationAction]],
    extracts: Iterable[Extract] | None = None,
    rule_pack_version: str = "unknown",
) -> bytes:
    """Render the engagement audit report to a PDF byte string.

    ``findings_by_exception`` and ``remediations_by_exception`` are lookup maps
    the caller builds (so we don't re-query inside the generator). ``extracts``
    and ``rule_pack_version`` feed the FR-5.4 reproducibility appendix.
    """
    excs = sorted(exceptions, key=lambda e: (e.control_id, e.severity, e.created_at))
    extract_list = list(extracts or [])
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=16 * mm,
        title=f"ITGC Audit Report — {engagement.client_label}",
    )
    s = _styles()
    flow: list = []

    # ── Cover page ────────────────────────────────────────────────────────
    flow.append(Spacer(1, 50 * mm))
    flow.append(Paragraph("ITGC Audit Report", s["title"]))
    flow.append(
        Paragraph("Automated IT General Controls Testing & Evidence Collector", s["subtitle"])
    )
    flow.append(Spacer(1, 18 * mm))

    meta_rows = [
        ["Client", _escape(engagement.client_label)],
        ["Period", _escape(engagement.period or "—")],
        ["Auditor", _escape(engagement.auditor or "—")],
        ["Engagement ID", _escape(engagement.id)],
        ["Generated", _escape(_format_dt(datetime.utcnow()))],
    ]
    meta = Table(
        [[Paragraph(k, s["cellbold"]), Paragraph(v, s["cell"])] for k, v in meta_rows],
        colWidths=[40 * mm, 110 * mm],
    )
    meta.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("LINEBELOW", (0, 0), (-1, -1), 0.25, _LINE),
            ]
        )
    )
    flow.append(meta)
    flow.append(Spacer(1, 30 * mm))
    flow.append(
        Paragraph(
            "Confidential — internal audit workpaper. Findings are generated by a "
            "deterministic rule engine; narratives are LLM-drafted and require "
            "auditor sign-off before reliance.",
            s["cover_footer"],
        )
    )
    flow.append(PageBreak())

    # ── Executive summary ─────────────────────────────────────────────────
    by_sev = {"High": 0, "Medium": 0, "Low": 0}
    by_status: dict[str, int] = {}
    by_control: dict[str, int] = {}
    for e in excs:
        by_sev[e.severity] = by_sev.get(e.severity, 0) + 1
        by_status[e.status] = by_status.get(e.status, 0) + 1
        by_control[e.control_id] = by_control.get(e.control_id, 0) + 1

    flow.append(Paragraph("Executive summary", s["h1"]))
    n_accepted = by_status.get("accepted", 0)
    n_remediated = by_status.get("closed", 0)
    flow.append(
        Paragraph(
            f"{len(excs)} exception(s) across {len(by_control)} control(s). "
            f"{by_sev['High']} High / {by_sev['Medium']} Medium / {by_sev['Low']} Low severity. "
            f"{n_accepted} finding(s) accepted, {n_remediated} exception(s) remediated.",
            s["body"],
        )
    )

    if excs:
        sev_rows = [["Severity", "Count"]]
        for sev in ("High", "Medium", "Low"):
            sev_rows.append([sev, str(by_sev.get(sev, 0))])
        sev_table = Table(sev_rows, colWidths=[60 * mm, 40 * mm], hAlign="LEFT")
        sev_table.setStyle(_summary_style())
        flow.append(Spacer(1, 4 * mm))
        flow.append(sev_table)
    flow.append(PageBreak())

    # ── Per-control sections ──────────────────────────────────────────────
    flow.append(Paragraph("Control findings", s["h1"]))
    if not excs:
        flow.append(Paragraph("No exceptions flagged for this engagement.", s["body"]))
    else:
        for control_id, items in _group_by_control(excs).items():
            flow.append(Spacer(1, 4 * mm))
            flow.append(Paragraph(f"Control {control_id} — {len(items)} exception(s)", s["h2"]))
            for i, exc in enumerate(items, 1):
                flow.extend(
                    _exception_block(exc, i, findings_by_exception, remediations_by_exception, s)
                )

    # ── Reproducibility appendix (FR-5.4) ────────────────────────────────────
    flow.append(PageBreak())
    flow.append(Paragraph("Reproducibility", s["h1"]))
    flow.append(
        Paragraph(
            "The exceptions in this report are produced by a deterministic rule engine. "
            "Re-running the same input files (identified below by their SHA-256 hash) against "
            f"rule-pack version {rule_pack_version} with the same per-control configuration "
            "reproduces this result set.",
            s["body"],
        )
    )

    flow.append(Spacer(1, 3 * mm))
    flow.append(Paragraph("Input files", s["h2"]))
    if extract_list:
        file_rows = [["Filename", "Module", "Source system", "SHA-256", "Rows"]]
        for ext in extract_list:
            file_rows.append(
                [
                    _escape(ext.filename),
                    _escape(ext.module),
                    _escape(ext.source_system),
                    _escape(ext.file_hash or "—"),
                    str(ext.row_count),
                ]
            )
        file_table = Table(
            file_rows,
            colWidths=[50 * mm, 22 * mm, 26 * mm, 52 * mm, 12 * mm],
            hAlign="LEFT",
            repeatRows=1,
        )
        file_table.setStyle(_summary_style())
        flow.append(file_table)
    else:
        flow.append(Paragraph("No input files recorded for this engagement.", s["muted"]))

    flow.append(Spacer(1, 5 * mm))
    flow.append(Paragraph("Tests run & configuration", s["h2"]))
    controls_tested = sorted({e.control_id for e in excs})
    flow.append(
        Paragraph(
            "Controls producing exceptions: "
            + (", ".join(controls_tested) if controls_tested else "none"),
            s["body"],
        )
    )
    flow.append(Paragraph(f"Rule-pack version: {rule_pack_version}", s["body"]))
    run_configs = engagement.run_configs or {}
    if run_configs:
        flow.append(Paragraph("Saved per-control run-config overrides:", s["body"]))
        cfg_rows = [["Control", "Configuration (JSON)"]]
        for control_id in sorted(run_configs):
            cfg_rows.append(
                [_escape(control_id), _escape(json.dumps(run_configs[control_id], default=str))]
            )
        cfg_table = Table(cfg_rows, colWidths=[30 * mm, 132 * mm], hAlign="LEFT", repeatRows=1)
        cfg_table.setStyle(_summary_style())
        flow.append(cfg_table)
    else:
        flow.append(
            Paragraph("No per-control run-config overrides saved (defaults used).", s["muted"])
        )

    # ── Footer on every page ───────────────────────────────────────────────
    def _on_page(canvas, doc_):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(_MUTED)
        canvas.drawString(
            18 * mm, 10 * mm, f"ITGC Audit Report · {engagement.client_label} · {engagement.id}"
        )
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc_.page}")
        canvas.restoreState()

    doc.build(flow, onFirstPage=_on_page, onLaterPages=_on_page)
    return buf.getvalue()


def _group_by_control(excs: list[ExceptionModel]) -> dict[str, list[ExceptionModel]]:
    out: dict[str, list[ExceptionModel]] = {}
    for e in excs:
        out.setdefault(e.control_id, []).append(e)
    return dict(sorted(out.items()))


def _summary_style() -> TableStyle:
    return TableStyle(
        [
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("BACKGROUND", (0, 0), (-1, 0), _ACCENT),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, _ROW_ALT]),
            ("GRID", (0, 0), (-1, -1), 0.25, _LINE),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]
    )


def _exception_block(
    exc: ExceptionModel,
    index: int,
    findings_by_exception: dict[str, Finding],
    remediations_by_exception: dict[str, list[RemediationAction]],
    s: dict[str, ParagraphStyle],
) -> list:
    """One exception → a tinted identity row + the finding + remediation trail."""
    flow: list = []
    sev_fill = _SEVERITY_FILL.get(exc.severity, colors.white)
    identity = _identity_summary(exc)
    status = _STATUS_LABEL.get(exc.status, exc.status)

    head = Table(
        [
            [
                Paragraph(f"#{index}", s["cellbold"]),
                Paragraph(_escape(identity), s["cellbold"]),
                Paragraph(_escape(exc.exception_type), s["cell"]),
                Paragraph(_escape(exc.severity), s["cellbold"]),
                Paragraph(_escape(status), s["cell"]),
            ]
        ],
        colWidths=[10 * mm, 70 * mm, 38 * mm, 18 * mm, 24 * mm],
    )
    head.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, 0), sev_fill),
                ("BACKGROUND", (3, 0), (3, 0), sev_fill),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("GRID", (0, 0), (-1, -1), 0.25, _LINE),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    flow.append(head)

    finding = findings_by_exception.get(exc.id)
    if finding and any(
        [finding.observation, finding.risk, finding.root_cause, finding.recommendation]
    ):
        source_tag = f"Finding · {_STATUS_LABEL.get(finding.status, finding.status)} · source: {finding.source}"
        if finding.model:
            source_tag += f" · model: {finding.model}"
        flow.append(Paragraph(_escape(source_tag), s["muted"]))
        for label, value in (
            ("Observation", finding.observation),
            ("Risk", finding.risk),
            ("Root Cause", finding.root_cause),
            ("Recommendation", finding.recommendation),
        ):
            if value:
                flow.append(Paragraph(f"<b>{label}.</b> {_escape(value)}", s["body"]))
    elif finding and finding.source == "manual":
        flow.append(
            Paragraph(
                f"Finding · {_STATUS_LABEL.get(finding.status, finding.status)} · "
                f"{_escape(finding.note or 'manual draft — fields left blank for manual entry')}",
                s["muted"],
            )
        )
    else:
        flow.append(Paragraph("No finding drafted for this exception.", s["muted"]))

    rems = remediations_by_exception.get(exc.id, [])
    if rems:
        flow.append(Paragraph("Remediation trail", s["muted"]))
        rows = [["When", "By", "Action", "Reference / justification"]]
        for r in rems:
            rows.append(
                [
                    _format_dt(r.created_at),
                    _escape(r.reviewer),
                    _escape(r.action_type),
                    _escape(r.ref_value),
                ]
            )
        rem = Table(rows, colWidths=[30 * mm, 28 * mm, 28 * mm, 74 * mm], hAlign="LEFT")
        rem.setStyle(
            TableStyle(
                [
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("BACKGROUND", (0, 0), (-1, 0), _ACCENT_DARK),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, _ROW_ALT]),
                    ("GRID", (0, 0), (-1, -1), 0.25, _LINE),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ]
            )
        )
        flow.append(rem)

    flow.append(Spacer(1, 4 * mm))
    return flow
