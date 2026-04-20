"""
AI integration for:
1. Notice summarization (with issues and action points)
2. Case analysis (issues, demands, action items)
3. Q&A question generation
4. Draft prompt building (assembles prompts from templates)
5. Legal document generation

Supports two providers (set AI_PROVIDER in .env):
- "gemini"  — Google Gemini (default)
- "claude"  — Anthropic Claude
"""

import json
import logging
from pathlib import Path

from litigation import config

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Provider abstraction
# ---------------------------------------------------------------------------

_claude_client = None
_gemini_model = None


def _get_claude_client():
    global _claude_client
    if _claude_client is None:
        import anthropic
        _claude_client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    return _claude_client


def _get_gemini_model(model_name=None):
    global _gemini_model
    if _gemini_model is None or model_name:
        import google.generativeai as genai
        genai.configure(api_key=config.GEMINI_API_KEY)
        _gemini_model = genai.GenerativeModel(model_name or config.GEMINI_MODEL)
    return _gemini_model


def _call_ai(system_prompt: str, user_content: str, max_tokens: int = 2500) -> str:
    """
    Call the configured AI provider and return the response text.
    Automatically routes to Gemini or Claude based on config.AI_PROVIDER.
    """
    provider = config.AI_PROVIDER

    if provider == "gemini":
        return _call_gemini(system_prompt, user_content, max_tokens)
    elif provider == "claude":
        return _call_claude(system_prompt, user_content, max_tokens)
    else:
        # Default to gemini
        logger.warning("Unknown AI_PROVIDER '%s', falling back to gemini", provider)
        return _call_gemini(system_prompt, user_content, max_tokens)


def _call_gemini(system_prompt: str, user_content: str, max_tokens: int = 2500) -> str:
    """Call Google Gemini API."""
    try:
        import google.generativeai as genai
        genai.configure(api_key=config.GEMINI_API_KEY)

        # Create a fresh model each time to avoid stale cached models
        model = genai.GenerativeModel(
            config.GEMINI_MODEL,
            safety_settings={
                "HARM_CATEGORY_HARASSMENT": "BLOCK_NONE",
                "HARM_CATEGORY_HATE_SPEECH": "BLOCK_NONE",
                "HARM_CATEGORY_SEXUALLY_EXPLICIT": "BLOCK_NONE",
                "HARM_CATEGORY_DANGEROUS_CONTENT": "BLOCK_NONE",
            },
        )

        full_prompt = f"{system_prompt}\n\n{user_content}"
        response = model.generate_content(
            full_prompt,
            generation_config={
                "max_output_tokens": max_tokens,
                "temperature": 0.3,
            },
        )

        # Handle cases where response.text might fail
        try:
            return response.text.strip()
        except ValueError:
            # Safety filter or no valid parts — try extracting from candidates
            if response.candidates:
                for candidate in response.candidates:
                    if candidate.content and candidate.content.parts:
                        return candidate.content.parts[0].text.strip()
            logger.warning("Gemini returned no usable text, finish_reason: %s",
                          response.candidates[0].finish_reason if response.candidates else "unknown")
            raise

    except Exception as e:
        logger.exception("Gemini API call failed: %s", e)
        # Fallback to Claude if available
        if config.ANTHROPIC_API_KEY and config.ANTHROPIC_API_KEY != "your_anthropic_api_key_here":
            logger.info("Falling back to Claude API...")
            return _call_claude(system_prompt, user_content, max_tokens)
        raise


def _call_claude(system_prompt: str, user_content: str, max_tokens: int = 2500) -> str:
    """Call Anthropic Claude API."""
    try:
        client = _get_claude_client()
        response = client.messages.create(
            model=config.CLAUDE_MODEL,
            max_tokens=max_tokens,
            system=system_prompt,
            messages=[{"role": "user", "content": user_content}],
        )
        return response.content[0].text.strip()
    except Exception as e:
        logger.exception("Claude API call failed: %s", e)
        # Fallback to Gemini if available
        if config.GEMINI_API_KEY:
            logger.info("Falling back to Gemini API...")
            return _call_gemini(system_prompt, user_content, max_tokens)
        raise


