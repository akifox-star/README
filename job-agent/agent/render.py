"""ATS-safe PDF: single column, standard headings, real text, no tables/images/icons."""
from pathlib import Path

from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from xml.sax.saxutils import escape as esc

H = ParagraphStyle("h", fontName="Helvetica-Bold", fontSize=10.5, spaceBefore=7, spaceAfter=2)
B = ParagraphStyle("b", fontName="Helvetica", fontSize=9.3, leading=11.6)
BL = ParagraphStyle("bl", parent=B, leftIndent=11, bulletIndent=2)
T = ParagraphStyle("t", fontName="Helvetica-Bold", fontSize=16, spaceAfter=1)
C = ParagraphStyle("c", parent=B, textColor="#333333")


def build_resume(profile, plan, path):
    c = profile["contact"]
    s = [Paragraph(esc(c["name"].upper()), T),
         Paragraph(esc(" | ".join(x for x in [c["location"], c["phone"], c["email"], c["linkedin"], c["github"]] if x)), C),
         Paragraph("SUMMARY", H), Paragraph(esc(plan["summary"]), B),
         Paragraph("EDUCATION", H)]
    for e in profile["education"]:
        s.append(Paragraph(f"<b>{esc(e['school'])}</b>, {esc(e['place'])} ({esc(e['dates'])}): {esc(e['degree'])}", B))
    s.append(Paragraph("EXPERIENCE", H))
    byid = {e["id"]: e for e in profile["experience"]}
    for eid in plan["experience_order"]:
        e = byid[eid]
        s.append(Spacer(1, 3))
        s.append(Paragraph(f"<b>{esc(e['role'])}</b> — {esc(e['company'])}, {esc(e['place'])} ({esc(e['dates'])})", B))
        for i in plan["bullets"].get(eid, range(len(e["bullets"]))):
            s.append(Paragraph(esc(e["bullets"][i]), BL, bulletText="•"))
    s.append(Paragraph("PUBLICATIONS & HONORS", H))
    for x in profile["publications"] + profile["honors"]:
        s.append(Paragraph(esc(x), BL, bulletText="•"))
    s.append(Paragraph("SKILLS", H))
    s.append(Paragraph(esc(", ".join(plan["skills_order"])), B))
    s.append(Paragraph("LANGUAGES", H))
    s.append(Paragraph(esc(", ".join(profile["skills"]["Languages"])), B))
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    SimpleDocTemplate(str(path), pagesize=letter, leftMargin=40, rightMargin=40, topMargin=34, bottomMargin=34,
                      title=f"{c['name']} - Resume", author=c["name"]).build(s)
