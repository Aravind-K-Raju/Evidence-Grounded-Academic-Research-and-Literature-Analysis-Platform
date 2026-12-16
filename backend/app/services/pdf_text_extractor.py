from dataclasses import dataclass, field
import re
import statistics
import time
from pathlib import Path
from typing import List, Optional

import pymupdf

from app.core.config import (
    MAX_LLM_INPUT_CHARS,
    MAX_PDF_EXTRACT_SECONDS,
    MAX_PDF_FILE_SIZE_BYTES,
    MAX_PDF_PAGE_COUNT,
    MIN_PDF_TEXT_CHARS,
)
from app.services.federated_deduplication import (
    PdfSourceIdentity,
    extract_arxiv_id,
    normalize_doi,
    normalize_title,
)


class PdfValidationError(Exception):
    """Base structured exception for temporary PDF search validation/extraction errors."""

    def __init__(self, message: str, status_code: int = 422):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class PdfTooLargeError(PdfValidationError):
    def __init__(self, message: str):
        super().__init__(message, status_code=413)


class PdfInvalidFileError(PdfValidationError):
    def __init__(self, message: str):
        super().__init__(message, status_code=400)


class PdfEncryptedError(PdfValidationError):
    def __init__(self, message: str):
        super().__init__(message, status_code=422)


class PdfScannedError(PdfValidationError):
    def __init__(self, message: str):
        super().__init__(message, status_code=422)


@dataclass
class PdfExtractionResult:
    """Short-lived in-memory extraction output discarded once the request finishes."""

    sanitized_filename: str
    page_count: int
    usable_pages: int
    total_chars: int
    focused_excerpt: str
    source_identity: Optional[PdfSourceIdentity] = field(default=None)


_GENERIC_METADATA_TITLES = {
    "untitled",
    "document",
    "paper",
    "manuscript",
    "article",
    "main",
    "draft",
    "preprint",
}

_HEADER_NOISE_RE = re.compile(
    r"^(?:www\b|open\b|https?://|\S+@\S+|arxiv\s*:|doi\s*:|vol\.?\s*\d+|"
    r"published\b|accepted\b|preprint\b|proceedings\b|copyright\b|article\b|"
    r"research\b|nature\.com|scientific reports\b|page\s+\d+)",
    re.IGNORECASE,
)

_DOI_URL_OR_LABEL_RE = re.compile(
    r"(?:https?://(?:dx\.)?doi\.org/|\bdoi\s*[:=]\s*)(10\.\d{4,9}/[^\s\]\)>,;\"']+)",
    re.IGNORECASE,
)

_ARXIV_FRONT_RE = re.compile(
    r"(?:arXiv\s*[:/]\s*|arxiv\.org/(?:abs|pdf)/)([a-z\-]+/\d+|\d{4}\.\d{4,5})(?:v\d+)?",
    re.IGNORECASE,
)


def _is_valid_title_candidate(text: Optional[str]) -> bool:
    """Ensure a title candidate is genuinely title-like and not a filename or header tag."""
    if not text or not isinstance(text, str):
        return False
    cleaned = " ".join(text.split()).strip()
    if len(cleaned) < 15 or len(cleaned) > 350:
        return False
    lower = cleaned.lower()
    if lower in _GENERIC_METADATA_TITLES:
        return False
    if lower.endswith((".pdf", ".doc", ".docx", ".tex", ".dvi", ".txt")):
        return False
    if lower.startswith(("microsoft word", "untitled", "arxiv:", "http://", "https://")):
        return False
    if _HEADER_NOISE_RE.match(cleaned):
        return False
    norm = normalize_title(cleaned)
    return len(norm) >= 15 and len(norm.split()) >= 3


