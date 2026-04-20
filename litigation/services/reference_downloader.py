"""
Case law reference extraction and download.

After Vidur AI drafts a document, this module:
1. Extracts case law citations from the response text
2. Attempts to download the judgment PDF from IndianKanoon
3. Saves PDFs to the references/ folder for the relevant AY
4. Creates CaseReference records in the database
"""

import logging
import re
import time
from pathlib import Path

import requests

from litigation import config

logger = logging.getLogger(__name__)

# Citation patterns for Indian tax case law
CITATION_PATTERNS = [
    # ITAT: [year] or (year) XX ITD/TTJ/SOT page
    r"[\[\(]\d{4}[\]\)]\s*\d+\s+(?:ITD|TTJ|SOT|ITATB)\s+\d+",
    # High Court / Taxmann: [year] or (year) XX ITR/Taxman/taxmann.com/DTR/CTR page
    r"[\[\(]\d{4}[\]\)]\s*\d+\s+(?:ITR|Taxman|taxmann\.com|DTR|CTR|STC|ELT)\s+\d+",
    # Supreme Court
    r"[\[\(]\d{4}[\]\)]\s*\d+\s+(?:SCC|SCR|AIR)\s+\d+",
    # ITA No. pattern (ITAT appeals): ITA No. 123/City/Year
    r"ITA\s+No\.?\s*\d+/[A-Za-z]+/\d{4}",
    # Case name pattern: "Name vs/v. Name, [year]" or "Name vs Name (year)"
    # Handles M/s., Smt., Ms., Dr., Shri prefixes and markdown underscores
    r"_?(?:M/s\.?\s+|Smt\.?\s+|Ms\.?\s+|Dr\.?\s+|Shri\.?\s+)?[A-Z][A-Za-z\s&\.]+(?:vs?\.?|versus)\s+[A-Z][A-Za-z\s&\.,]+?_?,?\s*[\[\(]\d{4}[\]\)]",
]

COMPILED_PATTERNS = [re.compile(p, re.I) for p in CITATION_PATTERNS]


def download_references(case_id: int, response_text: str):
    """
    Extract citations from Vidur AI response and download PDFs.
    Called from background thread after document generation.
    """
    from app import create_app
    app = create_app()
    with app.app_context():
        _process_references(case_id, response_text)


def _process_references(case_id: int, response_text: str):
    from extensions import db
    from litigation.models import Case
    from litigation.models.case import CaseReference
    from litigation.services.folder_service import get_reference_folder

    case = Case.query.get(case_id)
    if not case:
        return

    client_folder = Path(case.client.folder_path)
    ref_folder = get_reference_folder(client_folder, case.assessment_year)
    ref_folder.mkdir(parents=True, exist_ok=True)

    # Combine text from current response + all previously generated docx files
    combined_text = response_text or ""
    for attr in ("response_docx_path", "grounds_docx_path", "facts_docx_path", "detailed_docx_path"):
        docx_path = getattr(case, attr, None)
        if docx_path and Path(docx_path).exists():
            try:
                from docx import Document as DocxDoc
                doc = DocxDoc(docx_path)
                docx_text = "\n".join(p.text for p in doc.paragraphs)
                combined_text += "\n" + docx_text
            except Exception:
                pass

    citations = _extract_citations(combined_text)
    logger.info("Extracted %d citations from response + generated docs", len(citations))

    existing_citations = {r.citation for r in case.references}

    for citation in citations:
        if citation in existing_citations:
            continue

        file_path, source_url = _download_citation(citation, ref_folder)

        ref = CaseReference(
            case_id=case_id,
            citation=citation,
            file_path=str(file_path) if file_path else None,
            file_name=file_path.name if file_path else None,
            source_url=source_url,
        )
        db.session.add(ref)
        existing_citations.add(citation)

        # Rate limit to avoid hammering IndianKanoon
        time.sleep(2)

    db.session.commit()
    logger.info("Saved %d new references for case %d", len(citations), case_id)


