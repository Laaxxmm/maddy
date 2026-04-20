"""
Combined Tool - All Applications in One Place

Run with: python app.py
Access at: http://127.0.0.1:5000
Default login: admin / admin123
"""

import logging
import sys
from pathlib import Path
from datetime import date

from flask import Flask, redirect, url_for
from flask_login import current_user

from config import Config
from extensions import db, login_manager


def create_app() -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)

    # ── Initialize extensions ──
    db.init_app(app)
    login_manager.init_app(app)

    @login_manager.user_loader
    def load_user(user_id):
        from models.user import User
        return db.session.get(User, int(user_id))

    # ── Register shared blueprints ──
    from routes.auth import auth_bp
    from routes.app_selector import app_selector_bp

    app.register_blueprint(auth_bp, url_prefix="/auth")
    app.register_blueprint(app_selector_bp)

    # ── Register Litigation blueprints ──
    from litigation.routes.clients import clients_bp as lit_clients_bp
    from litigation.routes.notices import notices_bp as lit_notices_bp
    from litigation.routes.analysis import analysis_bp as lit_analysis_bp
    from litigation.routes.qa_flow import qa_bp as lit_qa_bp
    from litigation.routes.documents import documents_bp as lit_documents_bp
    from litigation.routes.references import references_bp as lit_references_bp
    from litigation.routes.settings import settings_bp as lit_settings_bp

    app.register_blueprint(lit_clients_bp, url_prefix="/litigation/clients")
    app.register_blueprint(lit_notices_bp, url_prefix="/litigation/notices")
    app.register_blueprint(lit_analysis_bp, url_prefix="/litigation/analysis")
    app.register_blueprint(lit_qa_bp, url_prefix="/litigation/qa")
    app.register_blueprint(lit_documents_bp, url_prefix="/litigation/documents")
    app.register_blueprint(lit_references_bp, url_prefix="/litigation/references")
    app.register_blueprint(lit_settings_bp, url_prefix="/litigation/settings")

    # ── Register VCFO blueprints ──
    from vcfo.routes.dashboard import dashboard_bp as vcfo_dashboard_bp
    from vcfo.routes.clients import clients_bp as vcfo_clients_bp
    from vcfo.routes.compliance import compliance_bp as vcfo_compliance_bp
    from vcfo.routes.accounting import accounting_bp as vcfo_accounting_bp
    from vcfo.routes.audit import audit_bp as vcfo_audit_bp
    from vcfo.routes.attachments import attachments_bp as vcfo_attachments_bp

    app.register_blueprint(vcfo_dashboard_bp, url_prefix="/vcfo/dashboard")
    app.register_blueprint(vcfo_clients_bp, url_prefix="/vcfo/clients")
    app.register_blueprint(vcfo_compliance_bp, url_prefix="/vcfo/compliance")
    app.register_blueprint(vcfo_accounting_bp, url_prefix="/vcfo/accounting")
    app.register_blueprint(vcfo_audit_bp, url_prefix="/vcfo/audit")
    app.register_blueprint(vcfo_attachments_bp, url_prefix="/vcfo/attachments")

    # ── Register NoBrokerHood blueprints ──
    from nobrokerhood.routes.dashboard import dashboard_bp as nbh_dashboard_bp
    from nobrokerhood.routes.transactions import transactions_bp as nbh_transactions_bp
    from nobrokerhood.routes.upload import upload_bp as nbh_upload_bp
    from nobrokerhood.routes.scraper import scraper_bp as nbh_scraper_bp
    from nobrokerhood.routes.settings import settings_bp as nbh_settings_bp

    app.register_blueprint(nbh_dashboard_bp, url_prefix="/nobrokerhood/dashboard")
    app.register_blueprint(nbh_transactions_bp, url_prefix="/nobrokerhood/transactions")
    app.register_blueprint(nbh_upload_bp, url_prefix="/nobrokerhood/upload")
    app.register_blueprint(nbh_scraper_bp, url_prefix="/nobrokerhood/scraper")
    app.register_blueprint(nbh_settings_bp, url_prefix="/nobrokerhood/settings")

    # ── Root route ──
    @app.route("/")
    def index():
        if current_user.is_authenticated:
            return redirect(url_for("app_selector.index"))
        return redirect(url_for("auth.login"))

    # ── VCFO context processor ──
    @app.context_processor
    def inject_today():
        return {"today": date.today()}

    # ══════════════════════════════════════════════════
    # Jinja Filters (from both apps)
    # ══════════════════════════════════════════════════

    import re as _re
    import json as _json
    from markupsafe import Markup, escape

    # ── Litigation: from_json ──
    @app.template_filter("from_json")
    def from_json_filter(value):
        """Parse a JSON string into a Python object for use in templates."""
        if not value:
            return None
        try:
            return _json.loads(value)
        except (ValueError, TypeError):
            return None

    # ── VCFO: indiandate ──
    @app.template_filter("indiandate")
    def indian_date_filter(d):
        if d is None:
            return "-"
        if isinstance(d, str):
            return d
        return d.strftime("%d-%m-%Y")

    # ── VCFO: inr ──
    @app.template_filter("inr")
    def inr_filter(value):
        if value is None or value == 0:
            return "-"
        return f"\u20b9{value:,.2f}"

    # ── Litigation: render_summary (comprehensive 11-section layout) ──
    @app.template_filter("render_summary")
    def render_summary(text):
        """Render AI summary — comprehensive 11-section CA/litigation analysis layout."""
        if not text:
            return ""

        def _md(s):
            s = str(escape(s))
            s = _re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
            return s

        def _parse_secs(raw):
            secs, cur_key, cur_lines = {}, None, []
            for ln in raw.split("\n"):
                m = _re.match(r"^##\s+(\d+)[.\s]*(.*)", ln.strip())
                if m:
                    if cur_key: secs[cur_key] = "\n".join(cur_lines).strip()
                    cur_key, cur_lines = m.group(1), []
                elif cur_key is not None:
                    cur_lines.append(ln)
            if cur_key: secs[cur_key] = "\n".join(cur_lines).strip()
            return secs

        def _bullets(content, limit=30, bullet_color="#1A3C6E"):
            parts = []
            for ln in content.split("\n"):
                s = _re.sub(r"^[-\u2022*]\s*", "", ln.strip())
                if not s: continue
                parts.append(f'<div class="mb-1 small"><span class="me-1" style="color:{bullet_color};">\u2022</span>{_md(s)}</div>')
                if len(parts) >= limit: break
            return "\n".join(parts)

        def _numbered_items(content):
            items, cur = [], None
            for ln in content.split("\n"):
                s = ln.strip()
                m = _re.match(r"^\d+\.\s+\*\*(.*?)\*\*\s*(.*)", s)
                if not m:
                    m2 = _re.match(r"^\d+\.\s+(.*)", s)
                    t, b = (m2.group(1).strip(" *"), "") if m2 else (None, "")
                else:
                    t = m.group(1).strip()
                    b = m.group(2).strip(" -\u2013") if m.lastindex >= 2 else ""
                if t:
                    if cur: items.append(cur)
                    cur = [t, b]
                elif cur and s and not s.startswith("##"):
                    extra = _re.sub(r"^\s*[-\u2022*]\s*", "", _re.sub(r"\*\*", "", s))
                    if extra: cur[1] = (cur[1] + " " + extra).strip()
            if cur: items.append(cur)
            return items

        def _issue_items(content):
            issues, cur = [], None
            for ln in content.split("\n"):
                s = ln.strip()
                m = _re.match(r"^\d+\.\s+\*\*(.*?)\*\*", s)
                if m:
                    if cur: issues.append(cur)
                    tail = s[m.end():].strip(" -\u2013")
                    cur = {"title": m.group(1).strip(), "body": tail, "sub": []}
                elif cur is not None and s and not s.startswith("##"):
                    cur["sub"].append(s)
            if cur: issues.append(cur)
            return issues

        secs = _parse_secs(text)
        h = []

        # 1: Basic Details
        s1 = secs.get("1", "")
        if s1:
            h.append(f'''
<div class="card mb-3 border-0" style="border-left:4px solid #1A3C6E !important;">
  <div class="card-header py-2 fw-bold small text-white" style="background:#1A3C6E;">
    <i class="bi bi-file-earmark-text-fill me-1"></i>BASIC DETAILS</div>
  <div class="card-body py-2" style="background:#EBF4FF;">{_bullets(s1, 20, "#1A3C6E")}</div>
</div>''')

        # 2 & 3: Jurisdiction | Nature of Proceedings
        s2, s3 = secs.get("2", ""), secs.get("3", "")
        if s2 or s3:
            l2 = f'<div class="card h-100 border-0" style="border-left:4px solid #7B2D8B !important;"><div class="card-header py-2 fw-bold small text-white" style="background:#7B2D8B;"><i class="bi bi-shield-check me-1"></i>JURISDICTION &amp; LEGAL VALIDITY</div><div class="card-body py-2" style="background:#F9F0FF;">{_bullets(s2, 15, "#7B2D8B")}</div></div>'
            l3 = f'<div class="card h-100 border-0" style="border-left:4px solid #0D6238 !important;"><div class="card-header py-2 fw-bold small text-white" style="background:#0D6238;"><i class="bi bi-journals me-1"></i>NATURE OF PROCEEDINGS</div><div class="card-body py-2" style="background:#EBF4F0;">{_bullets(s3, 15, "#0D6238")}</div></div>'
            h.append(f'<div class="row g-3 mb-3"><div class="col-md-6">{l2}</div><div class="col-md-6">{l3}</div></div>')

        # 4: Issue-wise Analysis
        s4 = secs.get("4", "")
        if s4:
            issues = _issue_items(s4)
            h.append('''<div class="mb-3">
  <div class="py-2 px-3 fw-bold small text-white mb-2" style="background:#C0392B;border-radius:6px;">
    <i class="bi bi-exclamation-triangle-fill me-1"></i>ISSUE-WISE ANALYSIS</div>''')
            for idx, iss in enumerate(issues, 1):
                strength = ""
                sub_html = []
                for sb in iss["sub"]:
                    sb_clean = _re.sub(r"\*\*", "", sb).strip(" -\u2022")
                    if "Strength" in sb or "strength" in sb:
                        lc = sb_clean.lower()
                        badge_cls = "danger" if "strong" in lc else ("warning text-dark" if "moderate" in lc else "success")
                        strength = f'<span class="badge bg-{badge_cls} ms-2" style="font-size:0.65rem;">{sb_clean.split(":")[-1].strip()}</span>'
                    else:
                        sub_html.append(f'<div class="small text-muted"><span class="fw-semibold" style="color:#555;">{_md(sb_clean)}</span></div>')
                sub_block = "\n".join(sub_html[:4])
                title_snip = (iss["title"][:80] + "\u2026") if len(iss["title"]) > 80 else iss["title"]
                h.append(f'''  <div class="card mb-2 border-0 border-start border-3" style="border-color:#C0392B !important;">
    <div class="card-body py-2 px-3" style="background:#FFF5F5;">
      <div class="fw-semibold small" style="color:#C0392B;">Issue {idx}: {escape(title_snip)}{strength}</div>
      {sub_block}
    </div></div>''')
            if not issues:
                h.append(f'<div class="small">{_bullets(s4, 30, "#C0392B")}</div>')
            h.append('</div>')

        # 5 & 6: Natural Justice | Procedural Defects
        s5, s6 = secs.get("5", ""), secs.get("6", "")
        if s5 or s6:
            l5 = f'<div class="card h-100 border-0" style="border-left:4px solid #D97706 !important;"><div class="card-header py-2 fw-bold small text-white" style="background:#D97706;"><i class="bi bi-person-check-fill me-1"></i>PRINCIPLES OF NATURAL JUSTICE</div><div class="card-body py-2" style="background:#FFFBEB;">{_bullets(s5, 10, "#D97706")}</div></div>'
            l6 = f'<div class="card h-100 border-0" style="border-left:4px solid #9B2335 !important;"><div class="card-header py-2 fw-bold small text-white" style="background:#9B2335;"><i class="bi bi-bug-fill me-1"></i>PROCEDURAL DEFECTS</div><div class="card-body py-2" style="background:#FFF0F0;">{_bullets(s6, 10, "#9B2335")}</div></div>'
            h.append(f'<div class="row g-3 mb-3"><div class="col-md-6">{l5}</div><div class="col-md-6">{l6}</div></div>')

        # 7: Tax & Penalty Exposure
        s7 = secs.get("7", "")
        if s7:
            h.append(f'''
<div class="card mb-3 border-0" style="border-left:4px solid #B45309 !important;">
  <div class="card-header py-2 fw-bold small text-white" style="background:#B45309;">
    <i class="bi bi-currency-rupee me-1"></i>TAX &amp; PENALTY EXPOSURE</div>
  <div class="card-body py-2" style="background:#FFFBEB;">{_bullets(s7, 15, "#B45309")}</div>
</div>''')

        # 8: Risk Assessment
        s8 = secs.get("8", "")
        if s8:
            s8_upper = s8.upper()
            if "\U0001f534 HIGH" in s8_upper or "OVERALL RISK LEVEL: HIGH" in s8_upper or ": HIGH" in s8_upper or "HIGH" in s8_upper[:80]:
                risk_bg, risk_badge = "#C0392B", "\U0001f534 HIGH RISK"
                risk_body_bg = "#FFF5F5"
            elif "\U0001f7e1 MODERATE" in s8_upper or "MODERATE" in s8_upper[:80]:
                risk_bg, risk_badge = "#D97706", "\U0001f7e1 MODERATE RISK"
                risk_body_bg = "#FFFBEB"
            else:
                risk_bg, risk_badge = "#0D6238", "\U0001f7e2 LOW RISK"
                risk_body_bg = "#F0FFF4"
            h.append(f'''
<div class="card mb-3 border-0" style="border-left:4px solid {risk_bg} !important;">
  <div class="card-header py-2 fw-bold small text-white d-flex justify-content-between align-items-center" style="background:{risk_bg};">
    <span><i class="bi bi-speedometer2 me-1"></i>RISK ASSESSMENT</span>
    <span class="badge bg-white fw-bold" style="color:{risk_bg};font-size:0.75rem;">{risk_badge}</span>
  </div>
  <div class="card-body py-2" style="background:{risk_body_bg};">{_bullets(s8, 15, risk_bg)}</div>
</div>''')

        # 9: Strategy & Next Steps
        s9 = secs.get("9", "")
        if s9:
            items9 = _numbered_items(s9)
            if items9:
                h.append('''<div class="mb-3">
  <div class="py-2 px-3 fw-bold small text-white mb-2" style="background:#0D6238;border-radius:6px;">
    <i class="bi bi-lightbulb-fill me-1"></i>STRATEGY &amp; NEXT STEPS</div>''')
                for idx, (title, body) in enumerate(items9, 1):
                    snip = (" ".join(body.split())[:200] + "\u2026") if len(" ".join(body.split())) > 200 else " ".join(body.split())
                    h.append(f'''  <div class="card mb-2 border-0 border-start border-3" style="border-color:#0D6238 !important;">
    <div class="card-body py-2 px-3" style="background:#F0FFF4;">
      <div class="fw-semibold small" style="color:#0D6238;">{idx}. {escape(title)}</div>
      <div class="small text-muted mt-1">{_md(snip)}</div>
    </div></div>''')
                h.append('</div>')
            else:
                h.append(f'''
<div class="card mb-3 border-0" style="border-left:4px solid #0D6238 !important;">
  <div class="card-header py-2 fw-bold small text-white" style="background:#0D6238;">
    <i class="bi bi-lightbulb-fill me-1"></i>STRATEGY &amp; NEXT STEPS</div>
  <div class="card-body py-2" style="background:#F0FFF4;">{_bullets(s9, 20, "#0D6238")}</div>
</div>''')

        # 10: Deadlines
        s10 = secs.get("10", "")
        if s10:
            h.append(f'''
<div class="card mb-3 border-0">
  <div class="card-header py-2 fw-bold small text-white" style="background:#1A3C6E;">
    <i class="bi bi-alarm-fill me-1"></i>DEADLINES &amp; CRITICAL DATES</div>
  <div class="card-body py-2" style="background:#FFF8E1;">{_bullets(s10, 10, "#1A3C6E")}</div>
</div>''')

        # 11: Drafting Support
        s11 = secs.get("11", "")
        if s11:
            items11 = _numbered_items(s11)
            if items11:
                h.append('''<div class="mb-3">
  <div class="py-2 px-3 fw-bold small text-white mb-2" style="background:#2563eb;border-radius:6px;">
    <i class="bi bi-pencil-square me-1"></i>DRAFTING SUPPORT \u2014 REPLY / APPEAL SKELETON</div>''')
                for idx, (title, body) in enumerate(items11, 1):
                    snip = (" ".join(body.split())[:200] + "\u2026") if len(" ".join(body.split())) > 200 else " ".join(body.split())
                    h.append(f'''  <div class="card mb-2 border-0 border-start border-3" style="border-color:#2563eb !important;">
    <div class="card-body py-2 px-3" style="background:#EFF6FF;">
      <div class="fw-semibold small" style="color:#2563eb;">Ground {idx}: {escape(title)}</div>
      <div class="small text-muted mt-1">{_md(snip)}</div>
    </div></div>''')
                h.append('</div>')
            else:
                h.append(f'''
<div class="card mb-3 border-0" style="border-left:4px solid #2563eb !important;">
  <div class="card-header py-2 fw-bold small text-white" style="background:#2563eb;">
    <i class="bi bi-pencil-square me-1"></i>DRAFTING SUPPORT \u2014 REPLY / APPEAL SKELETON</div>
  <div class="card-body py-2" style="background:#EFF6FF;">{_bullets(s11, 20, "#2563eb")}</div>
</div>''')

        # Fallback
        if not h:
            for sec_key in ["1","2","3","4","5","6","7"]:
                sv = secs.get(sec_key, "")
                if sv:
                    h.append(f'<div class="mb-2">{_bullets(sv)}</div>')

        return Markup("\n".join(h))

    return app


