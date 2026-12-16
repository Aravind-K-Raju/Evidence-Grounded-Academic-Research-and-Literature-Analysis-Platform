from dataclasses import dataclass, field
import re
import difflib
from typing import Optional, List, Tuple, Any
from app.schemas.federated import FederatedPaperResult

# Minimum title length to allow fuzzy title matching (prevents short generic titles like "Introduction" matching)
MIN_TITLE_LENGTH_FOR_FUZZY_MATCH = 10
FUZZY_TITLE_SIMILARITY_THRESHOLD = 0.95
MIN_SELF_MATCH_TITLE_CHARS = 15
MIN_SELF_MATCH_TITLE_WORDS = 3

# Known invalid/placeholder DOI strings
INVALID_DOI_VALUES = {"none", "null", "n/a", "na", "undefined", "unknown", ""}


@dataclass
class PdfSourceIdentity:
    """Transient in-memory identity signals for excluding exact uploaded-paper self-matches."""

    title: Optional[str] = None
    alternative_titles: List[str] = field(default_factory=list)
    doi: Optional[str] = None
    arxiv_id: Optional[str] = None

    def all_titles(self) -> List[str]:
        """Return deduplicated candidate titles that meet conservative length constraints."""
        seen = set()
        titles: List[str] = []
        for raw in [self.title, *self.alternative_titles]:
            if not raw or not isinstance(raw, str):
                continue
            norm = normalize_title(raw)
            if (
                len(norm) >= MIN_SELF_MATCH_TITLE_CHARS
                and len(norm.split()) >= MIN_SELF_MATCH_TITLE_WORDS
                and norm not in seen
            ):
                seen.add(norm)
                titles.append(raw.strip())
        return titles

    def has_signals(self) -> bool:
        return bool(
            normalize_doi(self.doi)
            or extract_arxiv_id(self.arxiv_id)
            or self.all_titles()
        )


def normalize_doi(doi: Optional[str]) -> Optional[str]:
    """
    Normalize DOI string by stripping URL prefixes, whitespace, and lowercasing.
    Returns None if DOI is missing, blank, or invalid.
    """
    if not doi or not isinstance(doi, str):
        return None
    clean = doi.strip()
    if not clean or clean.lower() in INVALID_DOI_VALUES:
        return None

    # Remove standard DOI URL resolver prefixes
    clean = re.sub(
        r"^https?://(?:dx\.)?doi\.org/",
        "",
        clean,
        flags=re.IGNORECASE
    ).strip()

    # Normalize case
    clean_lower = clean.lower()

    # Basic structural validation: DOIs must start with '10.' and contain a slash '/'
    if clean_lower.startswith("10.") and "/" in clean_lower and len(clean_lower) > 5:
        return clean_lower

    return None


def extract_arxiv_id(text: Optional[str]) -> Optional[str]:
    """
    Extract canonical base arXiv identifier from various metadata representations:
    - OpenAlex DOI: '10.48550/arXiv.2312.10997' or '10.48550/arxiv.2312.10997v2'
    - Local external ID: '2312.10997', '2312.10997v1', 'arXiv:2312.10997', 'cs/0101001'
    - URL: 'http://arxiv.org/abs/2312.10997'

    Strips version suffixes (e.g. 'v1', 'v2') to ensure version-independent matching.
    Returns None if no unambiguous arXiv ID is identified.
    """
    if not text or not isinstance(text, str):
        return None
    clean = text.strip()
    if not clean:
        return None

    # 1. Match DOI style: 10.48550/arXiv.<id>
    doi_match = re.search(
        r"10\.48550/arxiv\.([a-z\-]+/\d+|\d{4}\.\d{4,5})(?:v\d+)?",
        clean,
        re.IGNORECASE
    )
    if doi_match:
        return doi_match.group(1).lower()

    # 2. Match URL style: arxiv.org/(abs|pdf)/<id>
    url_match = re.search(
        r"arxiv\.org/(?:abs|pdf)/([a-z\-]+/\d+|\d{4}\.\d{4,5})(?:v\d+)?",
        clean,
        re.IGNORECASE
    )
    if url_match:
        return url_match.group(1).lower()

    # 3. Match direct external ID style: '2312.10997', '2312.10997v1', 'arXiv:2312.10997', 'cs/0101001v2'
    direct_match = re.search(
        r"(?:^|[\s:/])(?:arxiv:)?([a-z\-]+/\d+|\d{4}\.\d{4,5})(?:v\d+)?(?:$|[\s/])",
        clean,
        re.IGNORECASE
    )
    if direct_match:
        return direct_match.group(1).lower()

    return None


