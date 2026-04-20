import io
import json
import threading
from pathlib import Path
from flask import (
    Blueprint, render_template, request, redirect, url_for,
    flash, send_file, jsonify, current_app,
)
from flask_login import login_required
from extensions import db
from litigation.models import Case, CaseAdditionalDoc

documents_bp = Blueprint("lit_documents", __name__, url_prefix="/cases")

DOC_TYPES = ["response", "grounds", "facts", "detailed"]
DOC_LABELS = {
    "response": "Response to Notice",
    "grounds": "Grounds of Appeal",
    "facts": "Statement of Facts",
    "detailed": "Detailed Submission",
}


@documents_bp.route("/<int:case_id>/prompts")
@login_required
def view_prompts(case_id):
    import json as _json
    case = Case.query.get_or_404(case_id)

    # Pre-parse JSON fields so template doesn't need filters
    def safe_list(raw, key=None):
        if not raw:
            return []
        try:
            data = _json.loads(raw)
        except Exception:
            return []
        import re
        # Strip markdown fences from nested string
        if isinstance(data, list) and len(data) == 1 and isinstance(data[0], str):
            inner = data[0].strip()
            fence = re.search(r"```(?:json)?\s*\n?(.*?)```", inner, re.DOTALL)
            if fence:
                inner = fence.group(1).strip()
            try:
                parsed = _json.loads(inner)
                if isinstance(parsed, dict) and key and key in parsed:
                    return parsed[key]
                if isinstance(parsed, list):
                    return parsed
            except Exception:
                pass
            return data
        if isinstance(data, dict) and key:
            return data.get(key, [])
        return data if isinstance(data, list) else []

    legal_issues   = safe_list(case.legal_issues,           "legal_issues")
    qa_questions   = safe_list(case.generated_questions,    None)
    qa_answers_raw = {}
    if case.qa_answers:
        try:
            qa_answers_raw = _json.loads(case.qa_answers)
        except Exception:
            pass

    return render_template(
        "litigation/documents/prompts.html",
        case=case,
        doc_types=DOC_TYPES,
        doc_labels=DOC_LABELS,
        legal_issues=legal_issues,
        qa_questions=qa_questions,
        qa_answers=qa_answers_raw,
    )


@documents_bp.route("/<int:case_id>/prompts/build", methods=["POST"])
@login_required
def build_prompts(case_id):
    case = Case.query.get_or_404(case_id)
    notice = case.notice
    client = case.client

    from litigation.services.ai_service import build_draft_prompt

    for doc_type in DOC_TYPES:
        prompt = build_draft_prompt(case, notice, client, doc_type)
        setattr(case, f"built_prompt_{doc_type}", prompt)

    db.session.commit()
    flash("All 4 draft prompts built successfully.", "success")
    return redirect(url_for("lit_documents.view_prompts", case_id=case_id))


@documents_bp.route("/<int:case_id>/generate/<doc_type>", methods=["POST"])
@login_required
def generate_document(case_id, doc_type):
    """Generate a legal document using Claude API directly."""
    if doc_type not in DOC_TYPES:
        flash("Invalid document type.", "danger")
        return redirect(url_for("lit_documents.view_prompts", case_id=case_id))

    case = Case.query.get_or_404(case_id)
    prompt = getattr(case, f"built_prompt_{doc_type}", None)
    if not prompt:
        flash("Please build the prompt first.", "warning")
        return redirect(url_for("lit_documents.view_prompts", case_id=case_id))

    # Allow user to use edited prompt from form
    edited_prompt = request.form.get("prompt", prompt)

    app = current_app._get_current_object()

    def _run():
        with app.app_context():
            c = Case.query.get(case_id)
            from litigation.services.ai_service import generate_legal_document
            from litigation.services.document_generator import save_legal_docx
            from litigation.services.folder_service import get_response_folder
            from pathlib import Path as P

            response_text = generate_legal_document(edited_prompt)
            if not response_text:
                return

            client = c.client
            response_folder = get_response_folder(P(client.folder_path), c.assessment_year)
            docx_path = save_legal_docx(
                content=response_text,
                doc_type=doc_type,
                client=client,
                case=c,
                output_dir=response_folder,
            )

            setattr(c, f"{doc_type}_docx_path", str(docx_path))
            c.status = "generated"
            db.session.commit()

            # Auto-download references from the response
            try:
                from litigation.services.reference_downloader import download_references
                download_references(c.id, response_text)
            except Exception as e:
                import logging
                logging.getLogger(__name__).error("Reference download failed: %s", e, exc_info=True)

    thread = threading.Thread(target=_run, daemon=True)
    thread.start()
    flash(f"Generating {DOC_LABELS[doc_type]} with AI. Refresh in a moment.", "info")
    return redirect(url_for("lit_documents.view_prompts", case_id=case_id))