# ---------------------------------------------------------------------------
# Prompt loaders
# ---------------------------------------------------------------------------

def _load_prompt(filename: str) -> str:
    path = config.PROMPTS_DIR / filename
    if path.exists():
        return path.read_text(encoding="utf-8")
    return ""


def _load_draft_prompt_template(filename: str) -> str:
    path = config.VIDUR_PROMPTS_DIR / filename
    if path.exists():
        return path.read_text(encoding="utf-8")
    return ""


# ---------------------------------------------------------------------------
# 1. Summarize Notice (Enhanced with Issues & Action Points)
# ---------------------------------------------------------------------------

ENHANCED_SUMMARY_PROMPT = """\
You are an expert Indian Chartered Accountant and Senior Income Tax Advocate with 25+ years of litigation experience before ITAT, High Courts, and the Supreme Court of India.

Analyse the following income tax notice / order and produce a comprehensive professional analysis in EXACTLY this format. Use the exact section headings shown below (with ## markers). Be thorough, precise, and practical.

## 1. Basic Details
- **Assessee Name:** [Full name as in the notice]
- **PAN:** [PAN number]
- **Assessment Year:** [AY]
- **Status:** [Individual / HUF / Firm / Company / Trust / AOP / BOI etc.]
- **Address:** [if available]
- **Section Invoked:** [Section number(s) e.g. 143(2), 148, 271(1)(c)]
- **Issuing Authority:** [Name, designation, Ward/Circle/Range/Office]
- **DIN:** [Document Identification Number if present]
- **Date of Notice / Order:** [date]
- **Date of Service:** [if mentioned]
- **Due Date for Response:** [date — mark URGENT if within 15 days]
- **Demand Amount:** [Rs. amount or NIL]

## 2. Jurisdiction & Legal Validity
- **Territorial Jurisdiction:** [Correct / Incorrect / Unclear — explain basis]
- **Pecuniary Jurisdiction:** [Within limits / Exceeded — cite monetary thresholds]
- **Approval / Sanction Required:** [Was PCIT/CIT/JCIT approval obtained as mandated? — e.g., sec 151 for 148, sec 153D for search cases]
- **Limitation Period:** [Is the notice within time limit? Cite dates and applicable section]
- **Service Validity:** [Whether notice was validly served — e-filing portal, RPAD, etc.]
- **Legal Defects:** [Any infirmity in the notice/order itself — invalid DIN, non-standard format, unsigned etc.]

## 3. Nature of Proceedings
- **Type:** [Scrutiny u/s 143(3) / Reassessment u/s 147-148 / Revision u/s 263/264 / Penalty u/s 270A/271 / Appeal Order / Rectification u/s 154 / TDS demand / GST SCN etc.]
- **Trigger / Reason:** [What triggered proceedings — AIR mismatch, third-party information, survey, search, suo-motu, faceless etc.]
- **Background:** [Prior proceedings if mentioned — date of return, scrutiny history, appeal history]
- **Stage:** [Initial notice / Draft Order / Final Assessment Order / CIT(A) / ITAT / HC etc.]
- **Faceless or Physical:** [Faceless Assessment Centre / Jurisdictional AO]

## 4. Issue-wise Analysis
**List EVERY issue, addition, disallowance, query, or observation raised. For EACH issue provide:**

1. **[Issue Title — e.g., "Unexplained Cash Deposits u/s 68"]**
   - **Section Invoked:** [which section of the Income Tax Act, 1961]
   - **Department's Allegation:** [exact allegation as in the notice]
   - **Amount Involved:** [Rs. amount]
   - **Factual Position:** [facts available from the notice / what actually happened]
   - **Legal Position:** [brief legal analysis — governing section, settled law]
   - **Strength of Department's Case:** [Weak / Moderate / Strong — one-line reason]

2. **[Next Issue Title]**
   - **Section Invoked:** [...]
   - **Department's Allegation:** [...]
   - **Amount Involved:** [...]
   - **Factual Position:** [...]
   - **Legal Position:** [...]
   - **Strength of Department's Case:** [Weak / Moderate / Strong]

(Continue for ALL issues — do NOT miss any issue, addition, disallowance, query, or observation mentioned in the notice/order.)

## 5. Principles of Natural Justice
- **Opportunity of Being Heard:** [Provided / Not provided — details of hearings scheduled]
- **Show Cause Notice:** [Issued / Not issued before adverse order was passed]
- **Prior Submissions Considered:** [Were the assessee's earlier replies/submissions considered and dealt with?]
- **Violation Identified:** [Any specific denial of natural justice — cite Maneka Gandhi, Swadeshi Cotton Mills principles if applicable]

## 6. Procedural Defects
- **Non-Speaking Order:** [Yes / No — if yes, explain what reasoning is missing]
- **Ignored Submissions:** [Were earlier submissions brushed aside without reason?]
- **Mechanical Approval:** [Was PCIT/CIT/JCIT approval a rubber stamp or reasoned?]
- **Faceless Procedure Violations:** [If faceless — was the scheme followed properly?]
- **Other Defects:** [Any other procedural irregularity — wrong section cited, incomplete questionnaire etc.]

## 7. Tax & Penalty Exposure
- **Tax Demand (Base):** [Rs. amount as per notice]
- **Interest u/s 234A:** [if applicable]
- **Interest u/s 234B:** [if applicable]
- **Interest u/s 234C:** [if applicable]
- **Penalty u/s 270A (Under-reporting):** [50% of tax on under-reported income]
- **Penalty u/s 270A (Misreporting):** [200% of tax on misreported income — if applicable]
- **Penalty u/s 271D/271E:** [cash transaction penalties if applicable]
- **Prosecution Risk u/s 276C/276CC:** [Yes / No / Possible — explain]
- **Total Estimated Exposure:** [Rs. — tax + interest + maximum penalty]

## 8. Risk Assessment
**Overall Risk Level:** [🔴 HIGH / 🟡 MODERATE / 🟢 LOW]

- **Risk on Issue 1 ([Issue Title]):** [High / Moderate / Low — brief reason]
- **Risk on Issue 2 ([Issue Title]):** [High / Moderate / Low — brief reason]
- **Risk on Issue 3 ([Issue Title]):** [High / Moderate / Low — brief reason]
- **Overall Assessment:** [2-3 lines — strength of department's case vs. assessee's defensibility]
- **Grounds Available:** [Jurisdictional / Factual / Legal — which is the strongest defence?]

## 9. Strategy & Next Steps
- **Recommended Action:** [File Reply / File Appeal before CIT(A) / File Rectification u/s 154 / File Writ Petition / File Stay Application / etc.]
- **Priority Actions (next 7 days):**
  1. [Immediate step 1]
  2. [Immediate step 2]
  3. [Immediate step 3]
- **Key Arguments to Raise:**
  1. [Strongest argument — jurisdictional / procedural defect if any]
  2. [Legal argument — citing relevant provision]
  3. [Factual argument — with documents]
  4. [Alternative argument]
- **Relevant Case Law to Cite:**
  - [Case name (Court, Year) — one-line relevance]
  - [Case name (Court, Year) — one-line relevance]
  - [Case name (Court, Year) — one-line relevance]
- **Chances of Success:** [High / Moderate / Low — with brief reasoning]
- **Alternative Options:** [Vivad Se Vishwas / Settlement Commission / Mediation — if applicable]
- **Documents to Gather:** [List top 5-8 documents needed immediately]

## 10. Deadlines & Critical Dates
- **Response / Reply Due:** [date] — [X days remaining — URGENT / NORMAL]
- **CIT(A) Appeal Limitation:** [last date if final order exists — 30 days from receipt]
- **ITAT Appeal Limitation:** [if applicable — 60 days from CIT(A) order]
- **Stay Application Deadline:** [if demand is raised — file before due date]
- **Other Critical Dates:** [any other deadlines from the notice]

## 11. Drafting Support — Reply / Appeal Skeleton
**Brief grounds / skeleton for the reply or appeal:**

**Without Prejudice — Preliminary Grounds (Jurisdictional / Procedural):**
1. [Ground 1 — e.g., "The notice u/s 148 is without jurisdiction as the mandatory approval of PCIT u/s 151 was not obtained in the prescribed manner."]
2. [Ground 2 — e.g., "The notice is barred by limitation as it was issued beyond the period prescribed u/s 149 of the Act."]

**On Merits:**
3. [Ground 3 — e.g., "The addition of Rs.__ u/s 68 is contrary to the provisions of law as the assessee has duly explained the source of cash deposits with cogent evidence."]
4. [Ground 4 — on facts with documents]
5. [Ground 5 — citing relevant ITAT/HC/SC decision]
6. [Ground 6 — alternative / without prejudice argument]

**On Penalty (if applicable):**
7. [Ground 7 — e.g., "Penalty u/s 270A is not leviable as the non-disclosure, if any, was not intentional and there is a bona fide explanation."]

Write in clear, professional language suitable for direct use by a Chartered Accountant or Advocate handling the matter before income tax authorities or appellate forums.

CRITICAL: You MUST complete ALL 11 sections without exception. Section 4 (Issue-wise Analysis) and Section 9 (Strategy) are the most important. If the notice text is limited, use the available information to provide your best professional analysis. Do NOT leave any section blank — write "Not applicable" or "Not mentioned in the notice" where information is genuinely unavailable."""


