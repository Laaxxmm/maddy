import os
from flask import Blueprint, render_template, redirect, url_for, flash, request, current_app, send_from_directory
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename
from datetime import datetime, date
from collections import OrderedDict
from extensions import db
from vcfo.models.client import Client
from vcfo.models.compliance import ComplianceItem

compliance_bp = Blueprint("vcfo_compliance", __name__)

MONTH_ORDER = [
    "Apr", "May", "Jun", "Jul", "Aug", "Sep",
    "Oct", "Nov", "Dec", "Jan", "Feb", "Mar"
]


@compliance_bp.route("/<int:client_id>")
@login_required
def list_items(client_id):
    client = Client.query.get_or_404(client_id)
    if not current_user.is_admin and client.assigned_to != current_user.id:
        flash("Access denied.", "danger")
        return redirect(url_for("vcfo_dashboard.index"))

    category = request.args.get("category", "all")
    status = request.args.get("status", "all")

    query = ComplianceItem.query.filter_by(client_id=client_id)
    if category != "all":
        query = query.filter_by(category=category)
    if status != "all":
        query = query.filter_by(status=status)

    items = query.order_by(ComplianceItem.due_date.asc().nullslast()).all()

    # Build ordered month list for FY
    start_year = int(client.financial_year.split("-")[0])
    months = []
    for i, m in enumerate(MONTH_ORDER):
        year = start_year if i < 9 else start_year + 1
        months.append(f"{m}-{year}")

    # Group items by month based on due_date
    # Also create "Quarterly" and "Annual" buckets
    month_grouped = OrderedDict()
    for ml in months:
        month_grouped[ml] = []

    # Special buckets
    quarterly_items = []
    annual_items = []

    for item in items:
        placed = False
        if item.due_date:
            # Map due_date to month label
            due_month_abbr = item.due_date.strftime("%b")
            due_year = item.due_date.year
            month_label = f"{due_month_abbr}-{due_year}"
            if month_label in month_grouped:
                month_grouped[month_label].append(item)
                placed = True

        if not placed:
            # Try to extract from period or item_name
            if item.period and item.period.startswith("Q"):
                quarterly_items.append(item)
            elif item.period == "Annual":
                annual_items.append(item)
            else:
                # Put in first month as fallback
                month_grouped[months[0]].append(item)

    if quarterly_items:
        month_grouped["Quarterly"] = quarterly_items
    if annual_items:
        month_grouped["Annual"] = annual_items

    # Remove empty months
    month_grouped = OrderedDict(
        (k, v) for k, v in month_grouped.items() if v
    )

    # Build category-wise grouping for Quarterly and Annual
    CATEGORY_ORDER = ["GST", "TDS", "Income Tax", "Reconciliation"]
    cat_grouped = {}
    for special_key in ["Quarterly", "Annual"]:
        if special_key in month_grouped:
            cat_dict = OrderedDict()
            for item in month_grouped[special_key]:
                cat_dict.setdefault(item.category, []).append(item)
            # Reorder by CATEGORY_ORDER
            ordered = OrderedDict()
            for cat in CATEGORY_ORDER:
                if cat in cat_dict:
                    ordered[cat] = cat_dict[cat]
            for cat in cat_dict:
                if cat not in ordered:
                    ordered[cat] = cat_dict[cat]
            cat_grouped[special_key] = ordered

    # Stats per month
    today = date.today()
    month_stats = {}
    for ml, month_items in month_grouped.items():
        total = len(month_items)
        done = sum(1 for i in month_items if i.status in ("Completed", "Not Applicable"))
        overdue = sum(
            1 for i in month_items
            if i.due_date and i.due_date < today and i.status in ("Pending", "In Progress")
        )
        month_stats[ml] = {"total": total, "done": done, "overdue": overdue}

    # Overall stats
    total_all = len(items)
    done_all = sum(1 for i in items if i.status in ("Completed", "Not Applicable"))

    return render_template(
        "vcfo/compliance/list.html",
        client=client,
        months=list(month_grouped.keys()),
        month_grouped=month_grouped,
        month_stats=month_stats,
        total_all=total_all,
        done_all=done_all,
        current_category=category,
        current_status=status,
        today=today,
        cat_grouped=cat_grouped,
    )


@compliance_bp.route("/<int:client_id>/item/<int:item_id>/edit", methods=["GET", "POST"])
@login_required
def edit_item(client_id, item_id):
    client = Client.query.get_or_404(client_id)
    item = ComplianceItem.query.get_or_404(item_id)

    if not current_user.is_admin and client.assigned_to != current_user.id:
        flash("Access denied.", "danger")
        return redirect(url_for("vcfo_dashboard.index"))

    if request.method == "POST":
        item.status = request.form.get("status", item.status)
        item.payment_status = request.form.get("payment_status") or None
        item.notes = request.form.get("notes", "").strip() or None

        completion = request.form.get("completion_date")
        item.completion_date = datetime.strptime(completion, "%Y-%m-%d").date() if completion else None

        filed = request.form.get("filed_date")
        item.filed_date = datetime.strptime(filed, "%Y-%m-%d").date() if filed else None

        amount = request.form.get("amount")
        item.amount = float(amount) if amount else None

        late_fees = request.form.get("late_fees")
        item.late_fees = float(late_fees) if late_fees else 0.0

        interest = request.form.get("interest")
        item.interest = float(interest) if interest else 0.0

        # Handle multiple file uploads
        from vcfo.routes.attachments import save_attachments
        files = request.files.getlist("attachments")
        save_attachments(files, client_id, "compliance", item_id)

        db.session.commit()
        flash("Compliance item updated.", "success")
        return redirect(url_for("vcfo_compliance.edit_item", client_id=client_id, item_id=item_id))

    from vcfo.routes.attachments import get_attachments
    item_attachments = get_attachments("compliance", item_id)
    return render_template("vcfo/compliance/edit_item.html", client=client, item=item, attachments=item_attachments)
