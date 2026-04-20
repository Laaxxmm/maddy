import os
from flask import Blueprint, redirect, url_for, flash, request, current_app, send_from_directory
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename
from extensions import db
from vcfo.models.client import Client
from vcfo.models.attachment import Attachment

attachments_bp = Blueprint("vcfo_attachments", __name__)

ALLOWED_EXTENSIONS = {
    "pdf", "doc", "docx", "xls", "xlsx", "csv", "txt",
    "png", "jpg", "jpeg", "gif", "zip", "rar", "7z",
}


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def save_attachments(files, client_id, item_type, item_id):
    """Save multiple uploaded files and create Attachment records."""
    saved = []
    for file in files:
        if file and file.filename and allowed_file(file.filename):
            filename = secure_filename(file.filename)
            # Add timestamp to avoid overwrites
            import time
            ts = int(time.time())
            name, ext = os.path.splitext(filename)
            unique_filename = f"{name}_{ts}{ext}"

            upload_dir = os.path.join(
                current_app.config["UPLOAD_FOLDER"], str(client_id), item_type
            )
            os.makedirs(upload_dir, exist_ok=True)
            file_path = os.path.join(upload_dir, unique_filename)
            file.save(file_path)

            attachment = Attachment(
                item_type=item_type,
                item_id=item_id,
                client_id=client_id,
                filename=filename,
                filepath=f"{client_id}/{item_type}/{unique_filename}",
            )
            db.session.add(attachment)
            saved.append(attachment)

    if saved:
        db.session.commit()
    return saved


def get_attachments(item_type, item_id):
    """Get all attachments for an item."""
    return Attachment.query.filter_by(
        item_type=item_type, item_id=item_id
    ).order_by(Attachment.uploaded_at.desc()).all()


@attachments_bp.route("/download/<path:filepath>")
@login_required
def download(filepath):
    return send_from_directory(current_app.config["UPLOAD_FOLDER"], filepath)


@attachments_bp.route("/delete/<int:attachment_id>", methods=["POST"])
@login_required
def delete(attachment_id):
    attachment = Attachment.query.get_or_404(attachment_id)
    client = Client.query.get_or_404(attachment.client_id)

    if not current_user.is_admin and client.assigned_to != current_user.id:
        flash("Access denied.", "danger")
        return redirect(url_for("vcfo_dashboard.index"))

    # Delete the physical file
    file_path = os.path.join(current_app.config["UPLOAD_FOLDER"], attachment.filepath)
    if os.path.exists(file_path):
        os.remove(file_path)

    # Remember redirect info before deleting
    item_type = attachment.item_type
    item_id = attachment.item_id
    client_id = attachment.client_id

    db.session.delete(attachment)
    db.session.commit()
    flash("Attachment deleted.", "success")

    # Redirect back to the edit page
    redirect_map = {
        "compliance": "vcfo_compliance.edit_item",
        "accounting": "vcfo_accounting.edit_item",
        "audit": "vcfo_audit.edit_item",
    }
    endpoint = redirect_map.get(item_type, "vcfo_dashboard.index")
    return redirect(url_for(endpoint, client_id=client_id, item_id=item_id))
