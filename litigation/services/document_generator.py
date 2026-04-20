"""
Generate formatted .docx legal documents from AI-generated content.

Formatting follows standard Indian legal document conventions:
- A4 paper, 1-inch margins
- Times New Roman 12pt body, 14pt bold headings
- 1.5 line spacing
- Header: client name | PAN | AY
- Footer: page numbers
"""

import re
from datetime import date
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from docx.oxml import OxmlElement


DOC_TYPE_FILENAME_MAP = {
    "response": "Response_to_Notice",
    "grounds": "Grounds_of_Appeal",
    "facts": "Statement_of_Facts",
    "detailed": "Detailed_Submission",
}


def save_legal_docx(content: str, doc_type: str, client, case, output_dir: Path) -> Path:
    """
    Convert the AI-generated text content to a print-ready formatted .docx file.
    Returns the path to the saved file.
    """
    doc = _create_base_document()
    _add_header(doc, client.name, client.pan, case.assessment_year)
    _add_footer(doc)
    _render_legal_doc(doc, content, doc_type, client, case)

    doc_label = DOC_TYPE_FILENAME_MAP.get(doc_type, "Document")
    filename = f"{doc_label}_{case.assessment_year}_{client.pan}_{date.today().strftime('%Y%m%d')}.docx"
    output_dir.mkdir(parents=True, exist_ok=True)
    file_path = output_dir / filename
    doc.save(str(file_path))
    return file_path