def _extract_front_matter_doi(front_text: str, metadata: dict) -> Optional[str]:
    """Extract normalized DOI from PDF metadata or opening-page front matter (never references)."""
    for meta_key in ("doi", "subject", "keywords"):
        val = metadata.get(meta_key)
        if isinstance(val, str) and val.strip():
            m = _DOI_URL_OR_LABEL_RE.search(val)
            if m:
                norm = normalize_doi(m.group(1).rstrip(".,;:)"))
                if norm:
                    return norm
            direct = normalize_doi(val)
            if direct:
                return direct

    match = _DOI_URL_OR_LABEL_RE.search(front_text)
    if match:
        return normalize_doi(match.group(1).rstrip(".,;:)"))
    return None


def _extract_front_matter_arxiv_id(front_text: str, metadata: dict, doi: Optional[str]) -> Optional[str]:
    """Extract canonical arXiv ID from DOI, metadata, or opening-page front matter."""
    if doi:
        from_doi = extract_arxiv_id(doi)
        if from_doi:
            return from_doi
    for meta_key in ("subject", "keywords", "title"):
        val = metadata.get(meta_key)
        if isinstance(val, str) and val.strip():
            m = _ARXIV_FRONT_RE.search(val)
            if m:
                return m.group(1).lower()
    match = _ARXIV_FRONT_RE.search(front_text)
    if match:
        return match.group(1).lower()
    return None


def _extract_visual_title_from_first_page(page: pymupdf.Page) -> Optional[str]:
    """Identify largest-font title lines from the opening page when typography distinguishes title from body."""
    try:
        page_dict = page.get_text("dict")
    except Exception:
        return None

    line_entries = []
    font_sizes = []
    for block in page_dict.get("blocks", []):
        if block.get("type", 0) != 0:
            continue
        for line in block.get("lines", []):
            spans = line.get("spans", [])
            text = " ".join("".join(s.get("text", "") for s in spans).split()).strip()
            if not text:
                continue
            sizes = [float(s.get("size", 0.0)) for s in spans if s.get("text", "").strip()]
            if not sizes:
                continue
            line_size = max(sizes)
            font_sizes.append(line_size)
            bbox = line.get("bbox", (0, 0, 0, 0))
            line_entries.append((float(bbox[1]), line_size, text))

    if not line_entries or not font_sizes:
        return None

    median_size = statistics.median(font_sizes)
    candidate_lines = [
        (y, sz, txt)
        for (y, sz, txt) in line_entries
        if not _HEADER_NOISE_RE.match(txt) and len(txt) >= 3
    ]
    if not candidate_lines:
        return None

    max_size = max(sz for _, sz, _ in candidate_lines)
    if max_size < median_size + 1.2:
        # Uniform font size; defer to paragraph-based title extraction
        return None

    title_parts: List[str] = []
    last_y: Optional[float] = None
    for y, sz, txt in sorted(candidate_lines, key=lambda item: item[0]):
        if re.match(r"^(?:abstract|1\.?\s*introduction)\b", txt, re.IGNORECASE):
            break
        if sz >= max_size - 0.8:
            if last_y is not None and (y - last_y) > max_size * 3.0 and title_parts:
                break
            title_parts.append(txt)
            last_y = y
            if len(" ".join(title_parts)) > 350 or len(title_parts) >= 5:
                break
        elif title_parts:
            break

    joined = " ".join(title_parts).strip()
    return joined if _is_valid_title_candidate(joined) else None


