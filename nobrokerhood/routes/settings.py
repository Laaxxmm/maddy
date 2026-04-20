from flask import Blueprint, render_template, request, flash, redirect, url_for
from flask_login import login_required
from extensions import db
from nobrokerhood.models.settings import NbhSettings
from litigation.services.encryption_service import encrypt, decrypt

settings_bp = Blueprint("nbh_settings", __name__)


@settings_bp.route("/", methods=["GET", "POST"])
@login_required
def index():
    settings = NbhSettings.get()

    if request.method == "POST":
        settings.nbh_username = request.form.get("nbh_username", "").strip()
        settings.society_name = request.form.get("society_name", "").strip()

        password = request.form.get("nbh_password", "").strip()
        if password:
            settings.nbh_password_enc = encrypt(password)

        settings.auto_scrape_enabled = "auto_scrape_enabled" in request.form
        freq = request.form.get("scrape_frequency_hours", "24")
        settings.scrape_frequency_hours = max(1, int(freq)) if freq.isdigit() else 24

        db.session.commit()
        flash("Settings saved.", "success")
        return redirect(url_for("nbh_settings.index"))

    # Mask password for display
    has_password = bool(settings.nbh_password_enc)

    return render_template(
        "nobrokerhood/settings/index.html",
        settings=settings,
        has_password=has_password,
    )
