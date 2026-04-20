import os
from flask import Blueprint, render_template, redirect, url_for, flash, request, current_app, send_from_directory
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename
from extensions import db
from vcfo.models.client import Client
from vcfo.models.accounting import AccountingItem

accounting_bp = Blueprint("vcfo_accounting", __name__)

MONTH_ORDER = [
    "Apr", "May", "Jun", "Jul", "Aug", "Sep",
    "Oct", "Nov", "Dec", "Jan", "Feb", "Mar"
]


@accounting_bp.route("/<int:client_id>")
@login_required
def list_items(client_id):
    client = Client.query.get_or_404(client_id)
    if not current_user.is_admin and client.assigned_to != current_user.id:
        flash("Access denied.", "danger")
        return redirect(url_for("vcfo_dashboard.index"))

    items = AccountingItem.query.filter_by(client_id=client_id).all()

    # Build ordered month list
    months = []
    start_year = int(client.financial_year.split("-")[0])
    for i, m in enumerate(MONTH_ORDER):
        year = start_year if i < 9 else start_year + 1
        months.append(f"{m}-{year}")

    # Group items by month (ordered)
    from collections import OrderedDict
    month_grouped = OrderedDict()
    for ml in months:
        month_grouped[ml] = []

    for item in items:
        if item.month in month_grouped:
            month_grouped[item.month].append(item)

    # Stats per month
    month_stats = {}
    for ml, month_items in month_grouped.items():
        total = len(month_items)
        done = sum(1 for i in month_items if i.status == "Completed")
        issues = sum(1 for i in month_items if i.status == "Issues Found")
        month_stats[ml] = {"total": total, "done": done, "issues": issues}

    # Overall stats
    total_all = len(items)
    done_all = sum(1 for i in items if i.status == "Completed")

    return render_template(
        "vcfo/accounting/list.html",
        client=client,
        months=months,
        month_grouped=month_grouped,
        month_stats=month_stats,
        total_all=total_all,
        done_all=done_all,
    )


@accounting_bp.route("/<int:client_id>/item/<int:item_id>/edit", methods=["GET", "POST"])
@login_required
def edit_item(client_id, item_id):
    client = Client.query.get_or_404(client_id)
    item = AccountingItem.query.get_or_404(item_id)

    if not current_user.is_admin and client.assigned_to != current_user.id:
        flash("Access denied.", "danger")
        return redirect(url_for("vcfo_dashboard.index"))

    if request.method == "POST":
        item.status = request.form.get("status", item.status)
        item.notes = request.form.get("notes", "").strip() or None
        item.responsible_person = request.form.get("responsible_person", "").strip() or None

        # Handle multiple file uploads
        from vcfo.routes.attachments import save_attachments
        files = request.files.getlist("attachments")
        save_attachments(files, client_id, "accounting", item_id)

        db.session.commit()
        flash("Accounting item updated.", "success")
        return redirect(url_for("vcfo_accounting.edit_item", client_id=client_id, item_id=item_id))

    from vcfo.routes.attachments import get_attachments
    item_attachments = get_attachments("accounting", item_id)
    return render_template("vcfo/accounting/edit_item.html", client=client, item=item, attachments=item_attachments)


@accounting_bp.route("/<int:client_id>/quick-update", methods=["POST"])
@login_required
def quick_update(client_id):
    """AJAX-style quick status update from the grid."""
    client = Client.query.get_or_404(client_id)
    if not current_user.is_admin and client.assigned_to != current_user.id:
        flash("Access denied.", "danger")
        return redirect(url_for("vcfo_dashboard.index"))

    item_id = request.form.get("item_id")
    new_status = request.form.get("status")
    if item_id and new_status:
        item = AccountingItem.query.get_or_404(int(item_id))
        item.status = new_status
        db.session.commit()
        flash("Status updated.", "success")

    return redirect(url_for("vcfo_accounting.list_items", client_id=client_id))