def normalize_title(title: Optional[str]) -> str:
    """
    Normalize title for comparison: lowercase, remove harmless punctuation, collapse whitespace.
    """
    if not title or not isinstance(title, str):
        return ""
    # Lowercase and strip
    t = title.lower().strip()
    # Replace hyphens and underscores with space
    t = re.sub(r"[\-_]", " ", t)
    # Remove all non-alphanumeric characters except spaces
    t = re.sub(r"[^\w\s]", "", t)
    # Collapse multiple spaces
    t = re.sub(r"\s+", " ", t).strip()
    return t


def are_titles_matching(title1: Optional[str], title2: Optional[str]) -> bool:
    """
    Determine if two titles refer to the exact same paper.
    Requires exact normalized match or high fuzzy similarity (>= 0.95)
    for sufficiently long titles. Avoids merging distinct near-matches.
    """
    norm1 = normalize_title(title1)
    norm2 = normalize_title(title2)

    if not norm1 or not norm2:
        return False

    # Exact match after punctuation/case normalization
    if norm1 == norm2:
        return True

    # If titles are too short, do not use fuzzy matching to avoid false positives
    if len(norm1) < MIN_TITLE_LENGTH_FOR_FUZZY_MATCH or len(norm2) < MIN_TITLE_LENGTH_FOR_FUZZY_MATCH:
        return False

    # Strict length ratio check: if lengths differ by more than 10%, they cannot be >= 0.95 similar
    len_ratio = min(len(norm1), len(norm2)) / max(len(norm1), len(norm2))
    if len_ratio < 0.88:
        return False

    # Compute similarity ratio
    ratio = difflib.SequenceMatcher(None, norm1, norm2).ratio()
    return ratio >= FUZZY_TITLE_SIMILARITY_THRESHOLD


def is_duplicate_pair(p1: FederatedPaperResult, p2: FederatedPaperResult) -> Tuple[bool, str]:
    """
    Check if two federated paper results represent the exact same work.
    Returns (is_duplicate, match_reason).
    """
    # 1. DOI match
    doi1 = normalize_doi(p1.doi)
    doi2 = normalize_doi(p2.doi)
    if doi1 and doi2 and doi1 == doi2:
        return True, f"DOI match ({doi1})"

    # 2. arXiv ID match
    arxiv1 = extract_arxiv_id(p1.doi) or extract_arxiv_id(p1.source_url)
    arxiv2 = extract_arxiv_id(p2.doi) or extract_arxiv_id(p2.source_url)
    if arxiv1 and arxiv2 and arxiv1 == arxiv2:
        return True, f"arXiv ID match ({arxiv1})"

    # Two distinct non-arXiv DOIs identify distinct published works
    if doi1 and doi2 and doi1 != doi2 and not arxiv1 and not arxiv2:
        return False, "Distinct DOIs"

    # 3. OpenAlex ID match
    if p1.openalex_id and p2.openalex_id and p1.openalex_id == p2.openalex_id:
        return True, f"OpenAlex ID match ({p1.openalex_id})"

    # 4. Title match
    if are_titles_matching(p1.title, p2.title):
        # Additional publication year sanity check if both years are present
        if p1.publication_year and p2.publication_year:
            # Allow at most 1 year difference (e.g. preprint late 2023 vs conference early 2024)
            if abs(p1.publication_year - p2.publication_year) > 1:
                return False, "Title match rejected due to discordant publication years"
        return True, "Title similarity match"

    return False, ""


def merge_duplicate_records(
    primary: FederatedPaperResult,
    secondary: FederatedPaperResult
) -> FederatedPaperResult:
    """
    Merge secondary record into primary record.
    Conflict resolution rules:
    - Primary record provides canonical fields and genuine local_paper_id.
    - Source provenance becomes 'both' if one is local and one is openalex.
    - OpenAlex ID is captured from secondary if primary does not have one.
    - Missing fields in primary (abstract, venue, doi, source_url, keywords, citation_count)
      are backfilled from secondary if secondary has useful values.
    """
    # Determine source provenance
    sources = set()
    if primary.source == "both" or secondary.source == "both":
        new_source = "both"
    else:
        if primary.source:
            sources.add(primary.source)
        if secondary.source:
            sources.add(secondary.source)
        new_source = "both" if len(sources) > 1 else primary.source

    # Determine local_paper_id: strictly genuine local DB ID
    local_id = primary.local_paper_id if primary.local_paper_id is not None else secondary.local_paper_id

    # Determine openalex_id: strictly genuine OpenAlex ID
    openalex_id = primary.openalex_id or secondary.openalex_id

    # Backfill missing optional fields
    abstract = primary.abstract or secondary.abstract
    authors = primary.authors or secondary.authors
    publication_year = primary.publication_year if primary.publication_year is not None else secondary.publication_year
    venue = primary.venue or secondary.venue
    doi = primary.doi or secondary.doi
    source_url = primary.source_url or secondary.source_url
    keywords = primary.keywords or secondary.keywords

    # Citation count: prefer whichever is non-null, or maximum if both present
    c1 = primary.citation_count
    c2 = secondary.citation_count
    if c1 is not None and c2 is not None:
        citation_count = max(c1, c2)
    elif c1 is not None:
        citation_count = c1
    else:
        citation_count = c2

    return FederatedPaperResult(
        title=primary.title,
        abstract=abstract,
        authors=authors,
        publication_year=publication_year,
        venue=venue,
        doi=doi,
        source_url=source_url,
        keywords=keywords,
        citation_count=citation_count,
        source=new_source,
        local_paper_id=local_id,
        openalex_id=openalex_id,
        reranker_score=primary.reranker_score,
    )