def save_summary_docx(summary: str, notice, client, ay_folder: Path) -> Path:
    """Save an AI-generated notice summary as a professionally formatted .docx.
    Supports the new 11-section comprehensive CA/litigation analysis format."""
    doc = _create_base_document()
    _add_header(doc, client.name, client.pan, notice.assessment_year)
    _add_footer(doc)

    # ── Parse the raw summary into numbered sections ──────────────
    secs = _parse_summary_sections(summary)

    # ── TITLE BLOCK ───────────────────────────────────────────────
    title_p = doc.add_paragraph()
    title_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _shade_paragraph_bg(title_p, "1A3C6E")
    title_p.paragraph_format.space_before = Pt(0)
    title_p.paragraph_format.space_after  = Pt(0)
    tr = title_p.add_run("  COMPREHENSIVE NOTICE / ORDER ANALYSIS  ")
    tr.bold = True
    tr.font.size = Pt(15)
    tr.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    sub_p = doc.add_paragraph()
    sub_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _shade_paragraph_bg(sub_p, "E8EEF7")
    sub_p.paragraph_format.space_before = Pt(0)
    sub_p.paragraph_format.space_after  = Pt(10)
    sr = sub_p.add_run(
        f"  {client.name}   |   PAN: {client.pan}"
        f"   |   Section {notice.section or '—'}"
        f"   |   {notice.assessment_year}  "
    )
    sr.font.size = Pt(10)
    sr.bold = True
    sr.font.color.rgb = RGBColor(0x1A, 0x3C, 0x6E)

    # ── DATE BAR: Issue Date | Due Date | Section | Demand ────────
    date_tbl = doc.add_table(rows=1, cols=4)
    date_tbl.style = "Table Grid"
    date_cells_data = [
        ("Issue Date",  notice.issued_date.strftime("%d %B %Y") if notice.issued_date else "—"),
        ("Due Date",    notice.due_date.strftime("%d %B %Y") if notice.due_date else "—"),
        ("Section",     notice.section or "—"),
        ("Demand",      f"Rs. {notice.demand_amount:,.0f}" if notice.demand_amount else "NIL"),
    ]
    for ci, (label, value) in enumerate(date_cells_data):
        cell = date_tbl.cell(0, ci)
        _shade_cell(cell, "FFF8E1" if ci % 2 == 0 else "FFFDE7")
        p = cell.paragraphs[0]
        p.clear()
        lr = p.add_run(label + "\n")
        lr.bold = True
        lr.font.size = Pt(8)
        lr.font.color.rgb = RGBColor(0x55, 0x55, 0x55)
        vr = p.add_run(value)
        vr.bold = True
        vr.font.size = Pt(11)
        vr.font.color.rgb = RGBColor(0xC0, 0x39, 0x2B) if "Due" in label else RGBColor(0x1A, 0x3C, 0x6E)
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_paragraph().paragraph_format.space_after = Pt(6)

    # ── SECTION 1: Basic Details ──────────────────────────────────
    s1 = secs.get("1", "")
    if s1:
        _add_section_heading(doc, "1. BASIC DETAILS", color="1A3C6E")
        _render_bullets_in_doc(doc, s1, bullet_color=RGBColor(0x1A, 0x3C, 0x6E), bg="EBF4FF")

    # ── SECTION 2 & 3: Jurisdiction LEFT | Nature RIGHT ───────────
    s2, s3 = secs.get("2", ""), secs.get("3", "")
    if s2 or s3:
        tbl23 = doc.add_table(rows=1, cols=2)
        tbl23.style = "Table Grid"
        _set_col_width(tbl23, 0, Inches(3.2))
        _set_col_width(tbl23, 1, Inches(3.2))

        hdr_left = tbl23.cell(0, 0)
        hdr_right = tbl23.cell(0, 1)
        _shade_cell(hdr_left,  "7B2D8B")
        _shade_cell(hdr_right, "0D6238")
        _cell_bold_text(hdr_left,  "JURISDICTION & LEGAL VALIDITY", RGBColor(0xFF, 0xFF, 0xFF), Pt(9))
        _cell_bold_text(hdr_right, "NATURE OF PROCEEDINGS",         RGBColor(0xFF, 0xFF, 0xFF), Pt(9))

        tbl23.add_row()
        cl = tbl23.cell(1, 0)
        cr = tbl23.cell(1, 1)
        _shade_cell(cl, "F9F0FF")
        _shade_cell(cr, "EBF4F0")
        _fill_cell_lines(cl, s2)
        _fill_cell_lines(cr, s3)
        doc.add_paragraph().paragraph_format.space_after = Pt(4)

    # ── SECTION 4: Issue-wise Analysis ───────────────────────────
    s4 = secs.get("4", "")
    if s4:
        _add_section_heading(doc, "4. ISSUE-WISE ANALYSIS", color="C0392B")
        issues_list = _extract_numbered_items(s4)
        if issues_list:
            for idx, issue in enumerate(issues_list, 1):
                itbl = doc.add_table(rows=1, cols=1)
                itbl.style = "Table Grid"
                ihdr = itbl.cell(0, 0)
                _shade_cell(ihdr, "FCE4E4")
                ih_p = ihdr.paragraphs[0]
                ih_p.clear()
                ih_r = ih_p.add_run(f"  Issue {idx}: {issue['title']}")
                ih_r.bold = True
                ih_r.font.size = Pt(10)
                ih_r.font.color.rgb = RGBColor(0xC0, 0x39, 0x2B)
                if issue["body"]:
                    body_row = itbl.add_row()
                    bc = body_row.cells[0]
                    bp = bc.paragraphs[0]
                    bp.clear()
                    body_snippet = " ".join(issue["body"].split())[:300]
                    if len(" ".join(issue["body"].split())) > 300:
                        body_snippet += "…"
                    br = bp.add_run("  " + body_snippet)
                    br.font.size = Pt(10)
                    br.font.color.rgb = RGBColor(0x33, 0x33, 0x33)
                    bp.paragraph_format.space_after = Pt(2)
                doc.add_paragraph().paragraph_format.space_after = Pt(3)
        else:
            p = doc.add_paragraph()
            _parse_bold_text(p, s4[:1200])

    # ── SECTION 5 & 6: Natural Justice LEFT | Procedural RIGHT ───
    s5, s6 = secs.get("5", ""), secs.get("6", "")
    if s5 or s6:
        tbl56 = doc.add_table(rows=1, cols=2)
        tbl56.style = "Table Grid"
        _set_col_width(tbl56, 0, Inches(3.2))
        _set_col_width(tbl56, 1, Inches(3.2))

        h56_left  = tbl56.cell(0, 0)
        h56_right = tbl56.cell(0, 1)
        _shade_cell(h56_left,  "D97706")
        _shade_cell(h56_right, "9B2335")
        _cell_bold_text(h56_left,  "PRINCIPLES OF NATURAL JUSTICE", RGBColor(0xFF, 0xFF, 0xFF), Pt(9))
        _cell_bold_text(h56_right, "PROCEDURAL DEFECTS",            RGBColor(0xFF, 0xFF, 0xFF), Pt(9))

        tbl56.add_row()
        cl56 = tbl56.cell(1, 0)
        cr56 = tbl56.cell(1, 1)
        _shade_cell(cl56, "FFFBEB")
        _shade_cell(cr56, "FFF0F0")
        _fill_cell_lines(cl56, s5)
        _fill_cell_lines(cr56, s6)
        doc.add_paragraph().paragraph_format.space_after = Pt(4)

    # ── SECTION 7: Tax & Penalty Exposure ────────────────────────
    s7 = secs.get("7", "")
    if s7:
        _add_section_heading(doc, "7. TAX & PENALTY EXPOSURE", color="B45309")
        _render_bullets_in_doc(doc, s7, bullet_color=RGBColor(0xB4, 0x53, 0x09), bg="FFFBEB")

    # ── SECTION 8: Risk Assessment ────────────────────────────────
    s8 = secs.get("8", "")
    if s8:
        s8_upper = s8.upper()
        if "HIGH" in s8_upper[:80]:
            risk_color, risk_bg, risk_label = "C0392B", "FFF5F5", "🔴 HIGH RISK"
        elif "MODERATE" in s8_upper[:80]:
            risk_color, risk_bg, risk_label = "D97706", "FFFBEB", "🟡 MODERATE RISK"
        else:
            risk_color, risk_bg, risk_label = "0D6238", "F0FFF4", "🟢 LOW RISK"

        _add_section_heading(doc, f"8. RISK ASSESSMENT — {risk_label}", color=risk_color)
        _render_bullets_in_doc(doc, s8,
                               bullet_color=RGBColor(*bytes.fromhex(risk_color)),
                               bg=risk_bg)

    # ── SECTION 9: Strategy & Next Steps ─────────────────────────
    s9 = secs.get("9", "")
    if s9:
        _add_section_heading(doc, "9. STRATEGY & NEXT STEPS", color="0D6238")
        action_list9 = _extract_numbered_items(s9)
        if action_list9:
            for idx, action in enumerate(action_list9, 1):
                atbl = doc.add_table(rows=1, cols=1)
                atbl.style = "Table Grid"
                ahdr = atbl.cell(0, 0)
                _shade_cell(ahdr, "E8F5E9")
                ah_p = ahdr.paragraphs[0]
                ah_p.clear()
                ah_r = ah_p.add_run(f"  {idx}. {action['title']}")
                ah_r.bold = True
                ah_r.font.size = Pt(10)
                ah_r.font.color.rgb = RGBColor(0x0D, 0x62, 0x38)
                if action["body"]:
                    body_row = atbl.add_row()
                    bc = body_row.cells[0]
                    bp = bc.paragraphs[0]
                    bp.clear()
                    body_snippet = " ".join(action["body"].split())[:300]
                    if len(" ".join(action["body"].split())) > 300:
                        body_snippet += "…"
                    br = bp.add_run("  " + body_snippet)
                    br.font.size = Pt(10)
                    br.font.color.rgb = RGBColor(0x33, 0x33, 0x33)
                    bp.paragraph_format.space_after = Pt(2)
                doc.add_paragraph().paragraph_format.space_after = Pt(3)
        else:
            _render_bullets_in_doc(doc, s9, bullet_color=RGBColor(0x0D, 0x62, 0x38), bg="F0FFF4")

    # ── SECTION 10: Deadlines & Critical Dates ────────────────────
    s10 = secs.get("10", "")
    if s10:
        _add_section_heading(doc, "10. DEADLINES & CRITICAL DATES", color="1A3C6E")
        _render_bullets_in_doc(doc, s10, bullet_color=RGBColor(0x1A, 0x3C, 0x6E), bg="FFF8E1")

    # ── SECTION 11: Drafting Support ─────────────────────────────
    s11 = secs.get("11", "")
    if s11:
        _add_section_heading(doc, "11. DRAFTING SUPPORT — REPLY / APPEAL SKELETON", color="2563EB")
        grounds_list = _extract_numbered_items(s11)
        if grounds_list:
            for idx, ground in enumerate(grounds_list, 1):
                gtbl = doc.add_table(rows=1, cols=1)
                gtbl.style = "Table Grid"
                ghdr = gtbl.cell(0, 0)
                _shade_cell(ghdr, "EFF6FF")
                gh_p = ghdr.paragraphs[0]
                gh_p.clear()
                gh_r = gh_p.add_run(f"  Ground {idx}: {ground['title']}")
                gh_r.bold = True
                gh_r.font.size = Pt(10)
                gh_r.font.color.rgb = RGBColor(0x25, 0x63, 0xEB)
                if ground["body"]:
                    body_row = gtbl.add_row()
                    bc = body_row.cells[0]
                    bp = bc.paragraphs[0]
                    bp.clear()
                    body_snippet = " ".join(ground["body"].split())[:300]
                    if len(" ".join(ground["body"].split())) > 300:
                        body_snippet += "…"
                    br = bp.add_run("  " + body_snippet)
                    br.font.size = Pt(10)
                    br.font.color.rgb = RGBColor(0x33, 0x33, 0x33)
                doc.add_paragraph().paragraph_format.space_after = Pt(3)
        else:
            _render_bullets_in_doc(doc, s11, bullet_color=RGBColor(0x25, 0x63, 0xEB), bg="EFF6FF")

    # ── CONFIDENTIALITY FOOTER ─────────────────────────────────────
    _add_horizontal_line(doc)
    conf = doc.add_paragraph()
    conf.alignment = WD_ALIGN_PARAGRAPH.CENTER
    conf_run = conf.add_run("CONFIDENTIAL — Prepared for internal use by the tax practitioner")
    conf_run.font.size = Pt(8)
    conf_run.font.color.rgb = RGBColor(0x99, 0x99, 0x99)
    conf_run.italic = True
    gen = doc.add_paragraph()
    gen.alignment = WD_ALIGN_PARAGRAPH.CENTER
    gen.add_run(f"Generated on {date.today().strftime('%d %B %Y')} using Litigation Tool").font.size = Pt(8)

    filename = f"Summary_{notice.assessment_year}_{client.pan}_{date.today().strftime('%Y%m%d')}.docx"
    ay_folder.mkdir(parents=True, exist_ok=True)
    file_path = ay_folder / filename
    doc.save(str(file_path))
    return file_path


