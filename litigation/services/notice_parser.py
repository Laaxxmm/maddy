"""
PDF text extraction pipeline for income tax notices.

Stage 1: pdfplumber (fast, works for text-based PDFs)
Stage 2: PyMuPDF + pytesseract (fallback for scanned/image PDFs)
"""

import logging
import re
from pathlib import Path

from litigation import config

logger = logging.getLogger(__name__)

# Configure Tesseract path (Windows)
try:
    import pytesseract
    pytesseract.pytesseract.tesseract_cmd = config.TESSERACT_CMD
except ImportError:
    pytesseract = None


def extract_text(file_path: str) -> str:
    """
    Extract text from a PDF. Tries pdfplumber first, falls back to OCR.
    Returns the cleaned extracted text.
    """
    path = Path(file_path)
    if not path.exists():
        logger.error("PDF file not found: %s", file_path)
        return ""

    # Stage 1: pdfplumber
    text = _extract_with_pdfplumber(path)
    if _is_sufficient(text):
        logger.info("Text extracted via pdfplumber: %d chars from %s", len(text), path.name)
        return _clean_text(text)

    # Stage 2: OCR fallback
    logger.info("pdfplumber insufficient (%d chars), trying OCR for %s", len(text), path.name)
    text = _extract_with_ocr(path)
    logger.info("OCR extracted %d chars from %s", len(text), path.name)
    return _clean_text(text)


def _extract_with_pdfplumber(path: Path) -> str:
    try:
        import pdfplumber
        pages_text = []
        with pdfplumber.open(str(path)) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text() or ""
                pages_text.append(page_text)
        return "\n\n".join(pages_text)
    except Exception as e:
        logger.warning("pdfplumber failed for %s: %s", path.name, e)
        return ""


def _extract_with_ocr(path: Path) -> str:
    if pytesseract is None:
        logger.warning("pytesseract not installed. OCR unavailable.")
        return ""
    try:
        import fitz  # PyMuPDF
        from PIL import Image
        import io

        pages_text = []
        doc = fitz.open(str(path))
        for page_num in range(len(doc)):
            page = doc[page_num]
            # Render at 2x DPI for better OCR quality
            mat = fitz.Matrix(2.0, 2.0)
            pix = page.get_pixmap(matrix=mat)
            img_bytes = pix.tobytes("png")

            img = Image.open(io.BytesIO(img_bytes))
            img = _preprocess_for_ocr(img)

            text = pytesseract.image_to_string(img, lang="eng", config="--psm 6")
            pages_text.append(text)

        doc.close()
        return "\n\n".join(pages_text)
    except Exception as e:
        logger.exception("OCR extraction failed for %s: %s", path.name, e)
        return ""


def _preprocess_for_ocr(img):
    """Basic image preprocessing to improve OCR accuracy."""
    try:
        import cv2
        import numpy as np
        from PIL import Image

        # Convert PIL to OpenCV
        cv_img = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
        gray = cv2.cvtColor(cv_img, cv2.COLOR_BGR2GRAY)
        # Increase contrast
        _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        return Image.fromarray(thresh)
    except Exception:
        return img  # Return unprocessed if OpenCV unavailable


def _is_sufficient(text: str, min_chars_per_page: int = 100) -> bool:
    """Heuristic: if average chars per page > threshold, text extraction was successful."""
    if not text.strip():
        return False
    pages = text.split("\n\n")
    avg = len(text) / max(len(pages), 1)
    return avg >= min_chars_per_page


def _clean_text(text: str) -> str:
    """Remove noise from extracted text."""
    if not text:
        return ""
    # Normalize line endings
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # Remove excessive blank lines (more than 2 consecutive)
    text = re.sub(r"\n{3,}", "\n\n", text)
    # Remove page numbers standing alone on a line
    text = re.sub(r"^\s*\d+\s*$", "", text, flags=re.MULTILINE)
    # Normalize whitespace within lines
    lines = [re.sub(r" {3,}", "  ", line) for line in text.split("\n")]
    return "\n".join(lines).strip()
