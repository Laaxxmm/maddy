import os
from flask import Blueprint, render_template, request, flash, redirect, url_for, current_app
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename
from extensions import db
from nobrokerhood.models.upload_session import UploadSession
from nobrokerhood.models.transaction import Transaction
from nobrokerhood.models.category import TransactionCategory
from nobrokerhood.services.csv_parser import parse_csv
from nobrokerhood.services.pdf_parser import parse_pdf

upload_bp = Blueprint("nbh_upload", __name__)

ALLOWED_EXTENSIONS = {"csv", "pdf"}


def _allowed(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def _save_transactions(records, session_obj):
    """Save parsed records as Transaction rows. Returns count added."""
    added = 0
    cat_cache = {}
    for r in records:
        # Deduplicate by date + amount + description + reference_no
        exists = Transaction.query.filter_by(
            date=r["date"],
            amount=r["amount"],
            description=r["description"],
            reference_no=r.get("reference_no"),
        ).first()
        if exists:
            continue

        # Resolve category
        cat_name = r.get("category", "")
        cat_id = None
        if cat_name:
            if cat_name not in cat_cache:
                cat = TransactionCategory.query.filter_by(name=cat_name).first()
                cat_cache[cat_name] = cat.id if cat else None
            cat_id = cat_cache[cat_name]

        txn = Transaction(
            date=r["date"],
            type=r.get("type", "expense"),
            category_id=cat_id,
            description=r["description"],
            amount=r["amount"],
            unit_number=r.get("unit_number"),
            member_name=r.get("member_name"),
            payment_mode=r.get("payment_mode"),
            reference_no=r.get("reference_no"),
            source="upload",
            upload_session_id=session_obj.id,
            raw_data=str(r),
        )
        db.session.add(txn)
        added += 1

    db.session.commit()
    return added


@upload_bp.route("/", methods=["GET", "POST"])
@login_required
def index():
    if request.method == "POST":
        if "file" not in request.files:
            flash("No file selected.", "warning")
            return redirect(url_for("nbh_upload.index"))

        f = request.files["file"]
        if f.filename == "" or not _allowed(f.filename):
            flash("Please upload a CSV or PDF file.", "warning")
            return redirect(url_for("nbh_upload.index"))

        filename = secure_filename(f.filename)
        upload_dir = current_app.config.get("NBH_UPLOAD_DIR", "data/nbh_uploads")
        os.makedirs(upload_dir, exist_ok=True)
        filepath = os.path.join(upload_dir, filename)
        f.save(filepath)

        ext = filename.rsplit(".", 1)[1].lower()
        session_obj = UploadSession(
            filename=filename,
            file_type=ext,
            file_path=filepath,
            user_id=current_user.id,
        )
        db.session.add(session_obj)
        db.session.commit()

        try:
            if ext == "csv":
                records = parse_csv(filepath)
            else:
                records = parse_pdf(filepath)

            session_obj.records_found = len(records)
            added = _save_transactions(records, session_obj)
            session_obj.records_added = added
            session_obj.status = "success"
            db.session.commit()
            flash(f"Imported {added} new transactions from {len(records)} records.", "success")
        except Exception as e:
            session_obj.status = "failed"
            session_obj.error_message = str(e)
            db.session.commit()
            flash(f"Error processing file: {e}", "danger")

        return redirect(url_for("nbh_upload.index"))

    uploads = UploadSession.query.order_by(UploadSession.uploaded_at.desc()).all()
    return render_template("nobrokerhood/upload/index.html", uploads=uploads)
