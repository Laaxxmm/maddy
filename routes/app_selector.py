from flask import Blueprint, render_template
from flask_login import login_required

app_selector_bp = Blueprint("app_selector", __name__)


# Define available applications — add new apps here
APPS = [
    {
        "name": "Litigation Tool",
        "description": "Tax litigation case analysis with AI-powered summarisation, Q&A, and document drafting.",
        "icon": "bi-briefcase-fill",
        "color": "#1A3C6E",
        "url_endpoint": "lit_clients.list_clients",
    },
    {
        "name": "VCFO Tracker",
        "description": "Virtual CFO client tracking — compliance, accounting, and audit management.",
        "icon": "bi-graph-up-arrow",
        "color": "#0D6238",
        "url_endpoint": "vcfo_dashboard.index",
    },
    {
        "name": "NoBrokerHood",
        "description": "Society financial dashboard — transactions, collections, vendor payments, and reports.",
        "icon": "bi-building",
        "color": "#6C3483",
        "url_endpoint": "nbh_dashboard.index",
    },
]


@app_selector_bp.route("/")
@login_required
def index():
    return render_template("app_selector/index.html", apps=APPS)