def _extract_citations(text: str) -> list[str]:
    """Extract unique case law citations from text."""
    found = set()
    for pattern in COMPILED_PATTERNS:
        for match in pattern.finditer(text):
            citation = match.group(0).strip()
            # Clean up markdown underscores and leading/trailing punctuation
            citation = citation.strip("_").strip(",").strip()
            if len(citation) > 5:
                found.add(citation)
                logger.info("Citation matched: %s", citation)
    if not found:
        logger.warning("No citations found. Sample text (first 500 chars): %s", text[:500])
    else:
        logger.info("Total unique citations extracted: %d", len(found))
    return sorted(found)


def _download_citation(citation: str, ref_folder: Path) -> tuple[Path | None, str | None]:
    """Try to download a PDF for the citation. Returns (file_path, source_url) or (None, None)."""

    # Try IndianKanoon API if key is available
    from app import create_app
    app = create_app()
    with app.app_context():
        from litigation.models import AppSettings
        settings = AppSettings.get()
        api_key = settings.indiankanoon_api_key

    if api_key:
        result = _download_via_api(citation, api_key, ref_folder)
        if result[0]:
            return result

    # Fallback: IndianKanoon search without API (web scraping)
    return _download_via_search(citation, ref_folder)


def _download_via_api(citation: str, api_key: str, ref_folder: Path) -> tuple[Path | None, str | None]:
    """Download using IndianKanoon API."""
    try:
        search_url = f"https://api.indiankanoon.org/search/?formInput={requests.utils.quote(citation)}&pagenum=0"
        headers = {"Authorization": f"Token {api_key}"}
        resp = requests.get(search_url, headers=headers, timeout=15)
        if resp.status_code != 200:
            return None, None

        data = resp.json()
        docs = data.get("docs", [])
        if not docs:
            return None, None

        # Take the first result
        doc = docs[0]
        doc_id = doc.get("tid") or doc.get("docid")
        if not doc_id:
            return None, None

        doc_url = f"https://api.indiankanoon.org/doc/{doc_id}/"
        doc_resp = requests.get(doc_url, headers=headers, timeout=15)
        if doc_resp.status_code != 200:
            return None, None

        # Save as PDF (API returns HTML; save as .html for now)
        safe_name = re.sub(r'[\\/:*?"<>|]', "_", citation[:80])
        file_path = ref_folder / f"{safe_name}.html"
        file_path.write_text(doc_resp.text, encoding="utf-8")
        source_url = f"https://indiankanoon.org/doc/{doc_id}/"
        logger.info("Downloaded via API: %s", citation)
        return file_path, source_url

    except Exception as e:
        logger.warning("IndianKanoon API download failed for '%s': %s", citation, e)
        return None, None


def _download_via_search(citation: str, ref_folder: Path) -> tuple[Path | None, str | None]:
    """Search IndianKanoon without API and get the first result page."""
    try:
        search_url = f"https://indiankanoon.org/search/?formInput={requests.utils.quote(citation)}"
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        }
        resp = requests.get(search_url, headers=headers, timeout=15)
        if resp.status_code != 200:
            return None, search_url

        # Find first document link
        match = re.search(r'href="(/doc/\d+/)"', resp.text)
        if not match:
            return None, search_url

        doc_path = match.group(1)
        doc_url = f"https://indiankanoon.org{doc_path}"

        doc_resp = requests.get(doc_url, headers=headers, timeout=15)
        if doc_resp.status_code != 200:
            return None, doc_url

        safe_name = re.sub(r'[\\/:*?"<>|]', "_", citation[:80])
        file_path = ref_folder / f"{safe_name}.html"
        file_path.write_text(doc_resp.text, encoding="utf-8")
        logger.info("Downloaded via web: %s -> %s", citation, doc_url)
        return file_path, doc_url

    except Exception as e:
        logger.warning("Web download failed for '%s': %s", citation, e)
        return None, None