def startup_checks():
    """Run pre-launch checks and print warnings."""
    from litigation import config as lit_config
    logger = logging.getLogger("startup")

    tesseract_path = Path(lit_config.TESSERACT_CMD)
    if not tesseract_path.exists():
        logger.warning(
            "Tesseract OCR not found at %s. Scanned PDFs will not be processed.",
            lit_config.TESSERACT_CMD,
        )

    logger.info("AI Provider: %s", lit_config.AI_PROVIDER.upper())
    if lit_config.AI_PROVIDER == "gemini" and not lit_config.GEMINI_API_KEY:
        logger.warning("GEMINI_API_KEY is not set in .env. AI features will not work.")
    if lit_config.AI_PROVIDER == "claude" and (not lit_config.ANTHROPIC_API_KEY or lit_config.ANTHROPIC_API_KEY == "your_anthropic_api_key_here"):
        logger.warning("ANTHROPIC_API_KEY is not set in .env. AI features will not work.")


if __name__ == "__main__":
    from config import Config as _cfg

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(str(_cfg.LOGS_DIR / "combined.log")),
        ],
    )

    startup_checks()

    app = create_app()

    with app.app_context():
        db.create_all()
        # Ensure default admin user exists
        from models.user import User
        if User.query.count() == 0:
            admin = User(username="admin", role="admin")
            admin.set_password("admin123")
            db.session.add(admin)
            db.session.commit()
            print("Default admin created: admin / admin123")
        # Ensure Litigation AppSettings row exists
        from litigation.models import AppSettings
        AppSettings.get()
        # Ensure NoBrokerHood settings and default categories exist
        from nobrokerhood.models import NbhSettings, TransactionCategory
        NbhSettings.get()
        TransactionCategory.seed_defaults()

    print("\n" + "=" * 50)
    print("  Combined Tool is running!")
    print("  Open: http://127.0.0.1:5000")
    print("  Login: admin / admin123")
    print("=" * 50 + "\n")

    app.run(host="127.0.0.1", port=5000, debug=True, use_reloader=False)