def _render_bullets_in_doc(doc: Document, text: str, bullet_color: RGBColor, bg: str):
    """Render a bullet-list section in the document with shaded background."""
    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
    for ln in lines[:20]:
        ln_clean = re.sub(r"^[-•*]\s*", "", ln)
        p = doc.add_paragraph()
        _shade_paragraph_bg(p, bg)
        p.paragraph_format.left_indent = Inches(0.15)
        p.paragraph_format.space_after = Pt(1)
        bullet_r = p.add_run("• ")
        bullet_r.font.color.rgb = bullet_color
        bullet_r.font.size = Pt(10)
        _parse_bold_text(p, ln_clean)
        for r in p.runs[1:]:
            r.font.size = Pt(10)
    doc.add_paragraph().paragraph_format.space_after = Pt(4)


# ── Summary helpers ────────────────────────────────────────────────────────

def _parse_summary_sections(raw: str) -> dict:
    """Split the AI summary text into numbered sections (by ## heading)."""
    sections = {}
    current_key = None
    current_lines = []
    for line in raw.split("\n"):
        m = re.match(r"^##\s+(\d+)[.\s]*(.*)", line.strip())
        if m:
            if current_key is not None:
                sections[current_key] = "\n".join(current_lines).strip()
            current_key = m.group(1)
            current_lines = []
        else:
            if current_key is not None:
                current_lines.append(line)
    if current_key is not None:
        sections[current_key] = "\n".join(current_lines).strip()
    return sections


def _extract_numbered_items(text: str) -> list:
    """
    Parse numbered items from the text, e.g. '1. **Title** - body'.
    Returns list of {title, body} dicts.
    """
    items = []
    lines = text.split("\n")
    current = None
    for line in lines:
        stripped = line.strip()
        # New numbered item
        m = re.match(r"^\d+\.\s+\*\*(.*?)\*\*\s*(.*)", stripped)
        if not m:
            m = re.match(r"^\d+\.\s+(.*)", stripped)
            if m:
                title = m.group(1).strip(" *")
                body_rest = ""
            else:
                title = None
        else:
            title = m.group(1).strip()
            body_rest = m.group(2).strip(" -–") if m.lastindex >= 2 else ""

        if title:
            if current:
                items.append(current)
            current = {"title": title, "body": body_rest}
        else:
            # Append to current body (strip bullet chars)
            if current and stripped and not stripped.startswith("##"):
                body_line = re.sub(r"^\s*[-•*]\s*", "", stripped)
                body_line = re.sub(r"\*\*", "", body_line)
                if body_line:
                    current["body"] = (current["body"] + " " + body_line).strip()

    if current:
        items.append(current)
    return items


