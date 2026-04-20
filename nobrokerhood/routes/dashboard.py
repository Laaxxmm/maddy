from flask import Blueprint, render_template
from flask_login import login_required
from nobrokerhood.services.dashboard_stats import get_dashboard_stats

dashboard_bp = Blueprint("nbh_dashboard", __name__)


@dashboard_bp.route("/")
@login_required
def index():
    stats = get_dashboard_stats()
    return render_template("nobrokerhood/dashboard/index.html", stats=stats)
