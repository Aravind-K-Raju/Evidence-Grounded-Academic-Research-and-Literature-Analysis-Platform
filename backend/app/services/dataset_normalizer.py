import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Generator, List, Optional, Set, Tuple

TARGET_CATEGORIES: Set[str] = {
    "cs.AI",
    "cs.LG",
    "cs.CV",
    "cs.CL",
    "cs.IR",
    "cs.NE"
}

CATEGORY_QUOTAS: Dict[str, int] = {
    "cs.NE": 50,    # Up to 50 where available
    "cs.IR": 100,   # Up to 100 where available
    "cs.CL": 250,   # Target ~250
    "cs.CV": 250,   # Target ~250
    "cs.AI": 250,   # Target ~250
    "cs.LG": 300,   # Target ~300
}

def stream_arxiv_records(file_path: Path) -> Generator[Tuple[int, Optional[Dict[str, Any]], Optional[str]], None, None]:
    """
    Incrementally stream records from JSONL file line-by-line.
    Yields (line_number, parsed_dict_or_None, error_message_or_None).
    """
    with open(file_path, "r", encoding="utf-8") as f:
        for line_number, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
                yield line_number, record, None
            except Exception as e:
                yield line_number, None, f"JSON decode error at line {line_number}: {str(e)}"

def normalize_text(text: Optional[str]) -> str:
    """Normalize text by trimming and collapsing multiple spaces/newlines to single spaces."""
    if not text:
        return ""
    return " ".join(text.split())

def normalize_doi(doi: Optional[str]) -> Optional[str]:
    """
    Normalize DOI by stripping whitespace and URL prefixes.
    Returns clean canonical DOI or None.
    NEVER uses an arXiv ID as a fallback DOI.
    """
    if not doi or not isinstance(doi, str):
        return None
    cleaned = doi.strip()
    if not cleaned:
        return None
    
    # Remove URL prefixes case-insensitively
    lower = cleaned.lower()
    for prefix in ("https://doi.org/", "http://doi.org/", "https://dx.doi.org/", "http://dx.doi.org/"):
        if lower.startswith(prefix):
            cleaned = cleaned[len(prefix):].strip()
            break
            
    return cleaned if cleaned else None

def normalize_authors(authors: Any) -> str:
    """Normalize authors list to clean comma-separated string."""
    if isinstance(authors, list):
        cleaned_list = []
        for a in authors:
            if isinstance(a, str):
                name = normalize_text(a)
                if name:
                    cleaned_list.append(name)
        return ", ".join(cleaned_list)
    elif isinstance(authors, str):
        return normalize_text(authors)
    return ""

def normalize_categories(categories: Any) -> Tuple[List[str], str]:
    """Normalize categories list into list[str] and comma-separated string."""
    cleaned_list = []
    if isinstance(categories, list):
        for c in categories:
            if isinstance(c, str):
                cat = c.strip()
                if cat and cat not in cleaned_list:
                    cleaned_list.append(cat)
    elif isinstance(categories, str):
        for c in categories.replace(";", ",").split(","):
            cat = c.strip()
            if cat and cat not in cleaned_list:
                cleaned_list.append(cat)
                
    return cleaned_list, ", ".join(cleaned_list)

def extract_publication_year(published_date: Optional[str]) -> Optional[int]:
    """Extract 4-digit publication year from date string."""
    if not published_date or not isinstance(published_date, str):
        return None
    match = re.search(r"\b(19\d\d|20\d\d)\b", published_date.strip())
    if match:
        year = int(match.group(1))
        if 1900 <= year <= 2100:
            return year
    return None

def resolve_paper_url(abs_url: Optional[str], arxiv_base_id: str, arxiv_id: Optional[str]) -> str:
    """Resolve arXiv abstract landing page URL."""
    if abs_url and isinstance(abs_url, str) and abs_url.strip():
        return abs_url.strip()
    ident = arxiv_id if arxiv_id else arxiv_base_id
    return f"https://arxiv.org/abs/{ident}"

def _date_sort_key(pub_date: Optional[str]) -> int:
    """Compute integer sort key for YYYY-MM-DD date."""
    if not pub_date:
        return 0
    digits = re.sub(r"\D", "", pub_date)[:8]
    return int(digits) if digits.isdigit() else 0