def summarize_notice(extracted_text: str, notice) -> str:
    """Summarize a notice — produces structured output with assessee details, officer details,
    dates, nature of notice, issues, action points, and required documents."""
    system_prompt = _load_prompt("summarize.txt") or ENHANCED_SUMMARY_PROMPT

    truncated_text = extracted_text[:15000] if len(extracted_text) > 15000 else extracted_text

    # Build context from notice metadata
    meta_lines = []
    if notice.section:
        meta_lines.append(f"Section: {notice.section}")
    if notice.assessment_year:
        meta_lines.append(f"Assessment Year: {notice.assessment_year}")
    if notice.demand_amount:
        meta_lines.append(f"Demand Amount: Rs. {notice.demand_amount:,.0f}")
    if notice.issued_date:
        meta_lines.append(f"Issue Date: {notice.issued_date}")
    if notice.due_date:
        meta_lines.append(f"Due Date: {notice.due_date}")
    if notice.notice_type:
        meta_lines.append(f"Type: {notice.notice_type}")
    meta_context = "\n".join(meta_lines)

    user_msg = (
        f"Please analyse and summarize this income tax notice/order thoroughly.\n\n"
        f"NOTICE METADATA (from user input):\n{meta_context}\n\n"
        f"FULL TEXT OF THE NOTICE/ORDER:\n{truncated_text}"
    )

    return _call_ai(system_prompt, user_msg, max_tokens=8000)