def _extract_source_identity(
    doc: pymupdf.Document,
    page_texts: List[str],
) -> Optional[PdfSourceIdentity]:
    """Extract transient in-memory identity signals (DOI, arXiv ID, title) from PDF metadata and opening pages."""
    metadata = getattr(doc, "metadata", None) or {}
    opening_pages = "\n\n".join(page_texts[:2])
    # Restrict front-matter identifier scan strictly before any References section
    ref_split = re.split(r"\n\s*(?:references|bibliography)\b", opening_pages, maxsplit=1, flags=re.IGNORECASE)
    front_text = ref_split[0][:4000]

    doi = _extract_front_matter_doi(front_text, metadata)
    arxiv_id = _extract_front_matter_arxiv_id(front_text, metadata, doi)

    alt_titles: List[str] = []
    visual_title = _extract_visual_title_from_first_page(doc[0]) if len(doc) > 0 else None
    if visual_title:
        alt_titles.append(visual_title)

    meta_title = metadata.get("title")
    if isinstance(meta_title, str):
        meta_title = " ".join(meta_title.split()).strip()
        if _is_valid_title_candidate(meta_title):
            alt_titles.append(meta_title)

    # Opening-paragraph fallback for uniform-font PDFs (skipping header noise lines)
    if page_texts:
        for para in page_texts[0].split("\n\n")[:4]:
            candidate = re.split(
                r"\b(?:abstract|doi|arxiv)\s*[:.\-]?\s*|https?://",
                para,
                maxsplit=1,
                flags=re.IGNORECASE,
            )[0].strip()
            candidate = candidate.split("\n")[0].strip()
            if _is_valid_title_candidate(candidate):
                alt_titles.append(candidate)
                break

    primary_title = alt_titles[0] if alt_titles else None
    remaining_alts = alt_titles[1:] if len(alt_titles) > 1 else []
    identity = PdfSourceIdentity(
        title=primary_title,
        alternative_titles=remaining_alts,
        doi=doi,
        arxiv_id=arxiv_id,
    )
    return identity if identity.has_signals() else None


def sanitize_pdf_filename(filename: Optional[str]) -> str:
    """Return a safe display-only basename without path segments or control chars."""
    if not filename:
        return "uploaded_paper.pdf"
    base = Path(filename.replace("\\", "/")).name
    cleaned = re.sub(r"[\x00-\x1f\x7f]+", "", base).strip()
    return cleaned or "uploaded_paper.pdf"


def validate_pdf_header_and_extension(filename: Optional[str], pdf_bytes: bytes, max_bytes: int = MAX_PDF_FILE_SIZE_BYTES) -> str:
    """Validate extension, non-empty size, file size cap, and %PDF- magic header."""
    safe_name = sanitize_pdf_filename(filename)

    if not safe_name.lower().endswith(".pdf"):
        raise PdfInvalidFileError("Invalid file type. Only .pdf files are supported for PDF-based search.")

    if not pdf_bytes:
        raise PdfInvalidFileError("Uploaded PDF file is empty.")

    if len(pdf_bytes) > max_bytes:
        limit_mb = round(max_bytes / (1024 * 1024), 1)
        raise PdfTooLargeError(f"Uploaded PDF exceeds the maximum allowed size of {limit_mb} MB.")

    # PDF specification places %PDF- signature at the file start (allowing optional BOM/whitespace prefix)
    if not pdf_bytes.lstrip()[:5].startswith(b"%PDF-"):
        raise PdfInvalidFileError("Invalid PDF signature. The uploaded file does not appear to be a valid PDF.")

    return safe_name


def clean_extracted_page_text(raw_text: str) -> str:
    """Clean extraction whitespace and line-break hyphenation while preserving paragraph boundaries."""
    if not raw_text:
        return ""
    text = raw_text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    # Rejoin hyphenated word wraps across line breaks
    text = re.sub(r"([A-Za-z])-\n([A-Za-z])", r"\1\2", text)
    # Normalize blank lines to double newline markers, collapse internal line runs
    paragraphs = re.split(r"\n\s*\n+", text)
    cleaned_paragraphs: List[str] = []
    for para in paragraphs:
        collapsed = " ".join(para.split())
        if collapsed:
            cleaned_paragraphs.append(collapsed)
    return "\n\n".join(cleaned_paragraphs)