@documents_bp.route("/<int:case_id>/generate/<doc_type>/status")
@login_required
def generate_status(case_id, doc_type):
    """AJAX endpoint — return current generation status for a doc type."""
    if doc_type not in DOC_TYPES:
        return jsonify({"error": "Invalid doc type"}), 400
    case = Case.query.get_or_404(case_id)
    docx_path = getattr(case, f"{doc_type}_docx_path", None)
    return jsonify({
        "ready": bool(docx_path),
        "status": case.status,
        "docx_path": docx_path or "",
    })


@documents_bp.route("/download/<path:filepath>")
@login_required
def download_document(filepath):
    full_path = Path(filepath)
    if not full_path.exists():
        flash("File not found.", "danger")
        return redirect(url_for("lit_clients.list_clients"))
    return send_file(str(full_path), as_attachment=True, download_name=full_path.name)


@documents_bp.route("/<int:case_id>/download/<doc_type>")
@login_required
def download_formatted_doc(case_id, doc_type):
    """
    Download a print-ready formatted .docx for any of the 4 legal document types.
    Always re-renders from the saved raw content so formatting is always current.
    """
    import io
    from datetime import date
    from docx import Document as DocxDoc
    from litigation.services.document_generator import (
        _create_base_document, _add_header, _add_footer,
        _render_legal_doc, DOC_TYPE_FILENAME_MAP,
    )

    if doc_type not in DOC_TYPES:
        flash("Invalid document type.", "danger")
        return redirect(url_for("lit_documents.view_prompts", case_id=case_id))

    case   = Case.query.get_or_404(case_id)
    client = case.client

    # Locate the saved docx in the client folder
    docx_path_str = getattr(case, f"{doc_type}_docx_path", None)
    if not docx_path_str or not Path(docx_path_str).exists():
        flash("Document not generated yet. Click Generate with AI first.", "warning")
        return redirect(url_for("lit_documents.view_prompts", case_id=case_id))

    # Extract plain text from the saved docx
    src_doc  = DocxDoc(docx_path_str)
    raw_text = "\n".join(p.text for p in src_doc.paragraphs)

    # Build a fresh, fully-formatted document in memory
    doc = _create_base_document()
    _add_header(doc, client.name, client.pan, case.assessment_year)
    _add_footer(doc)
    _render_legal_doc(doc, raw_text, doc_type, client, case)

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)

    doc_label = DOC_TYPE_FILENAME_MAP.get(doc_type, "Document")
    filename  = f"{doc_label}_{case.assessment_year}_{client.pan}_{date.today().strftime('%Y%m%d')}.docx"

    return send_file(
        buf,
        as_attachment=True,
        download_name=filename,
        mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )


