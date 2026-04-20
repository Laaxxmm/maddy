import threading
from flask import Blueprint, render_template, request, flash, redirect, url_for, jsonify
from flask_login import login_required, current_user
from extensions import db
from nobrokerhood.models.settings import NbhSettings
from nobrokerhood.models.scrape_session import ScrapeSession

scraper_bp = Blueprint("nbh_scraper", __name__)


@scraper_bp.route("/")
@login_required
def index():
    settings = NbhSettings.get()
    sessions = ScrapeSession.query.order_by(ScrapeSession.started_at.desc()).limit(20).all()
    return render_template(
        "nobrokerhood/scraper/index.html",
        settings=settings,
        sessions=sessions,
    )


@scraper_bp.route("/trigger", methods=["POST"])
@login_required
def trigger():
    settings = NbhSettings.get()
    if not settings.nbh_username or not settings.nbh_password_enc:
        flash("Please configure NoBrokerHood credentials in Settings first.", "warning")
        return redirect(url_for("nbh_scraper.index"))

    session_obj = ScrapeSession(
        triggered_by="manual",
        user_id=current_user.id,
    )
    db.session.add(session_obj)
    db.session.commit()
    session_id = session_obj.id

    # Run scraper in background thread
    from nobrokerhood.services.scraper_service import run_scrape
    from flask import current_app

    app = current_app._get_current_object()
    t = threading.Thread(target=run_scrape, args=(app, session_id), daemon=True)
    t.start()

    flash("Scraping started. Refresh this page to check progress.", "info")
    return redirect(url_for("nbh_scraper.index"))


@scraper_bp.route("/status/<int:session_id>")
@login_required
def status(session_id):
    s = ScrapeSession.query.get_or_404(session_id)
    return jsonify({
        "id": s.id,
        "status": s.status,
        "records_found": s.records_found,
        "records_added": s.records_added,
        "error_message": s.error_message,
    })