def _build_focused_excerpt(page_texts: List[str], max_chars: int = MAX_LLM_INPUT_CHARS) -> str:
    """
    Assemble a bounded excerpt prioritizing opening pages (title, abstract, introduction)
    and trailing conclusion context without forwarding excessive full-document payloads.
    """
    non_empty = [t for t in page_texts if t.strip()]
    if not non_empty:
        return ""

    combined = "\n\n".join(non_empty)
    if len(combined) <= max_chars:
        return combined

    if len(non_empty) == 1:
        return non_empty[0][:max_chars].strip()

    head_budget = int(max_chars * 0.78)
    tail_budget = max_chars - head_budget - 12

    head_parts: List[str] = []
    used_head = 0
    for page_text in non_empty[:-1]:
        if used_head >= head_budget:
            break
        remaining = head_budget - used_head
        slice_text = page_text[:remaining].strip()
        if slice_text:
            head_parts.append(slice_text)
            used_head += len(slice_text) + 2

    tail_text = non_empty[-1][:tail_budget].strip()
    if tail_text and tail_text not in head_parts:
        return "\n\n".join(head_parts) + "\n\n[...]\n\n" + tail_text
    return "\n\n".join(head_parts)


def extract_text_from_pdf_bytes(
    pdf_bytes: bytes,
    filename: Optional[str] = None,
    max_bytes: int = MAX_PDF_FILE_SIZE_BYTES,
    max_pages: int = MAX_PDF_PAGE_COUNT,
    max_seconds: float = MAX_PDF_EXTRACT_SECONDS,
    min_text_chars: int = MIN_PDF_TEXT_CHARS,
    max_excerpt_chars: int = MAX_LLM_INPUT_CHARS,
) -> PdfExtractionResult:
    """
    Validate and extract machine-readable text from PDF bytes purely in memory.
    Never persists files or trusts the original filename on the filesystem.
    """
    safe_name = validate_pdf_header_and_extension(filename, pdf_bytes, max_bytes=max_bytes)
    started = time.monotonic()

    try:
        doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    except Exception:
        raise PdfInvalidFileError("Unable to read the uploaded PDF. The file may be corrupted or malformed.")

    try:
        if getattr(doc, "needs_pass", False) or getattr(doc, "is_encrypted", False):
            raise PdfEncryptedError(
                "This PDF is password-protected or encrypted. Please upload an unlocked machine-readable PDF."
            )

        page_count = len(doc)
        if page_count == 0:
            raise PdfInvalidFileError("Uploaded PDF contains zero pages.")

        if page_count > max_pages:
            raise PdfValidationError(
                f"Uploaded PDF has {page_count} pages, exceeding the temporary search limit of {max_pages} pages.",
                status_code=422,
            )

        page_texts: List[str] = []
        usable_pages = 0
        total_alnum = 0

        for page_index in range(page_count):
            if (time.monotonic() - started) > max_seconds:
                raise PdfValidationError(
                    "PDF text extraction exceeded the processing time limit. Please try a smaller document.",
                    status_code=422,
                )

            try:
                page = doc[page_index]
                raw = page.get_text("text", sort=True)
                cleaned = clean_extracted_page_text(raw)
                alnum_count = sum(1 for ch in cleaned if ch.isalnum())
                if alnum_count >= 40:
                    usable_pages += 1
                total_alnum += alnum_count
                if cleaned:
                    page_texts.append(cleaned)
            except PdfValidationError:
                raise
            except Exception:
                raise PdfInvalidFileError(
                    f"Failed while extracting text from page {page_index + 1}. The PDF structure appears damaged."
                )

        if total_alnum < min_text_chars or usable_pages == 0:
            raise PdfScannedError(
                "This PDF contains insufficient extractable text. Please upload a text-based PDF."
            )

        focused_excerpt = _build_focused_excerpt(page_texts, max_chars=max_excerpt_chars)
        source_identity = _extract_source_identity(doc=doc, page_texts=page_texts)
        return PdfExtractionResult(
            sanitized_filename=safe_name,
            page_count=page_count,
            usable_pages=usable_pages,
            total_chars=len(focused_excerpt),
            focused_excerpt=focused_excerpt,
            source_identity=source_identity,
        )
    finally:
        doc.close()
