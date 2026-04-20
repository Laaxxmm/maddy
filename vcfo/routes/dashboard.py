from flask import Blueprint, render_template
from flask_login import login_required, current_user
from vcfo.services.dashboard_stats import get_dashboard_stats, get_client_summary

dashboard_bp = Blueprint("vcfo_dashboard", __name__)


@dashboard_bp.route("/")
@login_required
def index():
    stats = get_dashboard_stats(current_user)
    summaries = get_client_summary(current_user)
    return render_template("vcfo/dashboard/index.html", stats=stats, summaries=summaries)