def _add_section_heading(doc, text: str, color: str = "1A3C6E"):
    """Add a shaded section heading row."""
    p = doc.add_paragraph()
    _shade_paragraph_bg(p, color)
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after  = Pt(2)
    r = p.add_run(f"  {text}  ")
    r.bold = True
    r.font.size = Pt(11)
    r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)


def _shade_paragraph_bg(para, hex_color: str):
    pPr = para._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color)
    pPr.append(shd)


def _set_col_width(table, col_idx: int, width):
    for cell in table.columns[col_idx].cells:
        cell.width = width


def _cell_bold_text(cell, text: str, color: RGBColor, size: Pt):
    p = cell.paragraphs[0]
    p.clear()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(text)
    r.bold = True
    r.font.size = size
    r.font.color.rgb = color


def _fill_cell_lines(cell, text: str):
    """Populate a table cell with cleaned bullet/key-value lines."""
    p = cell.paragraphs[0]
    p.clear()
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    for li in lines[:15]:   # cap at 15 lines
        li = re.sub(r"^\*\*", "", li)
        li = re.sub(r"\*\*$", "", li)
        li = re.sub(r"^\s*[-•*]\s*", "• ", li)
        run = p.add_run(li + "\n")
        run.font.size = Pt(9)
        # Bold keys (e.g. "Name:", "PAN:")
        if ":" in li.split("•")[-1][:20]:
            run.bold = True


def _add_formatted_summary(doc: Document, summary: str):
    """Parse AI summary with ## section headings and format each section nicely."""
    lines = summary.split("\n")
    i = 0
    section_num = 0
    # Color palette for section headings
    section_colors = [
        RGBColor(0x1A, 0x3C, 0x6E),  # Dark blue
        RGBColor(0x0D, 0x62, 0x38),  # Dark green
        RGBColor(0x6B, 0x21, 0x0D),  # Dark brown
        RGBColor(0x4A, 0x14, 0x8C),  # Purple
        RGBColor(0xB4, 0x53, 0x09),  # Orange-brown
        RGBColor(0xC4, 0x1E, 0x3A),  # Crimson
        RGBColor(0x0E, 0x4D, 0x64),  # Teal
    ]

    while i < len(lines):
        line = lines[i].rstrip()
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # Section heading (## 1. Title or ## Title)
        if stripped.startswith("## "):
            heading_text = stripped[3:].strip()
            color = section_colors[section_num % len(section_colors)]
            section_num += 1

            # Add spacing before heading
            spacer = doc.add_paragraph()
            spacer.paragraph_format.space_before = Pt(6)
            spacer.paragraph_format.space_after = Pt(0)

            # Heading with colored left border effect
            h_para = doc.add_paragraph()
            h_run = h_para.add_run(heading_text.upper())
            h_run.bold = True
            h_run.font.size = Pt(12)
            h_run.font.color.rgb = color
            h_para.paragraph_format.space_after = Pt(4)

            # Add a thin colored line under the heading
            border_el = OxmlElement("w:pBdr")
            bottom = OxmlElement("w:bottom")
            bottom.set(qn("w:val"), "single")
            bottom.set(qn("w:sz"), "4")
            bottom.set(qn("w:space"), "1")
            bottom.set(qn("w:color"), str(color))
            border_el.append(bottom)
            h_para._p.get_or_add_pPr().append(border_el)

            i += 1
            continue

        # Bold sub-items (e.g., **Issue Title** or **For Issue 1:**)
        if "**" in stripped:
            p = doc.add_paragraph()
            _parse_bold_text(p, stripped)
            p.paragraph_format.space_after = Pt(3)
            i += 1
            continue

        # Numbered items (1. , 2. )
        if re.match(r"^\d+\.\s", stripped):
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Inches(0.2)
            p.paragraph_format.space_after = Pt(3)
            _parse_bold_text(p, stripped)
            i += 1
            continue

        # Bullet points (- or *)
        if stripped.startswith(("- ", "* ", "• ")):
            bullet_text = stripped[2:].strip()
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Inches(0.4)
            p.paragraph_format.space_after = Pt(2)
            # Add bullet character
            bullet_run = p.add_run("  •  ")
            bullet_run.font.color.rgb = RGBColor(0x1A, 0x3C, 0x6E)
            _parse_bold_text(p, bullet_text)
            i += 1
            continue

        # Regular paragraph
        p = doc.add_paragraph()
        _parse_bold_text(p, stripped)
        p.paragraph_format.space_after = Pt(4)
        i += 1


def _parse_bold_text(paragraph, text: str):
    """Parse text with **bold** markers and add runs accordingly."""
    parts = text.split("**")
    for idx, part in enumerate(parts):
        if not part:
            continue
        run = paragraph.add_run(part)
        run.font.size = Pt(11)
        if idx % 2 == 1:  # Odd indices are bold
            run.bold = True


def _shade_cell(cell, color_hex: str):
    """Apply background shading to a table cell."""
    shading = OxmlElement("w:shd")
    shading.set(qn("w:fill"), color_hex)
    shading.set(qn("w:val"), "clear")
    cell._tc.get_or_add_tcPr().append(shading)