# ---------------------------------------------------------------------------
# 2. Analyze Case
# ---------------------------------------------------------------------------

def analyze_case(notice_text: str, summary: str) -> dict:
    """
    Analyze notice and return structured JSON with nature_of_proceedings,
    rich legal_issues (with section, allegation, factual/legal position, strength),
    demands, action_items, and document_references.
    """
    system_prompt = _load_prompt("analyze.txt") or (
        "You are an expert Indian income tax litigator with 25+ years of experience.\n\n"
        "Analyse the income tax notice/order below and return a single valid JSON object "
        "with EXACTLY these keys:\n\n"
        "1. \"nature_of_proceedings\": object with keys:\n"
        "   - \"type\": string — e.g. 'Scrutiny u/s 143(3)', 'Reassessment u/s 147/148', "
        "'Penalty u/s 270A', 'Rectification u/s 154', etc.\n"
        "   - \"trigger\": string — what caused these proceedings (AIR mismatch, third-party info, "
        "survey, search, return defects, etc.)\n"
        "   - \"background\": string — brief history (prior return, scrutiny, appeals if mentioned)\n"
        "   - \"stage\": string — 'Initial Notice', 'Draft Assessment Order', 'Final Order', "
        "'CIT(A)', 'ITAT', etc.\n"
        "   - \"faceless\": string — 'Faceless Assessment Centre' or 'Jurisdictional AO'\n\n"
        "2. \"legal_issues\": list of objects, ONE per distinct issue/addition/disallowance. "
        "Each object must have:\n"
        "   - \"title\": string — concise issue name, e.g. 'Unexplained Cash Deposits u/s 68'\n"
        "   - \"section\": string — section(s) of the Income Tax Act invoked\n"
        "   - \"allegation\": string — the department's exact allegation or observation\n"
        "   - \"factual_position\": string — facts from the notice about what actually happened\n"
        "   - \"legal_position\": string — governing law, settled position, relevant case law\n"
        "   - \"strength\": string — EXACTLY one of: 'Weak', 'Moderate', or 'Strong' "
        "(department's case strength)\n"
        "   - \"amount\": string — Rs. amount if mentioned, else 'Not specified'\n\n"
        "3. \"demands\": list of objects {\"section\": str, \"amount_inr\": str, \"description\": str}\n\n"
        "4. \"action_items\": list of strings — what must be done, in priority order\n\n"
        "5. \"document_references\": list of strings — documents to gather\n\n"
        "CRITICAL: Return ONLY valid JSON. No markdown, no explanation, no code fences. "
        "Every legal_issue must include all 7 keys. Do NOT miss any issue raised in the notice."
    )

    truncated_text = notice_text[:12000] if len(notice_text) > 12000 else notice_text
    user_content = f"NOTICE TEXT:\n{truncated_text}\n\nAI SUMMARY:\n{summary[:3000] if summary else ''}"

    raw = _call_ai(system_prompt, user_content, max_tokens=5000)

    parsed = _extract_json(raw)
    if parsed:
        # Normalise: ensure legal_issues are dicts
        issues = parsed.get("legal_issues", [])
        normalised = []
        for iss in issues:
            if isinstance(iss, str):
                normalised.append({
                    "title": iss,
                    "section": "—",
                    "allegation": iss,
                    "factual_position": "—",
                    "legal_position": "—",
                    "strength": "Moderate",
                    "amount": "Not specified",
                })
            elif isinstance(iss, dict):
                normalised.append(iss)
        parsed["legal_issues"] = normalised
        return parsed

    logger.warning("Failed to parse analysis JSON, raw: %s", raw[:300])
    return {
        "nature_of_proceedings": {},
        "legal_issues": [],
        "demands": [],
        "action_items": [],
        "document_references": [],
    }