@documents_bp.route("/<int:case_id>/prompt/<doc_type>/download-word", methods=["POST"])
@login_required
def download_prompt_word(case_id, doc_type):
    """Download the prompt text as a richly formatted Word document."""
    import io, re
    from docx import Document
    from docx.shared import Pt, RGBColor, Inches, Cm
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement

    if doc_type not in DOC_TYPES:
        return "Invalid doc type", 400

    case  = Case.query.get_or_404(case_id)
    client = case.client
    prompt_text = request.form.get("prompt", "") or getattr(case, f"built_prompt_{doc_type}", "") or ""

    # ── colour palette ────────────────────────────────────────────
    C_NAVY   = RGBColor(0x1A, 0x3C, 0x6E)   # headings / title
    C_TEAL   = RGBColor(0x0D, 0x62, 0x38)   # ALL-CAPS section labels
    C_GREY   = RGBColor(0x44, 0x44, 0x44)   # meta / body
    C_RED    = RGBColor(0xC0, 0x39, 0x2B)   # ## level headings
    C_WHITE  = RGBColor(0xFF, 0xFF, 0xFF)

    def _shade_paragraph(para, hex_color: str):
        """Apply a solid background shading to a paragraph."""
        pPr = para._p.get_or_add_pPr()
        shd = OxmlElement('w:shd')
        shd.set(qn('w:val'), 'clear')
        shd.set(qn('w:color'), 'auto')
        shd.set(qn('w:fill'), hex_color)
        pPr.append(shd)

    def _add_inline_bold(para, text: str, base_size_pt: int):
        """Parse **bold** markdown inline and add runs accordingly."""
        parts = re.split(r'\*\*(.*?)\*\*', text)
        for i, part in enumerate(parts):
            run = para.add_run(part)
            run.font.size = Pt(base_size_pt)
            run.font.color.rgb = C_GREY
            if i % 2 == 1:          # inside **...**
                run.bold = True
                run.font.color.rgb = C_NAVY

    doc = Document()

    # ── page margins ─────────────────────────────────────────────
    for sec in doc.sections:
        sec.top_margin    = Inches(1.0)
        sec.bottom_margin = Inches(1.0)
        sec.left_margin   = Inches(1.2)
        sec.right_margin  = Inches(1.2)

    # ── TITLE BLOCK ───────────────────────────────────────────────
    label = DOC_LABELS.get(doc_type, doc_type.capitalize())

    title_p = doc.add_paragraph()
    title_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _shade_paragraph(title_p, '1A3C6E')
    title_p.paragraph_format.space_before = Pt(4)
    title_p.paragraph_format.space_after  = Pt(4)
    tr = title_p.add_run(f"  AI PROMPT — {label.upper()}  ")
    tr.bold = True
    tr.font.size = Pt(14)
    tr.font.color.rgb = C_WHITE

    meta_p = doc.add_paragraph()
    meta_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _shade_paragraph(meta_p, 'E8EEF7')
    meta_p.paragraph_format.space_before = Pt(0)
    meta_p.paragraph_format.space_after  = Pt(8)
    mr = meta_p.add_run(f"  {client.name}   |   PAN: {client.pan}   |   AY: {case.assessment_year}  ")
    mr.font.size = Pt(10)
    mr.font.color.rgb = C_NAVY
    mr.bold = True

    # ── BODY ──────────────────────────────────────────────────────
    lines = prompt_text.split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        # blank line → small spacer
        if not stripped:
            sp = doc.add_paragraph()
            sp.paragraph_format.space_after = Pt(2)
            i += 1
            continue

        # ── ## Markdown heading (e.g. "## 3. Notice Date")
        md2 = re.match(r'^#{1,2}\s+(.*)', stripped)
        if md2:
            h = doc.add_heading('', level=2)
            h.clear()
            h.paragraph_format.space_before = Pt(10)
            h.paragraph_format.space_after  = Pt(3)
            run = h.add_run(md2.group(1))
            run.bold = True
            run.font.size = Pt(12)
            run.font.color.rgb = C_RED
            i += 1
            continue

        # ── ALL-CAPS section label (e.g. "ASSESSEE DETAILS:")
        if re.match(r'^[A-Z][A-Z\s\(\)\/&\-]+:$', stripped) or re.match(r'^[A-Z][A-Z\s\(\)\/&\-]+:\s*$', stripped):
            sec_p = doc.add_paragraph()
            _shade_paragraph(sec_p, 'EBF4F0')
            sec_p.paragraph_format.space_before = Pt(10)
            sec_p.paragraph_format.space_after  = Pt(3)
            run = sec_p.add_run(f"  {stripped}  ")
            run.bold = True
            run.font.size = Pt(11)
            run.font.color.rgb = C_TEAL
            i += 1
            continue

        # ── Numbered list (e.g. "1.  **Issue**")
        num_match = re.match(r'^(\d+)\.\s+(.*)', stripped)
        if num_match:
            p = doc.add_paragraph(style='List Number')
            p.paragraph_format.space_after = Pt(3)
            p.paragraph_format.left_indent = Cm(0.5)
            _add_inline_bold(p, num_match.group(2), 11)
            i += 1
            continue

        # ── Sub-bullet (*  or    * text)
        sub_match = re.match(r'^\s{2,}[\*\-]\s+(.*)', line)
        if sub_match:
            p = doc.add_paragraph(style='List Bullet 2')
            p.paragraph_format.space_after = Pt(2)
            _add_inline_bold(p, sub_match.group(1), 10)
            i += 1
            continue

        # ── Top-level bullet (- text)
        bul_match = re.match(r'^[-\*]\s+(.*)', stripped)
        if bul_match:
            p = doc.add_paragraph(style='List Bullet')
            p.paragraph_format.space_after = Pt(3)
            _add_inline_bold(p, bul_match.group(1), 11)
            i += 1
            continue

        # ── Normal paragraph
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(5)
        _add_inline_bold(p, stripped, 11)
        i += 1

    # ── Save ──────────────────────────────────────────────────────
    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)

    filename = f"Prompt_{doc_type}_{client.pan}_{case.assessment_year}.docx"
    return send_file(
        buf,
        as_attachment=True,
        download_name=filename,
        mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )


@documents_bp.route("/<int:case_id>/additional-docs/upload", methods=["POST"])
@login_required
def upload_additional_doc(case_id):
    """Upload an additional PDF/document to be included in draft prompts."""
    case = Case.query.get_or_404(case_id)

    if "file" not in request.files:
        return jsonify({"error": "No file provided"}), 400

    f = request.files["file"]
    if not f or not f.filename:
        return jsonify({"error": "Empty file"}), 400

    allowed = {".pdf", ".txt", ".docx"}
    ext = Path(f.filename).suffix.lower()
    if ext not in allowed:
        return jsonify({"error": "Only PDF, TXT and DOCX files are allowed"}), 400

    # Save file to client attachments folder
    client = case.client
    attachments_dir = Path(client.folder_path) / case.assessment_year / "attachments"
    attachments_dir.mkdir(parents=True, exist_ok=True)

    safe_name = f"addoc_{case_id}_{f.filename.replace(' ', '_')}"
    save_path = attachments_dir / safe_name
    f.save(str(save_path))

    # Extract text
    extracted = ""
    try:
        if ext == ".pdf":
            from litigation.services.notice_parser import extract_text
            extracted = extract_text(str(save_path))
        elif ext == ".txt":
            extracted = save_path.read_text(errors="replace")
        elif ext == ".docx":
            from docx import Document as DocxDoc
            d = DocxDoc(str(save_path))
            extracted = "\n".join(p.text for p in d.paragraphs)
    except Exception as e:
        extracted = f"[Could not extract text: {e}]"

    doc_record = CaseAdditionalDoc(
        case_id=case_id,
        original_filename=f.filename,
        file_path=str(save_path),
        extracted_text=extracted,
    )
    db.session.add(doc_record)
    db.session.commit()

    return jsonify({
        "id": doc_record.id,
        "filename": f.filename,
        "chars": len(extracted),
    })


@documents_bp.route("/<int:case_id>/additional-docs/<int:doc_id>/delete", methods=["POST"])
@login_required
def delete_additional_doc(case_id, doc_id):
    """Remove an additional document from the case."""
    rec = CaseAdditionalDoc.query.filter_by(id=doc_id, case_id=case_id).first_or_404()
    try:
        if rec.file_path and Path(rec.file_path).exists():
            Path(rec.file_path).unlink()
    except Exception:
        pass
    db.session.delete(rec)
    db.session.commit()
    return jsonify({"deleted": True})