def _add_horizontal_line(doc: Document):
    """Add a horizontal line separator."""
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(4)
    border_el = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "6")
    bottom.set(qn("w:space"), "1")
    bottom.set(qn("w:color"), "CCCCCC")
    border_el.append(bottom)
    p._p.get_or_add_pPr().append(border_el)


def save_extracted_text_docx(extracted_text: str, notice, client, ay_folder: Path) -> Path:
    """Save the raw extracted text from a notice PDF as a formatted .docx."""
    doc = _create_base_document()
    _add_header(doc, client.name, client.pan, notice.assessment_year)
    _add_footer(doc)

    # Title
    title_para = doc.add_paragraph()
    title_run = title_para.add_run(f"Extracted Text — {notice.assessment_year}")
    title_run.bold = True
    title_run.font.size = Pt(14)
    title_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_paragraph()

    # Metadata table
    table = doc.add_table(rows=4, cols=2)
    table.style = "Table Grid"
    meta_rows = [
        ("File Name", notice.file_name),
        ("Section", notice.section or "—"),
        ("Notice Type", notice.notice_type or "Notice"),
        ("Assessment Year", notice.assessment_year),
    ]
    for i, (label, value) in enumerate(meta_rows):
        table.cell(i, 0).text = label
        table.cell(i, 0).paragraphs[0].runs[0].bold = True
        table.cell(i, 1).text = value

    doc.add_paragraph()

    # Extracted text content
    heading = doc.add_paragraph()
    run = heading.add_run("Extracted Text")
    run.bold = True
    run.font.size = Pt(12)

    for para_text in extracted_text.split("\n"):
        if para_text.strip():
            p = doc.add_paragraph(para_text.strip())
            p.paragraph_format.space_after = Pt(4)

    filename = f"Extracted_Text_{notice.assessment_year}_{client.pan}.docx"
    ay_folder.mkdir(parents=True, exist_ok=True)
    file_path = ay_folder / filename
    doc.save(str(file_path))
    return file_path


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _create_base_document() -> Document:
    doc = Document()
    section = doc.sections[0]
    section.page_width = Inches(8.27)   # A4 width
    section.page_height = Inches(11.69)  # A4 height
    section.top_margin = Inches(1)
    section.bottom_margin = Inches(1)
    section.left_margin = Inches(1)
    section.right_margin = Inches(1)

    # Default paragraph style
    style = doc.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(12)
    style.paragraph_format.line_spacing = Pt(18)  # 1.5 line spacing
    style.paragraph_format.space_after = Pt(6)

    return doc


def _add_header(doc: Document, client_name: str, pan: str, ay: str):
    section = doc.sections[0]
    header = section.header
    header_para = header.paragraphs[0] if header.paragraphs else header.add_paragraph()
    header_para.clear()
    run = header_para.add_run(f"{client_name}  |  PAN: {pan}  |  {ay}")
    run.font.size = Pt(9)
    run.font.color.rgb = RGBColor(0x55, 0x55, 0x55)
    header_para.alignment = WD_ALIGN_PARAGRAPH.CENTER

    # Horizontal rule below header
    bottom_border = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "6")
    bottom.set(qn("w:space"), "1")
    bottom.set(qn("w:color"), "AAAAAA")
    bottom_border.append(bottom)
    header_para._p.get_or_add_pPr().append(bottom_border)


def _add_footer(doc: Document):
    section = doc.sections[0]
    footer = section.footer
    footer_para = footer.paragraphs[0] if footer.paragraphs else footer.add_paragraph()
    footer_para.clear()
    footer_para.alignment = WD_ALIGN_PARAGRAPH.CENTER

    # Add page number field
    run = footer_para.add_run()
    fldChar1 = OxmlElement("w:fldChar")
    fldChar1.set(qn("w:fldCharType"), "begin")
    instrText = OxmlElement("w:instrText")
    instrText.text = "PAGE"
    fldChar2 = OxmlElement("w:fldChar")
    fldChar2.set(qn("w:fldCharType"), "end")
    run._r.append(fldChar1)
    run._r.append(instrText)
    run._r.append(fldChar2)
    run.font.size = Pt(9)


# ── Legal Document Renderer (print-ready) ─────────────────────────────────

# Per-doc-type colour schemes
_LEGAL_SCHEMES = {
    "response": {
        "h1_bg":   "1A3C6E", "h2_bg":   "2D6A9F",
        "h1_text": RGBColor(0xFF, 0xFF, 0xFF),
        "h2_text": RGBColor(0xFF, 0xFF, 0xFF),
        "accent":  RGBColor(0x1A, 0x3C, 0x6E),
        "light_bg": "E8EEF7",
    },
    "grounds": {
        "h1_bg":   "6B21A8", "h2_bg":   "7C3AED",
        "h1_text": RGBColor(0xFF, 0xFF, 0xFF),
        "h2_text": RGBColor(0xFF, 0xFF, 0xFF),
        "accent":  RGBColor(0x6B, 0x21, 0xA8),
        "light_bg": "F5F0FF",
    },
    "facts": {
        "h1_bg":   "0D6238", "h2_bg":   "1A7A4A",
        "h1_text": RGBColor(0xFF, 0xFF, 0xFF),
        "h2_text": RGBColor(0xFF, 0xFF, 0xFF),
        "accent":  RGBColor(0x0D, 0x62, 0x38),
        "light_bg": "EBF4F0",
    },
    "detailed": {
        "h1_bg":   "92400E", "h2_bg":   "B45309",
        "h1_text": RGBColor(0xFF, 0xFF, 0xFF),
        "h2_text": RGBColor(0xFF, 0xFF, 0xFF),
        "accent":  RGBColor(0x92, 0x40, 0x0E),
        "light_bg": "FFFBEB",
    },
}