def _extract_json(text: str) -> dict | None:
    """Robustly extract a JSON object from AI response text."""
    import re

    # Strip markdown code fences
    text = text.strip()
    fence_match = re.search(r"```(?:json)?\s*\n?(.*?)```", text, re.DOTALL)
    if fence_match:
        text = fence_match.group(1).strip()

    # Try direct parse
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # Find the first { ... } block
    brace_start = text.find("{")
    if brace_start >= 0:
        depth = 0
        for i in range(brace_start, len(text)):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(text[brace_start : i + 1])
                    except json.JSONDecodeError:
                        break

    return None


# ---------------------------------------------------------------------------
# 3. Generate Q&A Questions
# ---------------------------------------------------------------------------

def generate_questions(notice_text: str, legal_issues: list, demands: list, existing_answers: dict) -> list:
    """
    Generate targeted Q&A questions for gathering facts needed for legal drafting.
    Returns a list of question dicts.
    """
    system_prompt = _load_prompt("generate_questions.txt") or (
        "You are an Indian income tax litigator preparing questions for a client to gather facts "
        "needed to draft a response to an income tax notice or appeal. "
        "Generate 10-15 targeted questions specific to the issues identified. "
        "Return a JSON array of question objects with keys: "
        "id (uuid string), text (the question), purpose (why this is needed), "
        "required (true/false), question_type (text|amount|date|yes_no|document_list). "
        "Return ONLY valid JSON array."
    )

    issues_text = "\n".join(f"- {i}" for i in legal_issues[:10])
    demands_text = "\n".join(f"- Section {d.get('section','')}: Rs.{d.get('amount_inr','')}" for d in demands[:5])

    user_content = (
        f"LEGAL ISSUES IDENTIFIED:\n{issues_text}\n\n"
        f"DEMANDS:\n{demands_text}\n\n"
        f"NOTICE EXCERPT:\n{notice_text[:4000]}"
    )

    raw = _call_ai(system_prompt, user_content, max_tokens=3000)

    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    try:
        questions = json.loads(raw)
        # Ensure all have id
        import uuid
        for q in questions:
            if "id" not in q:
                q["id"] = str(uuid.uuid4())
        return questions
    except json.JSONDecodeError:
        logger.warning("Failed to parse questions JSON")
        return []


