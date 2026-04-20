import os
from flask import Blueprint, render_template, redirect, url_for, flash, request, current_app, send_from_directory
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename
from datetime import datetime
from extensions import db
from vcfo.models.client import Client
from vcfo.models.audit import AuditItem

audit_bp = Blueprint("vcfo_audit", __name__)


@audit_bp.route("/<int:client_id>")
@login_required
def list_items(client_id):
    client = Client.query.get_or_404(client_id)
    if not current_user.is_admin and client.assigned_to != current_user.id:
        flash("Access denied.", "danger")
        return redirect(url_for("vcfo_dashboard.index"))

    status = request.args.get("status", "all")
    query = AuditItem.query.filter_by(client_id=client_id)
    if status != "all":
        query = query.filter_by(status=status)

    items = query.order_by(AuditItem.category, AuditItem.id).all()

    grouped = {}
    for item in items:
        grouped.setdefault(item.category, []).append(item)

    return render_template(
        "vcfo/audit/list.html",
        client=client,
        grouped=grouped,
        current_status=status,
    )


@audit_bp.route("/<int:client_id>/item/<int:item_id>/edit", methods=["GET", "POST"])
@login_required
def edit_item(client_id, item_id):
    client = Client.query.get_or_404(client_id)
    item = AuditItem.query.get_or_404(item_id)

    if not current_user.is_admin and client.assigned_to != current_user.id:
        flash("Access denied.", "danger")
        return redirect(url_for("vcfo_dashboard.index"))

    if request.method == "POST":
        item.status = request.form.get("status", item.status)
        item.notes = request.form.get("notes", "").strip() or None
        item.responsible_person = request.form.get("responsible_person", "").strip() or None

        review = request.form.get("review_date")
        item.review_date = datetime.strptime(review, "%Y-%m-%d").date() if review else None

        # Handle multiple file uploads
        from vcfo.routes.attachments import save_attachments
        files = request.files.getlist("attachments")
        save_attachments(files, client_id, "audit", item_id)

        db.session.commit()
        flash("Audit item updated.", "success")
        return redirect(url_for("vcfo_audit.edit_item", client_id=client_id, item_id=item_id))

    from vcfo.routes.attachments import get_attachments
    item_attachments = get_attachments("audit", item_id)
    return render_template("vcfo/audit/edit_item.html", client=client, item=item, attachments=item_attachments)