# Words that are part of street addresses (skip ALL-CAPS heading detection for these)
_ADDRESS_WORDS = {
    "NO.", "ROAD", "LAYOUT", "NAGAR", "STREET", "BANGALORE", "MUMBAI", "DELHI",
    "KARNATAKA", "MAHARASHTRA", "HYDERABAD", "BENGALURU", "LANE", "CROSS",
    "MAIN", "FIRST", "SECOND", "COLONY", "EXTENSION", "CIRCLE",
}


def _parse_bold_runs(para, text: str, size):
    """Split text on **bold** markers and add styled runs to the paragraph."""
    parts = re.split(r"\*\*(.*?)\*\*", text)
    for idx, part in enumerate(parts):
        if not part:
            continue
        run = para.add_run(part)
        run.font.size = size
        if idx % 2 == 1:          # inside **…**
            run.bold = True


def _add_h1_banner(doc, text: str, sc: dict):
    """Full-width level-1 section banner (dark background, white bold text)."""
    p = doc.add_paragraph()
    _shade_paragraph_bg(p, sc["h1_bg"])
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after  = Pt(3)
    r = p.add_run(f"  {text}  ")
    r.bold = True
    r.font.size = Pt(12)
    r.font.color.rgb = sc["h1_text"]
    r.font.name = "Times New Roman"


def _add_h2_banner(doc, text: str, sc: dict):
    """Level-2 sub-section banner (lighter shaded background)."""
    p = doc.add_paragraph()
    _shade_paragraph_bg(p, sc["h2_bg"])
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after  = Pt(3)
    r = p.add_run(f"  {text}  ")
    r.bold = True
    r.font.size = Pt(11)
    r.font.color.rgb = sc["h2_text"]
    r.font.name = "Times New Roman"


