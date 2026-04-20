import logging
import re
from pathlib import Path
from flask import Blueprint, render_template, redirect, url_for, flash, send_file
from flask_login import login_required
from extensions import db
from litigation.models import Case
from litigation.models.case import CaseReference

logger = logging.getLogger(__name__)

references_bp = Blueprint("lit_references", __name__, url_prefix="/cases")


def _clean_html(raw_html: str) -> str:
    """Strip IndianKanoon navigation/ads and keep only judgment text."""
    # Remove script and style tags with content
    text = re.sub(r'<script[^>]*>.*?</script>', '', raw_html, flags=re.DOTALL | re.I)
    text = re.sub(r'<style[^>]*>.*?</style>', '', text, flags=re.DOTALL | re.I)
    # Remove HTML tags but keep text
    text = re.sub(r'<br\s*/?>', '\n', text, flags=re.I)
    text = re.sub(r'<p[^>]*>', '\n\n', text, flags=re.I)
    text = re.sub(r'</p>', '', text, flags=re.I)
    text = re.sub(r'<div[^>]*>', '\n', text, flags=re.I)
    text = re.sub(r'</div>', '', text, flags=re.I)
    text = re.sub(r'<[^>]+>', '', text)
    # Decode HTML entities
    import html
    text = html.unescape(text)
    # Clean up whitespace
    lines = []
    for line in text.split('\n'):
        stripped = line.strip()
        if stripped:
            lines.append(stripped)
    return '\n\n'.join(lines)


def _html_to_pdf(html_path: Path) -> Path:
    """Convert an HTML file to a print-ready PDF using PyMuPDF."""
    pdf_path = html_path.with_suffix(".pdf")
    if pdf_path.exists():
        return pdf_path

    import pymupdf

    raw_html = html_path.read_text(encoding="utf-8", errors="ignore")
    clean_text = _clean_html(raw_html)

    # Build PDF using PyMuPDF Story API
    # Wrap cleaned text in simple HTML for Story
    citation_name = html_path.stem
    styled_html = f"""
    <h2 style="text-align:center; font-family: serif; color: #333;">{citation_name}</h2>
    <hr>
    <p style="font-family: serif; font-size: 11pt; line-height: 1.8; text-align: justify;">
    {clean_text.replace(chr(10) + chr(10), '</p><p style="font-family: serif; font-size: 11pt; line-height: 1.8; text-align: justify;">')}
    </p>
    """

    story = pymupdf.Story(styled_html)
    # A4 page: 595 x 842 points, with margins
    page_w, page_h = 595, 842
    margin = 54  # ~19mm
    content_rect = pymupdf.Rect(margin, margin, page_w - margin, page_h - margin)

    writer = pymupdf.DocumentWriter(str(pdf_path))
    more = True
    while more:
        dev = writer.begin_page(pymupdf.Rect(0, 0, page_w, page_h))
        more, _ = story.place(content_rect)
        story.draw(dev)
        writer.end_page()
    writer.close()

    logger.info("Converted HTML to PDF: %s", pdf_path.name)
    return pdf_path


@references_bp.route("/<int:case_id>/references")
@login_required
def view_references(case_id):
    case = Case.query.get_or_404(case_id)
    refs = CaseReference.query.filter_by(case_id=case_id).all()
    return render_template("litigation/references/list.html", case=case, references=refs)


@references_bp.route("/references/download/<int:ref_id>")
@login_required
def download_reference(ref_id):
    ref = CaseReference.query.get_or_404(ref_id)
    if not ref.file_path:
        flash("No file available for this reference.", "warning")
        return redirect(url_for("lit_references.view_references", case_id=ref.case_id))

    html_path = Path(ref.file_path)
    if not html_path.exists():
        flash("File not found on disk.", "danger")
        return redirect(url_for("lit_references.view_references", case_id=ref.case_id))

    try:
        pdf_path = _html_to_pdf(html_path)
        download_name = html_path.stem + ".pdf"
        return send_file(str(pdf_path), as_attachment=True, download_name=download_name)
    except Exception as e:
        logger.error("PDF conversion failed for ref %d: %s", ref_id, e)
        flash("PDF conversion failed. Downloading original HTML.", "warning")
        return send_file(str(html_path), as_attachment=True, download_name=html_path.name)
