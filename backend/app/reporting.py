"""Builds the report of ONE test (numbers + AI feedback + roadmap) and its PDF."""
import asyncio
import io
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .agents import ReportGenerator, RoadmapAgent


def label_for(percent: float) -> str:
    return ("Placement ready" if percent >= 80 else "Good, keep polishing" if percent >= 60
            else "Developing" if percent >= 40 else "Beginner")


def compute_stats(session: dict) -> dict:
    answered = [q for q in session["questions"] if "score_fraction" in q]
    marks = sum(q["score_fraction"] for q in answered)
    total = session["total_questions"]
    percent = round(100 * marks / total, 1) if total else 0
    concepts = []
    for name, s in session["stats"].items():
        concepts.append({"concept": name, "attempts": s["attempts"], "percent": round(100 * s["score"] / s["attempts"])})
    concepts.sort(key=lambda c: c["percent"])           # weakest first
    return {"percent": percent, "marks": round(marks, 1), "total": total, "label": label_for(percent),
            "correct": sum(1 for q in answered if q.get("correct")), "concepts": concepts}


async def build_report(session: dict) -> dict:
    stats = compute_stats(session)
    summary = {
        "topic": session["topic_name"], "percent": stats["percent"],
        "marks": f"{stats['marks']}/{stats['total']}",
        "weak_concepts": [c for c in stats["concepts"] if c["percent"] < 50][:8],
        "strong_concepts": [c for c in reversed(stats["concepts"]) if c["percent"] >= 75][:6],
    }
    feedback, roadmap = await asyncio.gather(ReportGenerator.run(summary), RoadmapAgent.run(summary))
    stats["feedback"], stats["roadmap"] = feedback, roadmap
    return stats


def make_pdf(report: dict, session: dict, student: str) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm, title="PlaceReady report")
    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Title"], textColor=colors.HexColor("#1e3a8a"), fontSize=20)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], textColor=colors.HexColor("#1e3a8a"), spaceBefore=10)
    body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=10, leading=14)
    small = ParagraphStyle("s", parent=body, fontSize=9, textColor=colors.HexColor("#475569"))

    def p(text, style=body):
        return Paragraph(escape(str(text)), style)

    def bullets(items):
        return [Paragraph("&bull; " + escape(str(i)), body) for i in items]

    def grid(header_bg):
        return TableStyle([("BACKGROUND", (0, 0), (-1, 0), header_bg), ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                           ("VALIGN", (0, 0), (-1, -1), "TOP"), ("FONTSIZE", (0, 0), (-1, -1), 9)])

    fb = report["feedback"]
    story = [p("PlaceReady - Test Report", h1), p(f"Student: {student}"),
             p(f"Test: {session['title']}  |  Date: {session['created_at'].strftime('%d %b %Y')}", small),
             p(f"Score: {report['marks']} / {report['total']} ({report['percent']}%) - {report['label']}", h2),
             p(fb.get("summary", "")),
             p("Strong points", h2)] + bullets(fb.get("strengths", [])) \
        + [p("Weak points", h2)] + bullets(fb.get("weaknesses", [])) \
        + [p("How to improve", h2)] + bullets(fb.get("improvements", []))

    rows = [["Concept", "Questions", "Score %"]] + [[c["concept"], c["attempts"], c["percent"]] for c in report["concepts"]]
    t = Table(rows, colWidths=[100 * mm, 30 * mm, 30 * mm])
    t.setStyle(grid(colors.HexColor("#dbeafe")))
    story += [p("Concept-wise score", h2), t]

    story += [PageBreak(), p(f"{len(report['roadmap'])}-Day Roadmap", h1)]
    rows = [["Day", "Focus", "Tasks", "Hrs"]]
    for d in report["roadmap"]:
        rows.append([d["day"], Paragraph(escape(d["focus"]), small),
                     Paragraph("<br/>".join("&bull; " + escape(x) for x in d["tasks"]), small), d["hours"]])
    t = Table(rows, colWidths=[12 * mm, 40 * mm, 108 * mm, 12 * mm], repeatRows=1)
    t.setStyle(grid(colors.HexColor("#fef3c7")))
    story.append(t)

    story += [PageBreak(), p("Question review", h1)]
    for q in session["questions"]:
        if "score_fraction" not in q:
            continue
        if q["qtype"] == "mcq":
            yours = q["options"][q["selected_index"]] if q.get("selected_index") is not None else "-"
            right = q["options"][q["correct_index"]]
        else:
            yours, right = q.get("answer") or "-", q.get("model_answer", "")
        story += [p(f"Q{q['index'] + 1}. {q['question']}  ({round(q['score_fraction'], 2)} / 1)", ParagraphStyle("q", parent=body, fontName="Helvetica-Bold")),
                  p(f"Your answer: {yours}", small), p(f"Correct answer: {right}", small), Spacer(1, 6)]
    doc.build(story)
    return buf.getvalue()
