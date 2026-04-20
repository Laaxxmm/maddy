import json
from flask import Blueprint, render_template, request, jsonify, redirect, url_for, flash
from flask_login import login_required
from extensions import db
from litigation.models import Case

qa_bp = Blueprint("lit_qa", __name__, url_prefix="/cases")


@qa_bp.route("/<int:case_id>/qa")
@login_required
def qa_session(case_id):
    case = Case.query.get_or_404(case_id)
    questions = json.loads(case.generated_questions) if case.generated_questions else []
    answers = json.loads(case.qa_answers) if case.qa_answers else {}
    return render_template("litigation/qa/session.html", case=case, questions=questions, answers=answers)


@qa_bp.route("/<int:case_id>/qa/start", methods=["POST"])
@login_required
def start_qa(case_id):
    case = Case.query.get_or_404(case_id)
    notice = case.notice

    from litigation.services.ai_service import generate_questions
    import json as _json

    legal_issues = _json.loads(case.legal_issues) if case.legal_issues else []
    demands = _json.loads(case.demands) if case.demands else []
    existing_answers = _json.loads(case.qa_answers) if case.qa_answers else {}

    questions = generate_questions(
        notice_text=notice.extracted_text or "",
        legal_issues=legal_issues,
        demands=demands,
        existing_answers=existing_answers,
    )

    case.generated_questions = _json.dumps(questions)
    if not case.qa_answers:
        case.qa_answers = "{}"
    case.status = "in_qa"
    db.session.commit()

    return jsonify({"questions": questions, "total": len(questions)})


@qa_bp.route("/<int:case_id>/qa/answer", methods=["POST"])
@login_required
def answer_question(case_id):
    case = Case.query.get_or_404(case_id)
    data = request.get_json()
    question_id = data.get("question_id")
    answer = data.get("answer", "")

    answers = json.loads(case.qa_answers) if case.qa_answers else {}
    answers[question_id] = {"answer": answer, "skipped": False, "custom": False}
    case.qa_answers = json.dumps(answers)
    db.session.commit()

    return jsonify({"saved": True})


@qa_bp.route("/<int:case_id>/qa/skip", methods=["POST"])
@login_required
def skip_question(case_id):
    case = Case.query.get_or_404(case_id)
    data = request.get_json()
    question_id = data.get("question_id")

    answers = json.loads(case.qa_answers) if case.qa_answers else {}
    answers[question_id] = {"answer": "", "skipped": True, "custom": False}
    case.qa_answers = json.dumps(answers)
    db.session.commit()

    return jsonify({"saved": True})


@qa_bp.route("/<int:case_id>/qa/custom", methods=["POST"])
@login_required
def custom_answer(case_id):
    case = Case.query.get_or_404(case_id)
    data = request.get_json()
    question_id = data.get("question_id")
    custom_text = data.get("custom_answer", "")

    answers = json.loads(case.qa_answers) if case.qa_answers else {}
    answers[question_id] = {"answer": custom_text, "skipped": False, "custom": True}
    case.qa_answers = json.dumps(answers)
    db.session.commit()

    return jsonify({"saved": True})


@qa_bp.route("/<int:case_id>/qa/save-facts", methods=["POST"])
@login_required
def save_facts(case_id):
    """Save practitioner's Facts & Submissions note."""
    case = Case.query.get_or_404(case_id)
    data = request.get_json() or {}
    case.facts_and_submissions = data.get("facts", "").strip()
    db.session.commit()
    return jsonify({"saved": True})


@qa_bp.route("/<int:case_id>/qa/complete", methods=["POST"])
@login_required
def complete_qa(case_id):
    case = Case.query.get_or_404(case_id)
    # Save facts submitted via form
    facts = request.form.get("facts_and_submissions", "").strip()
    if facts:
        case.facts_and_submissions = facts
    case.status = "ready"

    # Auto-build all 4 draft prompts
    from litigation.services.ai_service import build_draft_prompt
    notice = case.notice
    client = case.client
    for doc_type in ["response", "grounds", "facts", "detailed"]:
        try:
            prompt = build_draft_prompt(case, notice, client, doc_type)
            setattr(case, f"built_prompt_{doc_type}", prompt)
        except Exception:
            pass

    db.session.commit()
    flash("Q&A complete! All 4 draft prompts have been generated. Copy them to use in any AI tool.", "success")
    return redirect(url_for("lit_documents.view_prompts", case_id=case_id))
