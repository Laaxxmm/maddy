from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required
from extensions import db
from litigation.models import AppSettings
from litigation import config

settings_bp = Blueprint("lit_settings", __name__, url_prefix="/settings")


@settings_bp.route("/", methods=["GET", "POST"])
@login_required
def settings_view():
    settings = AppSettings.get()

    if request.method == "POST":
        settings.indiankanoon_api_key = request.form.get("indiankanoon_api_key", "").strip() or None

        # Update AI provider in config (runtime only — persisted via .env)
        new_provider = request.form.get("ai_provider", "gemini").strip().lower()
        if new_provider in ("gemini", "claude"):
            config.AI_PROVIDER = new_provider

        db.session.commit()
        flash("Settings saved.", "success")
        return redirect(url_for("lit_settings.settings_view"))

    return render_template(
        "litigation/settings/view.html",
        settings=settings,
        ai_provider=config.AI_PROVIDER,
        gemini_configured=bool(config.GEMINI_API_KEY),
        claude_configured=bool(config.ANTHROPIC_API_KEY and config.ANTHROPIC_API_KEY != "your_anthropic_api_key_here"),
    )