# ---------------------------------------------------------------------------
# 4. Build Draft Prompt (fills template with case data)
# ---------------------------------------------------------------------------

DOC_TYPE_TEMPLATE_MAP = {
    "response": "response_to_notice.txt",
    "grounds": "grounds_of_appeal.txt",
    "facts": "statement_of_facts.txt",
    "detailed": "detailed_submission.txt",
}


def build_draft_prompt(case, notice, client, doc_type: str) -> str:
    """
    Assemble the draft prompt by filling the template with case/notice/client data.
    Returns the complete prompt string ready for AI.
    """
    template_file = DOC_TYPE_TEMPLATE_MAP.get(doc_type)
    if not template_file:
        raise ValueError(f"Unknown doc_type: {doc_type}")

    template = _load_draft_prompt_template(template_file)
    if not template:
        raise FileNotFoundError(f"Prompt template not found: {template_file}")

    # Build Q&A answers text
    qa_answers_text = _format_qa_answers(case)

    # Build legal issues text
    issues = json.loads(case.legal_issues) if case.legal_issues else []
    demands = json.loads(case.demands) if case.demands else []
    doc_refs = json.loads(case.doc_references) if case.doc_references else []

    issues_text = "\n".join(f"{i+1}. {issue}" for i, issue in enumerate(issues))
    demands_text = "\n".join(
        f"- Section {d.get('section','--')}: Rs.{d.get('amount_inr','--')} -- {d.get('description','')}"
        for d in demands
    )
    doc_list_text = "\n".join(f"- {doc}" for doc in doc_refs)

    # Facts & Submissions from practitioner
    facts_text = (case.facts_and_submissions or "").strip()

    # Additional uploaded documents
    additional_docs_text = ""
    try:
        from litigation.models import CaseAdditionalDoc
        add_docs = CaseAdditionalDoc.query.filter_by(case_id=case.id).all()
        if add_docs:
            parts = []
            for d in add_docs:
                if d.extracted_text:
                    parts.append(f"--- {d.original_filename} ---\n{d.extracted_text[:3000]}")
            if parts:
                additional_docs_text = "\n\n".join(parts)
    except Exception:
        pass

    if additional_docs_text:
        facts_text = facts_text + "\n\n=== ADDITIONAL DOCUMENTS PROVIDED ===\n" + additional_docs_text

    # Case law references downloaded from IndianKanoon
    case_law_text = ""
    try:
        from litigation.models.case import CaseReference
        case_refs = CaseReference.query.filter_by(case_id=case.id).all()
        if case_refs:
            ref_parts = []
            for ref in case_refs:
                ref_entry = f"- {ref.citation}"
                # Read a brief excerpt from the downloaded HTML if available
                if ref.file_path:
                    try:
                        from pathlib import Path
                        import re as _re
                        import html as _html
                        fpath = Path(ref.file_path)
                        if fpath.exists():
                            raw = fpath.read_text(encoding="utf-8", errors="ignore")
                            # Strip HTML tags to get plain text
                            txt = _re.sub(r'<script[^>]*>.*?</script>', '', raw, flags=_re.DOTALL | _re.I)
                            txt = _re.sub(r'<style[^>]*>.*?</style>', '', txt, flags=_re.DOTALL | _re.I)
                            txt = _re.sub(r'<[^>]+>', ' ', txt)
                            txt = _html.unescape(txt)
                            txt = ' '.join(txt.split())
                            # Include first 1500 chars as context
                            if len(txt) > 100:
                                ref_entry += f"\n  Excerpt: {txt[:1500]}"
                    except Exception:
                        pass
                ref_parts.append(ref_entry)
            case_law_text = "\n\n".join(ref_parts)
    except Exception:
        pass

    # Fill placeholders
    replacements = {
        "[CLIENT_NAME]": client.name,
        "[PAN]": client.pan,
        "[ASSESSMENT_YEAR]": notice.assessment_year,
        "[ADDRESS]": "",
        "[NOTICE_NUMBER]": notice.notice_number or "--",
        "[SECTION]": notice.section or "--",
        "[NOTICE_DATE]": str(notice.issued_date) if notice.issued_date else "--",
        "[DUE_DATE]": str(notice.due_date) if notice.due_date else "--",
        "[DEMAND_AMOUNT]": f"{notice.demand_amount:.0f}" if notice.demand_amount else "NIL",
        "[NOTICE_SUMMARY]": (notice.summary or notice.extracted_text or "")[:3000],
        "[LEGAL_ISSUES]": issues_text,
        "[QA_ANSWERS]": qa_answers_text,
        "[FACTS_AND_SUBMISSIONS]": facts_text if facts_text else "(None provided)",
        "[DOCUMENT_LIST]": doc_list_text,
        "[ORDER_TYPE]": notice.notice_type or "Assessment Order",
        "[ORDER_DATE]": str(notice.issued_date) if notice.issued_date else "--",
        "[AUTHORITY]": "Assessing Officer",
        "[RETURN_FILED_DATE]": "--",
        "[RETURNED_INCOME]": "--",
        "[ASSESSED_INCOME]": "--",
        "[CASE_LAW_REFERENCES]": case_law_text if case_law_text else "(No case law references available)",
    }

    prompt = template
    for placeholder, value in replacements.items():
        prompt = prompt.replace(placeholder, str(value))

    # Append case law references at the end of the prompt if they exist
    # and the template didn't already have a [CASE_LAW_REFERENCES] placeholder
    if case_law_text and "[CASE_LAW_REFERENCES]" not in template:
        prompt += (
            "\n\n═══════════════════════════════════════════════\n"
            "CASE LAW REFERENCES (downloaded from IndianKanoon — USE THESE in your draft)\n"
            "═══════════════════════════════════════════════\n"
            "The following case laws have been identified as relevant to this case. "
            "You MUST cite these decisions in your legal arguments where applicable:\n\n"
            + case_law_text
        )

    return prompt


