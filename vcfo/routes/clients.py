from flask import Blueprint, render_template, redirect, url_for, flash, request
from flask_login import login_required, current_user
from extensions import db
from vcfo.models.client import Client
from models.user import User
from vcfo.services.auto_populate import populate_all
from routes.auth import admin_required

clients_bp = Blueprint("vcfo_clients", __name__)


def _get_clients():
    """Get clients filtered by user role."""
    query = Client.query.filter_by(is_active=True)
    if not current_user.is_admin:
        query = query.filter_by(assigned_to=current_user.id)
    return query.order_by(Client.name).all()


@clients_bp.route("/")
@login_required
def list_clients():
    clients = _get_clients()
    return render_template("vcfo/clients/list.html", clients=clients)


@clients_bp.route("/add", methods=["GET", "POST"])
@login_required
def add_client():
    users = User.query.filter_by(is_active=True).all() if current_user.is_admin else []
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        pan = request.form.get("pan", "").strip().upper()
        gstin = request.form.get("gstin", "").strip().upper()
        financial_year = request.form.get("financial_year", "").strip()

        if not name or not pan or not financial_year:
            flash("Name, PAN, and Financial Year are required.", "danger")
            return render_template("vcfo/clients/add.html", users=users)

        existing = Client.query.filter_by(pan=pan, financial_year=financial_year).first()
        if existing:
            flash(f"Client with PAN {pan} for FY {financial_year} already exists.", "danger")
            return render_template("vcfo/clients/add.html", users=users)

        client = Client(
            name=name,
            pan=pan,
            gstin=gstin or None,
            contact_person=request.form.get("contact_person", "").strip() or None,
            email=request.form.get("email", "").strip() or None,
            phone=request.form.get("phone", "").strip() or None,
            entity_type=request.form.get("entity_type") or None,
            financial_year=financial_year,
            gst_filing_type=request.form.get("gst_filing_type", "monthly"),
        )

        assigned = request.form.get("assigned_to")
        if assigned and current_user.is_admin:
            client.assigned_to = int(assigned)
        elif not current_user.is_admin:
            client.assigned_to = current_user.id

        db.session.add(client)
        db.session.commit()

        # Auto-populate all trackers
        populate_all(client)

        flash(f"Client '{name}' added with all trackers populated.", "success")
        return redirect(url_for("vcfo_clients.detail", client_id=client.id))

    return render_template("vcfo/clients/add.html", users=users)


@clients_bp.route("/<int:client_id>")
@login_required
def detail(client_id):
    client = Client.query.get_or_404(client_id)
    if not current_user.is_admin and client.assigned_to != current_user.id:
        flash("Access denied.", "danger")
        return redirect(url_for("vcfo_clients.list_clients"))
    return render_template("vcfo/clients/detail.html", client=client)


@clients_bp.route("/<int:client_id>/edit", methods=["GET", "POST"])
@login_required
def edit_client(client_id):
    client = Client.query.get_or_404(client_id)
    if not current_user.is_admin and client.assigned_to != current_user.id:
        flash("Access denied.", "danger")
        return redirect(url_for("vcfo_clients.list_clients"))

    users = User.query.filter_by(is_active=True).all() if current_user.is_admin else []

    if request.method == "POST":
        client.name = request.form.get("name", "").strip()
        client.pan = request.form.get("pan", "").strip().upper()
        client.gstin = request.form.get("gstin", "").strip().upper() or None
        client.contact_person = request.form.get("contact_person", "").strip() or None
        client.email = request.form.get("email", "").strip() or None
        client.phone = request.form.get("phone", "").strip() or None
        client.entity_type = request.form.get("entity_type") or None
        client.gst_filing_type = request.form.get("gst_filing_type", "monthly")

        if current_user.is_admin:
            assigned = request.form.get("assigned_to")
            client.assigned_to = int(assigned) if assigned else None

        db.session.commit()
        flash("Client updated.", "success")
        return redirect(url_for("vcfo_clients.detail", client_id=client.id))

    return render_template("vcfo/clients/edit.html", client=client, users=users)


@clients_bp.route("/<int:client_id>/delete", methods=["POST"])
@admin_required
def delete_client(client_id):
    client = Client.query.get_or_404(client_id)
    name = client.name
    db.session.delete(client)
    db.session.commit()
    flash(f"Client '{name}' deleted.", "success")
    return redirect(url_for("vcfo_clients.list_clients"))