def preprocess_arxiv_dataset(
    raw_input_path: Path,
    processed_output_path: Path,
    target_total: int = 1350
) -> Dict[str, Any]:
    """
    Streams raw JSONL dataset, validates, deduplicates by arxivBaseId (retaining highest version),
    filters by target categories, applies deterministic category quota selection, and writes
    the normalized corpus to processed_output_path.
    
    Memory usage is strictly bounded and proportional only to candidate tracking dictionaries.
    """
    raw_record_count = 0
    valid_json_count = 0
    malformed_count = 0
    
    # Track candidate paper per unique arxivBaseId
    candidates_by_base_id: Dict[str, Dict[str, Any]] = {}
    duplicate_row_count = 0
    all_raw_base_ids: Set[str] = set()
    all_seen_dois: Counter = Counter()

    for line_num, record, err in stream_arxiv_records(raw_input_path):
        raw_record_count += 1
        if err or not record:
            malformed_count += 1
            continue
        valid_json_count += 1

        # Extract base ID
        base_id = record.get("arxivBaseId")
        if not base_id or not isinstance(base_id, str) or not base_id.strip():
            # Fallback extract from arxivId
            full_id = record.get("arxivId")
            if full_id and isinstance(full_id, str):
                base_id = full_id.split("v")[0].strip()
            else:
                continue

        base_id = base_id.strip()
        all_raw_base_ids.add(base_id)

        # Track DOI occurrences in raw data
        raw_doi = normalize_doi(record.get("doi"))
        if raw_doi:
            all_seen_dois[raw_doi] += 1

        # Check version
        raw_version = record.get("version", 1)
        try:
            version_int = int(raw_version)
        except (ValueError, TypeError):
            version_int = 1

        # Validate core textual fields
        title = normalize_text(record.get("title"))
        abstract = normalize_text(record.get("abstract"))
        if not title or not abstract:
            continue

        # Extract publication year
        pub_date_str = str(record.get("publishedDate") or record.get("publishedAt") or "").strip()
        pub_year = extract_publication_year(pub_date_str)
        if not pub_year:
            continue

        # Check categories
        cats_list, cats_str = normalize_categories(record.get("categories"))
        if not set(cats_list).intersection(TARGET_CATEGORIES):
            continue

        # Handle journalRef (venue is NULL if missing)
        journal_ref = record.get("journalRef")
        venue = normalize_text(journal_ref) if (journal_ref and isinstance(journal_ref, str)) else None
        if venue == "":
            venue = None

        authors_str = normalize_authors(record.get("authors"))
        paper_url = resolve_paper_url(record.get("absUrl"), base_id, record.get("arxivId"))

        candidate_obj = {
            "source": "arXiv",
            "external_id": base_id,
            "title": title,
            "authors": authors_str,
            "abstract": abstract,
            "publication_year": pub_year,
            "venue": venue,
            "doi": raw_doi,
            "url": paper_url,
            "keywords": cats_str,
            "categories_list": cats_list,
            "published_date": pub_date_str,
            "sort_date_key": _date_sort_key(pub_date_str),
            "version": version_int,
        }

        if base_id in candidates_by_base_id:
            duplicate_row_count += 1
            existing = candidates_by_base_id[base_id]
            # Replace if higher version, or if tie-breaker has more recent date
            if (version_int > existing["version"]) or (
                version_int == existing["version"] and candidate_obj["sort_date_key"] > existing["sort_date_key"]
            ):
                candidates_by_base_id[base_id] = candidate_obj
        else:
            candidates_by_base_id[base_id] = candidate_obj

    total_unique_eligible = len(candidates_by_base_id)

    # -------------------------------------------------------------
    # Deterministic Stratified Selection across Target Categories
    # -------------------------------------------------------------
    selected_by_id: Dict[str, Dict[str, Any]] = {}
    
    # Priority order: scarce categories first to guarantee representation
    priority_order = ["cs.NE", "cs.IR", "cs.CL", "cs.CV", "cs.AI", "cs.LG"]

    for cat in priority_order:
        quota = CATEGORY_QUOTAS.get(cat, 250)
        # Find all eligible candidates containing this category not yet selected
        cat_candidates = [
            cand for cand in candidates_by_base_id.values()
            if cand["external_id"] not in selected_by_id and cat in cand["categories_list"]
        ]
        # Sort deterministically: publishedDate DESC, arxivBaseId ASC
        cat_candidates.sort(
            key=lambda item: (-item["sort_date_key"], item["external_id"])
        )
        # Take up to quota
        picked = cat_candidates[:quota]
        for item in picked:
            selected_by_id[item["external_id"]] = item

    # If below target total, fill deterministically from remaining eligible candidates
    if len(selected_by_id) < target_total:
        remaining_candidates = [
            cand for cand in candidates_by_base_id.values()
            if cand["external_id"] not in selected_by_id
        ]
        remaining_candidates.sort(
            key=lambda item: (-item["sort_date_key"], item["external_id"])
        )
        needed = target_total - len(selected_by_id)
        for item in remaining_candidates[:needed]:
            selected_by_id[item["external_id"]] = item

    # Final deterministic sort for file output: publishedDate DESC, arxivBaseId ASC
    final_corpus = list(selected_by_id.values())
    final_corpus.sort(
        key=lambda item: (-item["sort_date_key"], item["external_id"])
    )

    # Write processed JSONL
    processed_output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(processed_output_path, "w", encoding="utf-8") as out_f:
        for item in final_corpus:
            # Emit clean model schema (omit internal sorting helpers)
            clean_record = {
                "source": item["source"],
                "external_id": item["external_id"],
                "title": item["title"],
                "authors": item["authors"],
                "abstract": item["abstract"],
                "publication_year": item["publication_year"],
                "venue": item["venue"],
                "doi": item["doi"],
                "url": item["url"],
                "keywords": item["keywords"]
            }
            out_f.write(json.dumps(clean_record, ensure_ascii=False) + "\n")

    # Compute final metrics
    final_cat_counts = Counter()
    final_year_counts = Counter()
    final_doi_count = 0
    final_venue_count = 0

    for item in final_corpus:
        for c in item["categories_list"]:
            if c in TARGET_CATEGORIES:
                final_cat_counts[c] += 1
        final_year_counts[item["publication_year"]] += 1
        if item["doi"]:
            final_doi_count += 1
        if item["venue"]:
            final_venue_count += 1

    duplicate_dois_in_raw = sum(1 for c in all_seen_dois.values() if c > 1)

    return {
        "raw_record_count": raw_record_count,
        "valid_json_count": valid_json_count,
        "malformed_count": malformed_count,
        "unique_raw_base_ids": len(all_raw_base_ids),
        "duplicate_raw_rows": duplicate_row_count,
        "total_unique_eligible_papers": total_unique_eligible,
        "final_corpus_size": len(final_corpus),
        "final_category_distribution": dict(final_cat_counts),
        "final_year_distribution": dict(sorted(final_year_counts.items())),
        "final_doi_count": final_doi_count,
        "final_venue_count": final_venue_count,
        "duplicate_dois_in_raw": duplicate_dois_in_raw
    }
