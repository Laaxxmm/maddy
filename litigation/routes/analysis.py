import json
import re
import logging
import threading
from flask import Blueprint, render_template, redirect, url_for, flash, current_app, request
from flask_login import login_required
from extensions import db
from litigation.models import Notice, Case

logger = logging.getLogger(__name__)
analysis_bp = Blueprint("lit_analysis", __name__, url_prefix="/notices")


def _strip_fences(text: str) -> str:
    """Strip markdown code fences (```json ... ```) from a string.
    Handles both closed fences and truncated (unclosed) fences."""
    text = text.strip()
    # Complete fence: ```json ... ```
    fence = re.search(r"```(?:json)?\s*\n?(.*?)```", text, re.DOTALL)
    if fence:
        return fence.group(1).strip()
    # Unclosed fence: ```json ... (no closing)
    open_fence = re.match(r"^```(?:json)?\s*\n?(.*)", text, re.DOTALL)
    if open_fence:
        return open_fence.group(1).strip()
    return text


def _safe_json_list(raw_json: str, target_key: str = None) -> list:
    """
    Parse a JSON string into a list.
    Handles:
    - Plain JSON list
    - JSON object (returns target_key list or all values)
    - List wrapping a raw JSON string (with or without markdown fences)
    - Markdown-fenced JSON at top level
    """
    if not raw_json:
        return []

    # First try direct parse
    try:
        data = json.loads(raw_json)
    except (json.JSONDecodeError, TypeError):
        # Maybe the whole thing is fenced
        try:
            data = json.loads(_strip_fences(raw_json))
        except (json.JSONDecodeError, TypeError):
            return []

    # If it's a dict, extract the right key
    if isinstance(data, dict):
        for key in ([target_key] if target_key else ["legal_issues", "demands", "action_items", "document_references"]):
            if key and key in data and isinstance(data[key], list):
                return data[key]
        return []

    if not isinstance(data, list):
        return [data] if data else []

    # If list has exactly one string item — it may be a stringified JSON
    if len(data) == 1 and isinstance(data[0], str):
        inner = _strip_fences(data[0])
        if inner.startswith("{") or inner.startswith("["):
            try:
                parsed = json.loads(inner)
                if isinstance(parsed, dict):
                    for key in ([target_key] if target_key else ["legal_issues", "demands", "action_items", "document_references"]):
                        if key and key in parsed and isinstance(parsed[key], list):
                            return parsed[key]
                elif isinstance(parsed, list):
                    return parsed
            except json.JSONDecodeError:
                pass
        # Return the raw string as a single-item list (will display ugly, but won't crash)
        return [data[0]]

    return data


@analysis_bp.route("/<int:notice_id>/analyze", methods=["GET", "POST"])
@login_required
def analyze_notice(notice_id):
    notice = Notice.query.get_or_404(notice_id)

    if request.method == "GET":
        case = notice.case
        issues = _safe_json_list(case.legal_issues, "legal_issues") if case else []
        demands = _safe_json_list(case.demands, "demands") if case else []
        action_items = _safe_json_list(case.action_items, "action_items") if case else []

        # Ensure demands are dicts
        clean_demands = []
        for d in demands:
            if isinstance(d, dict):
                clean_demands.append(d)
            elif isinstance(d, str):
                clean_demands.append({"section": "—", "amount_inr": "—", "description": d})
        demands = clean_demands

        # Normalise issues — support both plain strings (old) and rich dicts (new)
        rich_issues = []
        for iss in issues:
            if isinstance(iss, str):
                # Skip corrupted entries (raw JSON blobs / fence artifacts)
                s = iss.strip()
                if s.startswith(("```", "{", "[")):
                    continue
                if '"legal_issues"' in s or '"demands"' in s:
                    continue
                rich_issues.append({
                    "title": s,
                    "section": "—",
                    "allegation": "",   # Don't repeat title as allegation
                    "factual_position": "—",
                    "legal_position": "—",
                    "strength": "Moderate",
                    "amount": "Not specified",
                })
            elif isinstance(iss, dict):
                rich_issues.append(iss)

        # Nature of proceedings
        nop = {}
        if case and case.nature_of_proceedings:
            try:
                nop = json.loads(case.nature_of_proceedings)
            except (json.JSONDecodeError, TypeError):
                nop = {}

        return render_template(
            "litigation/analysis/view.html",
            notice=notice,
            case=case,
            issues=rich_issues,
            demands=demands,
            action_items=action_items,
            nature_of_proceedings=nop,
        )

    # POST — trigger analysis
    app = current_app._get_current_object()

    def _run():
        with app.app_context():
            n = Notice.query.get(notice_id)
            if not n.extracted_text:
                from litigation.services.notice_parser import extract_text
                n.extracted_text = extract_text(n.file_path)
                db.session.commit()

            from litigation.services.ai_service import analyze_case
            result = analyze_case(n.extracted_text, n.summary or "")

            # Create or update Case
            case = n.case
            if not case:
                case = Case(
                    client_id=n.client_id,
                    notice_id=n.id,
                    assessment_year=n.assessment_year,
                )
                db.session.add(case)

            case.legal_issues = json.dumps(result.get("legal_issues", []))
            case.demands = json.dumps(result.get("demands", []))
            case.action_items = json.dumps(result.get("action_items", []))
            case.doc_references = json.dumps(result.get("document_references", []))
            case.nature_of_proceedings = json.dumps(result.get("nature_of_proceedings", {}))
            case.status = "analysed"
            db.session.commit()

    thread = threading.Thread(target=_run, daemon=True)
    thread.start()
    flash("Case analysis started. Refresh in a moment.", "info")
    return redirect(url_for("lit_analysis.analyze_notice", notice_id=notice_id))