def _render_legal_doc(doc, content: str, doc_type: str, client, case):
    """
    Comprehensive print-ready renderer for AI-generated legal documents.

    Handles (in order of priority):
      • Title/subtitle banner at the top
      • Court block (BEFORE THE HON'BLE …)
      • VERSUS separator
      • (Appellant)/(Respondent) labels
      • ## Markdown headings
      • Roman numeral headings  (I., II., III. …)
      • Letter sub-headings     (A., B., C. …)
      • ALL-CAPS section labels (PRAYER, ENCLOSURES, MEMORANDUM …)
      • Full-bold short lines   (**Short Heading**)
      • Numbered items          (1. 2. 3. …) with inline **bold**
      • Sub-items               (a. b. c. …)
      • Bullet points           (- * •)
      • Indented sub-bullets
      • Key: Value pairs
      • Signature / closing block
      • Regular body paragraphs (first-line indent)
    """
    sc = _LEGAL_SCHEMES.get(doc_type, _LEGAL_SCHEMES["response"])
    lines = content.split("\n")

    # ── Detect & consume the document title (first non-empty line) ────────
    first_content_idx = 0
    title_text = {
        "response": "RESPONSE TO NOTICE",
        "grounds":  "GROUNDS OF APPEAL",
        "facts":    "STATEMENT OF FACTS",
        "detailed": "DETAILED WRITTEN SUBMISSIONS",
    }.get(doc_type, "LEGAL DOCUMENT")

    for idx, ln in enumerate(lines):
        if ln.strip():
            candidate = re.sub(r"\*\*", "", ln.strip())
            # Accept first line as title only if it looks like a document title
            if re.search(r"(NOTICE|APPEAL|FACTS|SUBMISSION|GROUNDS|RESPONSE|STATEMENT)", candidate, re.I):
                title_text = candidate
                first_content_idx = idx + 1
            break

    # Consume optional "Assessment Year: …" subtitle line
    subtitle_extra = ""
    for idx2 in range(first_content_idx, min(first_content_idx + 4, len(lines))):
        ln2 = lines[idx2].strip()
        if not ln2:
            continue
        if re.match(r"^(Assessment Year|AY|A\.Y\.|Under Section)", ln2, re.I):
            subtitle_extra = re.sub(r"\*\*", "", ln2)
            first_content_idx = idx2 + 1
        break

    # ── TITLE BANNER ─────────────────────────────────────────────────────
    tp = doc.add_paragraph()
    tp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _shade_paragraph_bg(tp, sc["h1_bg"])
    tp.paragraph_format.space_before = Pt(0)
    tp.paragraph_format.space_after  = Pt(0)
    tr = tp.add_run(f"  {title_text}  ")
    tr.bold = True
    tr.font.size = Pt(16)
    tr.font.color.rgb = sc["h1_text"]
    tr.font.name = "Times New Roman"

    # Sub-title bar: client | PAN | AY [| extra]
    sub_parts = [client.name, f"PAN: {client.pan}", case.assessment_year]
    if subtitle_extra:
        sub_parts.append(subtitle_extra)
    sp = doc.add_paragraph()
    sp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _shade_paragraph_bg(sp, sc["light_bg"])
    sp.paragraph_format.space_before = Pt(0)
    sp.paragraph_format.space_after  = Pt(8)
    sr = sp.add_run("  " + "   |   ".join(sub_parts) + "  ")
    sr.font.size = Pt(10)
    sr.bold = True
    sr.font.color.rgb = sc["accent"]

    # ── MAIN LINE-BY-LINE PASS ────────────────────────────────────────────
    has_closing = False
    i = first_content_idx

    while i < len(lines):
        raw_line = lines[i]
        stripped  = raw_line.strip()

        # ── blank / fence ──────────────────────────────────────
        if not stripped or stripped.startswith("```") or stripped.startswith("===") or stripped.startswith("───"):
            if not stripped:
                sp2 = doc.add_paragraph()
                sp2.paragraph_format.space_after = Pt(3)
            i += 1
            continue

        # Clean version (no ** markers)
        clean = re.sub(r"\*\*", "", stripped).strip()

        # Detect if entire line is **wrapped**
        full_bold_m = re.match(r"^\*\*(.*?)\*\*[:\s]*$", stripped)
        clean_fb    = full_bold_m.group(1).strip() if full_bold_m else None

        # ── COURT BLOCK ────────────────────────────────────────
        if re.match(r"^BEFORE\s+THE\b", clean, re.I):
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_before = Pt(8)
            p.paragraph_format.space_after  = Pt(2)
            r = p.add_run(clean)
            r.bold = True; r.font.size = Pt(12); r.font.color.rgb = sc["accent"]
            i += 1; continue

        # ── IN THE MATTER OF ──────────────────────────────────
        if re.match(r"^IN THE MATTER OF", clean, re.I):
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_before = Pt(6)
            p.paragraph_format.space_after  = Pt(2)
            r = p.add_run(clean.strip(":"))
            r.bold = True; r.font.size = Pt(11); r.font.color.rgb = sc["accent"]
            i += 1; continue

        # ── VERSUS separator ──────────────────────────────────
        if re.match(r"^V[E\s]?E?R?S?U?S\.?$", clean.strip()):
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_before = Pt(6)
            p.paragraph_format.space_after  = Pt(6)
            _shade_paragraph_bg(p, "F0F0F0")
            r = p.add_run("  V E R S U S  ")
            r.bold = True; r.font.size = Pt(11); r.font.color.rgb = RGBColor(0x44, 0x44, 0x44)
            i += 1; continue

        # ── (Appellant)/(Respondent) labels ───────────────────
        if re.match(r"^\((Appellant|Respondent|Applicant|Assessee)\)$", clean, re.I):
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_after = Pt(4)
            r = p.add_run(clean)
            r.bold = True; r.font.size = Pt(11); r.font.color.rgb = sc["accent"]
            i += 1; continue

        # ── ## Markdown headings ───────────────────────────────
        md_m = re.match(r"^#{1,3}\s+(.*)", stripped)
        if md_m:
            htext = re.sub(r"\*\*", "", md_m.group(1)).strip().strip(":")
            _add_h1_banner(doc, htext, sc)
            i += 1; continue

        # ── Roman numeral headings I. II. III. IV. V. VI. VII. VIII. IX. X. ──
        roman_m = re.match(
            r"^(I{1,3}V?|VI{0,3}|IX|IV|VIII|VII|XI{0,3}|XII|X)\.\s+(.*)",
            clean, re.IGNORECASE
        )
        if roman_m:
            rest_text = re.sub(r"\*\*", "", roman_m.group(2)).strip()
            # Only treat as section HEADING if rest is short/ALL-CAPS; long sentences → numbered para
            is_title = rest_text.isupper() or len(rest_text) <= 45
            if is_title:
                htext = roman_m.group(1).upper() + ". " + rest_text
                _add_h1_banner(doc, htext, sc)
            else:
                p = doc.add_paragraph()
                p.paragraph_format.space_after       = Pt(4)
                p.paragraph_format.left_indent       = Inches(0.4)
                p.paragraph_format.first_line_indent = Inches(-0.35)
                nr = p.add_run(roman_m.group(1).upper() + ".  ")
                nr.bold = True; nr.font.size = Pt(11); nr.font.color.rgb = sc["accent"]
                _parse_bold_runs(p, roman_m.group(2).strip(), Pt(11))
            i += 1; continue

        # ── Letter sub-sections A. B. C. (UPPERCASE letter only) ──────────
        # Guard: raw line must start with uppercase letter, not a-z
        letter_m = re.match(r"^([A-Z])\.\s+(.*)", clean)
        if letter_m and raw_line[0].isupper() and not re.match(r"^[A-Z][a-z]", clean[:6]):
            # Don't treat person names / address abbreviations as section headings
            body_after = letter_m.group(2)
            if len(body_after) > 3 and not any(aw in body_after.upper() for aw in _ADDRESS_WORDS):
                htext = letter_m.group(1) + ". " + re.sub(r"\*\*", "", body_after).strip()
                _add_h2_banner(doc, htext, sc)
                i += 1; continue

        # ── Special heading keywords ───────────────────────────
        SPECIAL_KW = ("PRAYER", "ENCLOSURE", "MEMORANDUM OF", "ANNEXURE", "APPENDIX",
                      "RELIEF SOUGHT", "CONCLUSION", "VERIFICATION")
        if any(clean.upper().startswith(kw) for kw in SPECIAL_KW):
            if clean.isupper() or full_bold_m or re.match(r"^[A-Z\s:]+$", clean):
                _add_h1_banner(doc, clean.strip(":"), sc)
                i += 1; continue

        # ── ALL-CAPS section lines ─────────────────────────────
        if (clean.isupper() and 3 < len(clean) < 75
                and not re.match(r"^\d", clean)
                and not any(aw in clean for aw in _ADDRESS_WORDS)
                and "PAN" not in clean[:4]):
            _add_h1_banner(doc, clean.strip(":"), sc)
            i += 1; continue

        # ── Full-bold short line → heading ────────────────────
        if clean_fb and len(clean_fb) < 80 and not re.match(r"^\d", clean_fb):
            # Key:Value lines (e.g. **PAN: AMKPP0479N**) → render as KV, not heading
            fb_kv = re.match(r"^([^:\n]{1,30}):\s+(\S.+)$", clean_fb)
            if fb_kv:
                p = doc.add_paragraph()
                p.paragraph_format.space_after = Pt(3)
                p.paragraph_format.left_indent = Inches(0.15)
                kr = p.add_run(fb_kv.group(1) + ": ")
                kr.bold = True; kr.font.size = Pt(11)
                p.add_run(fb_kv.group(2)).font.size = Pt(11)
                i += 1; continue
            # Otherwise treat as section heading
            if (clean_fb.isupper() or
                    re.match(r"^(THE |UNDER |IN |WITH |FOR |BEFORE )", clean_fb) or
                    len(clean_fb) < 50):
                if len(clean_fb) < 40 or clean_fb.isupper():
                    _add_h1_banner(doc, clean_fb, sc)
                else:
                    _add_h2_banner(doc, clean_fb, sc)
                i += 1; continue
            # Shorter full-bold → styled inline sub-heading (not banner)
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(8)
            p.paragraph_format.space_after  = Pt(4)
            r = p.add_run(clean_fb)
            r.bold = True; r.font.size = Pt(11); r.font.color.rgb = sc["accent"]
            i += 1; continue

        # ── Numbered items  1. 2. 3. … ────────────────────────
        num_m = re.match(r"^(\d+)\.\s+(.*)", stripped)
        if num_m:
            p = doc.add_paragraph()
            p.paragraph_format.space_after       = Pt(4)
            p.paragraph_format.left_indent       = Inches(0.4)
            p.paragraph_format.first_line_indent = Inches(-0.35)
            nr = p.add_run(num_m.group(1) + ".  ")
            nr.bold = True; nr.font.size = Pt(11); nr.font.color.rgb = sc["accent"]
            _parse_bold_runs(p, num_m.group(2), Pt(11))
            i += 1; continue

        # ── Sub-items  a. b. c. … ─────────────────────────────
        sub_m = re.match(r"^([a-z])\.\s+(.*)", stripped)
        if sub_m:
            p = doc.add_paragraph()
            p.paragraph_format.left_indent       = Inches(0.55)
            p.paragraph_format.first_line_indent = Inches(-0.25)
            p.paragraph_format.space_after       = Pt(4)
            lr = p.add_run(sub_m.group(1) + ".  ")
            lr.bold = True; lr.font.size = Pt(11); lr.font.color.rgb = sc["accent"]
            _parse_bold_runs(p, sub_m.group(2), Pt(11))
            i += 1; continue

        # ── Top-level bullets  - * • ───────────────────────────
        bul_m = re.match(r"^[-\*•]\s+(.*)", stripped)
        if bul_m:
            p = doc.add_paragraph()
            p.paragraph_format.left_indent       = Inches(0.4)
            p.paragraph_format.first_line_indent = Inches(-0.2)
            p.paragraph_format.space_after       = Pt(3)
            br = p.add_run("•  ")
            br.font.color.rgb = sc["accent"]; br.font.size = Pt(11)
            _parse_bold_runs(p, bul_m.group(1), Pt(11))
            i += 1; continue

        # ── Indented sub-bullets ───────────────────────────────
        sub_bul_m = re.match(r"^\s{2,}[-\*•]\s+(.*)", raw_line)
        if sub_bul_m:
            p = doc.add_paragraph()
            p.paragraph_format.left_indent       = Inches(0.65)
            p.paragraph_format.first_line_indent = Inches(-0.2)
            p.paragraph_format.space_after       = Pt(2)
            br = p.add_run("◦  ")
            br.font.color.rgb = RGBColor(0x77, 0x77, 0x77); br.font.size = Pt(10)
            _parse_bold_runs(p, sub_bul_m.group(1), Pt(10))
            i += 1; continue

        # ── Key: Value pairs (short key, not a sentence) ───────
        kv_m = re.match(r"^([^:\n]{1,35}):\s+(.+)$", stripped)
        if kv_m and not re.match(r"^(That |The |This |In |An |A |As |It )", stripped):
            p = doc.add_paragraph()
            p.paragraph_format.space_after   = Pt(3)
            p.paragraph_format.left_indent   = Inches(0.15)
            kr = p.add_run(re.sub(r"\*\*", "", kv_m.group(1)) + ": ")
            kr.bold = True; kr.font.size = Pt(11)
            _parse_bold_runs(p, kv_m.group(2), Pt(11))
            i += 1; continue

        # ── Closing / Signature block ──────────────────────────
        CLOSING_STARTS = (
            "Respectfully submitted", "Yours faithfully", "Yours sincerely",
            "For ", "Place:", "Date:", "Signature:", "Name:",
            "[Signature", "[Name", "[Designation", "[Date]", "[Place",
        )
        if any(stripped.startswith(cs) for cs in CLOSING_STARTS):
            has_closing = True
            if stripped.startswith("Respectfully") or stripped.startswith("Yours"):
                doc.add_paragraph()       # blank line before closing
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(3)
            _parse_bold_runs(p, clean, Pt(11))
            i += 1; continue

        # ── Regular body paragraph ─────────────────────────────
        p = doc.add_paragraph()
        p.paragraph_format.space_after       = Pt(6)
        p.paragraph_format.first_line_indent = Inches(0.3)
        _parse_bold_runs(p, stripped, Pt(11))
        i += 1

    # ── Auto-append closing if content didn't include one ────────────────
    if not has_closing:
        doc.add_paragraph()
        cp = doc.add_paragraph()
        r = cp.add_run("Respectfully submitted,")
        r.bold = True; r.font.size = Pt(11)
        doc.add_paragraph()
        for label, value in [
            ("Place",     ""),
            ("Date",      date.today().strftime("%d/%m/%Y")),
            ("Name",      client.name),
            ("PAN",       client.pan),
            ("Signature", "____________________"),
        ]:
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(3)
            rl = p.add_run(f"{label}: ")
            rl.bold = True; rl.font.size = Pt(11)
            p.add_run(value).font.size = Pt(11)