# ---------------------------------------------------------------------------
# 5. Generate Legal Document via AI
# ---------------------------------------------------------------------------

def generate_legal_document(prompt: str) -> str:
    """
    Send the assembled draft prompt to AI and return the full legal document text.
    """
    system_prompt = (
        "You are an expert Indian income tax advocate and legal draftsman with 25+ years of experience. "
        "Draft the requested legal document with meticulous attention to detail, proper legal formatting, "
        "accurate case law citations, and authoritative language suitable for submission before "
        "Indian income tax authorities or appellate tribunals. "
        "Follow the exact format and structure requested in the prompt. "
        "Cite real and relevant Indian tax case law (ITAT, High Court, Supreme Court decisions). "
        "Use proper Indian legal citation format."
    )

    return _call_ai(system_prompt, prompt, max_tokens=8000)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _format_qa_answers(case) -> str:
    """Format Q&A answers into readable text for the prompt."""
    questions = json.loads(case.generated_questions) if case.generated_questions else []
    answers = json.loads(case.qa_answers) if case.qa_answers else {}

    if not questions:
        return "No additional facts provided."

    lines = []
    for q in questions:
        qid = q.get("id", "")
        answer_data = answers.get(qid, {})
        if answer_data.get("skipped"):
            continue
        answer_text = answer_data.get("answer", "").strip()
        if not answer_text:
            continue
        lines.append(f"Q: {q.get('text', '')}")
        lines.append(f"A: {answer_text}")
        lines.append("")

    return "\n".join(lines) if lines else "No additional facts provided."
