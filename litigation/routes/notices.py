from pathlib import Path
from flask import Blueprint, render_template, redirect, url_for, flash, send_file, request, current_app
from flask_login import login_required
from extensions import db
from litigation.models import Notice, Client
import threading

notices_bp = Blueprint("lit_notices", __name__, url_prefix="/notices")


@notices_bp.route("/")
@login_required
def browse_notices():
    """Global browse page — all notices across all clients, filterable."""
    # Get filter params
    q_filter = request.args.get("q", "").strip()
    client_filter = request.args.get("client", "").strip()
    ay_filter = request.args.get("ay", "").strip()
    section_filter = request.args.get("section", "").strip()

    query = Notice.query.join(Client)

    # Free-text search: party name or PAN
    if q_filter:
        query = query.filter(
            db.or_(
                Client.name.ilike(f"%{q_filter}%"),
                Client.pan.ilike(f"%{q_filter}%"),
            )
        )
    if client_filter:
        query = query.filter(Client.name.ilike(f"%{client_filter}%"))
    if ay_filter:
        query = query.filter(Notice.assessment_year == ay_filter)
    if section_filter:
        query = query.filter(Notice.section.ilike(f"%{section_filter}%"))

    notices = query.order_by(Notice.download_at.desc()).all()

    # Get distinct values for filter dropdowns
    all_clients = Client.query.order_by(Client.name).all()
    all_ays = sorted(
        {n.assessment_year for n in Notice.query.with_entities(Notice.assessment_year).distinct()},
        reverse=True,
    )
    all_sections = sorted(
        {n.section for n in Notice.query.with_entities(Notice.section).distinct() if n.section},
    )

    # Stats
    total_notices = Notice.query.count()
    total_clients = Client.query.count()
    pending_summaries = Notice.query.filter_by(is_processed=False).count()

    return render_template(
        "litigation/notices/browse.html",
        notices=notices,
        all_clients=all_clients,
        all_ays=all_ays,
        all_sections=all_sections,
        q_filter=q_filter,
        client_filter=client_filter,
        ay_filter=ay_filter,
        section_filter=section_filter,
        total_notices=total_notices,
        total_clients=total_clients,
        pending_summaries=pending_summaries,
    )


@notices_bp.route("/<int:notice_id>")
@login_required
def notice_detail(notice_id):
    notice = Notice.query.get_or_404(notice_id)
    return render_template("litigation/notices/detail.html", notice=notice)


@notices_bp.route("/<int:notice_id>/download")
@login_required
def download_notice(notice_id):
    notice = Notice.query.get_or_404(notice_id)
    file_path = Path(notice.file_path)
    if not file_path.exists():
        flash("File not found on disk.", "danger")
        return redirect(url_for("lit_notices.notice_detail", notice_id=notice_id))
    return send_file(str(file_path), as_attachment=True, download_name=notice.file_name)


@notices_bp.route("/<int:notice_id>/delete", methods=["POST"])
@login_required
def delete_notice(notice_id):
    """Delete a notice — removes DB record and optionally the file from disk."""
    notice = Notice.query.get_or_404(notice_id)
    client_id = notice.client_id
    file_path = Path(notice.file_path)
    file_name = notice.file_name

    # Also delete summary docx if exists
    summary_path = Path(notice.summary_docx_path) if notice.summary_docx_path else None

    # Delete DB record (cascades to Case and CaseReference)
    db.session.delete(notice)
    db.session.commit()

    # Delete files from disk
    if file_path.exists():
        file_path.unlink()
    if summary_path and summary_path.exists():
        summary_path.unlink()

    flash(f"Notice '{file_name}' deleted successfully.", "success")
    return redirect(url_for("lit_clients.client_detail", client_id=client_id))


@notices_bp.route("/<int:notice_id>/extracted-text.docx")
@login_required
def download_extracted_text(notice_id):
    """Download the extracted text as a formatted Word document."""
    notice = Notice.query.get_or_404(notice_id)
    if not notice.extracted_text:
        flash("No extracted text available yet.", "warning")
        return redirect(url_for("lit_notices.notice_detail", notice_id=notice_id))

    from litigation.services.document_generator import save_extracted_text_docx
    from litigation.services.folder_service import get_ay_folder

    client = notice.client
    ay_folder = get_ay_folder(Path(client.folder_path), notice.assessment_year)
    docx_path = save_extracted_text_docx(notice.extracted_text, notice, client, ay_folder)

    download_name = f"Extracted_Text_{notice.assessment_year}_{notice.section or 'notice'}.docx"
    return send_file(str(docx_path), as_attachment=True, download_name=download_name)


@notices_bp.route("/<int:notice_id>/summary.docx")
@login_required
def download_summary_docx(notice_id):
    """Always regenerate the summary docx in the current format and serve it."""
    notice = Notice.query.get_or_404(notice_id)
    if not notice.summary:
        flash("No summary available yet. Please summarise the notice first.", "warning")
        return redirect(url_for("lit_notices.notice_detail", notice_id=notice_id))

    from litigation.services.document_generator import save_summary_docx
    from litigation.services.folder_service import get_ay_folder

    client = notice.client
    ay_folder = get_ay_folder(Path(client.folder_path), notice.assessment_year)
    docx_path = save_summary_docx(notice.summary, notice, client, ay_folder)

    # Update stored path
    notice.summary_docx_path = str(docx_path)
    db.session.commit()

    download_name = f"Summary_{notice.assessment_year}_{client.pan}.docx"
    return send_file(str(docx_path), as_attachment=True, download_name=download_name)


@notices_bp.route("/<int:notice_id>/summarize", methods=["POST"])
@login_required
def summarize_notice(notice_id):
    notice = Notice.query.get_or_404(notice_id)
    app = current_app._get_current_object()

    def _run():
        import logging
        log = logging.getLogger("summarize_worker")
        with app.app_context():
            try:
                n = Notice.query.get(notice_id)
                log.info("Starting summarization for notice %d", notice_id)

                from litigation.services.notice_parser import extract_text
                from litigation.services.ai_service import summarize_notice as ai_summarize
                from litigation.services.document_generator import save_summary_docx

                # Extract text
                if not n.extracted_text:
                    log.info("Extracting text from PDF: %s", n.file_path)
                    text = extract_text(n.file_path)
                    n.extracted_text = text
                    db.session.commit()
                    log.info("Extracted %d chars of text", len(text) if text else 0)

                if not n.extracted_text or len(n.extracted_text.strip()) < 20:
                    log.warning("Not enough text extracted to summarize (got %d chars)",
                               len(n.extracted_text) if n.extracted_text else 0)
                    return

                # Summarize
                log.info("Calling AI for summarization...")
                summary = ai_summarize(n.extracted_text, n)
                n.summary = summary
                log.info("Got summary: %d chars", len(summary))

                # Save summary docx
                client = n.client
                from litigation.services.folder_service import get_ay_folder
                ay_folder = get_ay_folder(Path(client.folder_path), n.assessment_year)
                docx_path = save_summary_docx(summary, n, client, ay_folder)
                n.summary_docx_path = str(docx_path)
                n.is_processed = True
                db.session.commit()
                log.info("Summary saved: %s", docx_path)

            except Exception as e:
                log.exception("Summarization FAILED for notice %d: %s", notice_id, e)

    thread = threading.Thread(target=_run, daemon=True)
    thread.start()
    flash("Summarization started. Refresh in a moment.", "info")
    return redirect(url_for("lit_notices.notice_detail", notice_id=notice_id))