def deduplicate_federated_candidates(
    candidates: List[FederatedPaperResult]
) -> Tuple[List[FederatedPaperResult], int]:
    """
    Deduplicates a unified list of candidate papers.
    Prioritizes local records as canonical when merging with OpenAlex duplicates.

    Returns:
        (deduplicated_list, duplicate_count)
    """
    if not candidates:
        return [], 0

    # Separate into local candidates and live OpenAlex candidates
    # Local candidates appear first to establish canonical records
    local_candidates: List[FederatedPaperResult] = []
    openalex_candidates: List[FederatedPaperResult] = []

    for c in candidates:
        if c.source == "local":
            local_candidates.append(c)
        else:
            openalex_candidates.append(c)

    merged_pool: List[FederatedPaperResult] = []
    duplicate_count = 0

    # Process all local candidates first (checking intra-local duplicates if any)
    for local_cand in local_candidates:
        matched_idx = None
        for idx, existing in enumerate(merged_pool):
            is_dup, _ = is_duplicate_pair(existing, local_cand)
            if is_dup:
                matched_idx = idx
                break

        if matched_idx is not None:
            duplicate_count += 1
            merged_pool[matched_idx] = merge_duplicate_records(merged_pool[matched_idx], local_cand)
        else:
            merged_pool.append(local_cand)

    # Now merge OpenAlex candidates against the established pool
    for live_cand in openalex_candidates:
        matched_idx = None
        for idx, existing in enumerate(merged_pool):
            is_dup, _ = is_duplicate_pair(existing, live_cand)
            if is_dup:
                matched_idx = idx
                break

        if matched_idx is not None:
            duplicate_count += 1
            # Primary is existing (canonical local if present), secondary is live
            merged_pool[matched_idx] = merge_duplicate_records(merged_pool[matched_idx], live_cand)
        else:
            merged_pool.append(live_cand)

    return merged_pool, duplicate_count


def is_self_match(
    candidate: Any,
    identity: Optional[PdfSourceIdentity],
) -> Tuple[bool, str]:
    """
    Determine whether a candidate paper matches the uploaded PDF itself using strict,
    conservative identity checks (normalized DOI, canonical arXiv ID, or exact/strict title).
    Never excludes papers based on shared authors, topics, keywords, or methodology.
    """
    if identity is None or not identity.has_signals():
        return False, ""

    if isinstance(candidate, dict):
        cand_doi = candidate.get("doi")
        cand_url = candidate.get("source_url") or candidate.get("url")
        cand_ext = candidate.get("external_id")
        cand_title = candidate.get("title")
    else:
        cand_doi = getattr(candidate, "doi", None)
        cand_url = getattr(candidate, "source_url", None) or getattr(candidate, "url", None)
        cand_ext = getattr(candidate, "external_id", None)
        cand_title = getattr(candidate, "title", None)

    # 1. Exact normalized DOI match
    src_doi = normalize_doi(identity.doi)
    tgt_doi = normalize_doi(cand_doi)
    if src_doi and tgt_doi and src_doi == tgt_doi:
        return True, f"DOI self-match ({src_doi})"

    # 2. Exact canonical arXiv ID match
    src_arxiv = extract_arxiv_id(identity.arxiv_id) or extract_arxiv_id(identity.doi)
    tgt_arxiv = (
        extract_arxiv_id(cand_ext)
        or extract_arxiv_id(cand_doi)
        or extract_arxiv_id(cand_url)
    )
    if src_arxiv and tgt_arxiv and src_arxiv == tgt_arxiv:
        return True, f"arXiv ID self-match ({src_arxiv})"

    # 3. Exact or strict (>= 0.95) normalized title match
    if cand_title and isinstance(cand_title, str):
        for src_title in identity.all_titles():
            if are_titles_matching(src_title, cand_title):
                return True, "Title self-match"

    return False, ""
