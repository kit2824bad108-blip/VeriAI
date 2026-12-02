from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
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


def _styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "VTitle", parent=base["Title"], fontSize=17, leading=21, spaceAfter=4
        ),
        "subtitle": ParagraphStyle(
            "VSub", parent=base["Normal"], fontSize=8.5, textColor=colors.HexColor("#555555"),
            leading=11,
        ),
        "h2": ParagraphStyle(
            "VH2", parent=base["Heading2"], fontSize=11.5, spaceBefore=10, spaceAfter=4
        ),
        "body": ParagraphStyle("VBody", parent=base["Normal"], fontSize=9, leading=12.5),
        "small": ParagraphStyle(
            "VSmall", parent=base["Normal"], fontSize=7.8, leading=10, textColor=colors.HexColor("#444444")
        ),
        "evidence": ParagraphStyle(
            "VEvidence", parent=base["Normal"], fontSize=8, leading=10.5,
            leftIndent=8, textColor=colors.HexColor("#222222"),
        ),
    }


def _table(data, widths, header_color="#1f2937"):
    table = Table(data, colWidths=widths, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(header_color)),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    return table


def render_report(data: dict, destination: Path) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    styles = _styles()
    document = SimpleDocTemplate(
        str(destination),
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=18 * mm,
        title=f"VeriAI verification report - application {data['application']['id']}",
        author="VeriAI",
    )
    story = []
    story.append(Paragraph("VeriAI — Preliminary Verification Report", styles["title"]))
    story.append(
        Paragraph(
            "Decision support only. Automated findings are not regulatory decisions and this "
            "report is not an official AICTE document.<br/>"
            f"Generated {escape(data['generated_at'])} by {escape(data['generated_by'])}.",
            styles["subtitle"],
        )
    )
    story.append(Spacer(1, 8))

    application = data["application"]
    institution = data["institution"]
    summary_rows = [
        ["Application", str(application["id"])],
        ["Institution", institution["name"] or "—"],
        ["Institution code", institution["code"] or "—"],
        ["Location", ", ".join(part for part in (institution["city"], institution["state"]) if part) or "—"],
        ["Application type", application["application_type"]],
        ["Academic year", application["academic_year"]],
        ["Workflow status", application["status"]],
        ["Submitted at", application["submitted_at"] or "not submitted"],
    ]
    story.append(_table([[Paragraph("<b>Field</b>", styles["small"]), Paragraph("<b>Value</b>", styles["small"])]] + [
        [Paragraph(escape(label), styles["small"]), Paragraph(escape(value), styles["small"])]
        for label, value in summary_rows
    ], [45 * mm, 125 * mm]))
    story.append(Spacer(1, 6))

    counts = data["severity_counts"]
    compliance_counts = data["compliance_counts"]
    story.append(
        Paragraph(
            f"Findings: {counts['CRITICAL']} critical, {counts['WARNING']} warning, "
            f"{counts['INFO']} informational. "
            f"Rules: {compliance_counts['PASS']} pass, {compliance_counts['FAIL']} fail, "
            f"{compliance_counts['NOT_APPLICABLE']} not applicable, {compliance_counts['ERROR']} error.",
            styles["body"],
        )
    )

    story.append(Paragraph("Compliance rule outcomes", styles["h2"]))
    if data["compliance"]:
        rows = [["Rule", "Version", "Status", "Message"]]
        for item in data["compliance"]:
            rows.append(
                [
                    Paragraph(escape(item["rule_key"]), styles["small"]),
                    Paragraph(escape(item["rule_version"]), styles["small"]),
                    Paragraph(escape(item["status"]), styles["small"]),
                    Paragraph(escape(item["message"]), styles["small"]),
                ]
            )
        story.append(_table(rows, [45 * mm, 16 * mm, 22 * mm, 87 * mm]))
    else:
        story.append(Paragraph("No compliance evaluation has been run for this application.", styles["body"]))

    story.append(PageBreak())
    story.append(Paragraph("Findings and evidence", styles["h2"]))
    if not data["findings"]:
        story.append(Paragraph("No validation findings are recorded.", styles["body"]))
    for finding in data["findings"]:
        story.append(
            Paragraph(
                f"<b>[{escape(finding['severity'])}] {escape(finding['title'])}</b><br/>"
                f"<font size=7.5 color='#555555'>source {escape(finding['source'])} · "
                f"check {escape(finding['check_id'])}"
                + (f" · rule {escape(finding['rule_id'] or '')} v{escape(finding['rule_version'] or '')}" if finding["rule_id"] else "")
                + (f" · model confidence {finding['model_confidence']:.2f}" if finding["model_confidence"] is not None else "")
                + "</font>",
                styles["body"],
            )
        )
        story.append(Paragraph(escape(finding["description"]), styles["body"]))
        for evidence in finding["evidence"]:
            bbox = evidence["bbox"]
            location = (
                f"document {evidence['document_id']}, page {evidence['page']}"
                if evidence["page"] > 0
                else "application-level (explicit absence)"
            )
            if bbox:
                location += (
                    f", bbox ({bbox['x0']:.3f},{bbox['y0']:.3f})-({bbox['x1']:.3f},{bbox['y1']:.3f})"
                )
            story.append(
                Paragraph(
                    f"Evidence ({location}, source {escape(evidence['source'])}): "
                    f"<i>{escape(evidence['extracted_text'][:400])}</i>",
                    styles["evidence"],
                )
            )
        story.append(Spacer(1, 6))

    story.append(Paragraph("Human review decision", styles["h2"]))
    review = data["review"]
    if review:
        story.append(
            Paragraph(
                f"Decision <b>{escape(review['decision'])}</b> recorded by officer "
                f"{review['officer_id']}"
                + (f" ({escape(review['designation'])})" if review.get("designation") else "")
                + f" at {escape(review['recorded_at'])}.<br/>{escape(review['comments'])}",
                styles["body"],
            )
        )
    else:
        story.append(
            Paragraph(
                "No officer decision has been recorded. Automated output alone does not change "
                "the regulatory outcome.",
                styles["body"],
            )
        )

    story.append(Paragraph("Audit trail (most recent 100 actions)", styles["h2"]))
    if data["audit_trail"]:
        rows = [["Action", "Actor id", "HTTP", "When"]]
        for entry in data["audit_trail"][:40]:
            rows.append(
                [
                    Paragraph(escape(entry["action"]), styles["small"]),
                    Paragraph(str(entry["actor_id"] or "—"), styles["small"]),
                    Paragraph(str(entry["status_code"] or "—"), styles["small"]),
                    Paragraph(escape(entry["created_at"] or ""), styles["small"]),
                ]
            )
        story.append(_table(rows, [70 * mm, 20 * mm, 15 * mm, 65 * mm]))
    else:
        story.append(Paragraph("No audit entries recorded for this application.", styles["body"]))

    story.append(Spacer(1, 10))
    story.append(Paragraph("Scope and limitations", styles["h2"]))
    for notice in data["notices"]:
        story.append(Paragraph(f"• {escape(notice)}", styles["small"]))

    document.build(story)
    return destination
