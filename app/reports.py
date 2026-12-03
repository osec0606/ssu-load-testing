"""PDF report of every stored test for one URL."""
import io
import json

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from xml.sax.saxutils import escape

TABLE_STYLE = TableStyle([
    ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#292929")),
    ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
    ("ALIGN", (0, 0), (-1, -1), "CENTER"),
    ("BOTTOMPADDING", (0, 0), (-1, 0), 8),
])
MAX_ROWS = 50  # slow-request rows per test, to keep the PDF readable


def _ms(seconds):
    return f"{seconds * 1000:.0f} ms"


def build_pdf(url, results):
    styles = getSampleStyleSheet()
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, title=f"Load test report: {url}")
    story = [Paragraph(f"Load test report for {escape(url)}", styles["Title"])]
    if not results:
        story.append(Paragraph("No tests have been run for this URL yet.", styles["BodyText"]))

    for result in results:
        details = json.loads(result.details)
        story.append(Paragraph(
            f"{escape(result.test_type)} — {result.created_at:%Y-%m-%d %H:%M}", styles["Heading2"]))

        if result.test_type == "health-check":
            rows = [["Server", "Status"]] + [[k, v] for k, v in details.items()]
            story += [_table(rows), Spacer(1, 8)]
        elif "latency" in details:
            lat = details["latency"]
            story.append(_table([
                ["Requests", "Users", "Success", "Throughput", "p50", "p95", "p99", "Max"],
                [details["total_requests"], details["concurrency"],
                 f"{details['success_percentage']:.0f}%", f"{details['throughput_rps']:.1f}/s",
                 _ms(lat["p50"]), _ms(lat["p95"]), _ms(lat["p99"]), _ms(lat["max"])],
            ]))
            slow = details.get("slow_requests", [])[:MAX_ROWS]
            if slow:
                story += [Spacer(1, 6), Paragraph("Requests slower than average", styles["Heading4"]),
                          _table([["Request", "User", "Status", "Time"]] + [
                              [r["number"], r["user"] + 1, r["status"], _ms(r["seconds"])]
                              for r in slow])]
        story += [Spacer(1, 6),
                  Paragraph(escape(result.message).replace("\n", "<br/>"), styles["BodyText"]),
                  Spacer(1, 16)]

    doc.build(story)
    return buffer.getvalue()


def _table(rows):
    table = Table(rows, repeatRows=1)
    table.setStyle(TABLE_STYLE)
    return table
