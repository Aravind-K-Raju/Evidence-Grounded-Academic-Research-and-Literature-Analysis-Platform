import logging
from typing import Dict, List, Any, Optional, Tuple
import requests

from app.core.config import (
    OPENALEX_API_KEY,
    OPENALEX_BASE_URL,
    DEFAULT_OPENALEX_LIMIT,
    MAX_OPENALEX_LIMIT,
    OPENALEX_REQUEST_TIMEOUT,
)
from app.schemas.openalex import OpenAlexPaperResult, LiveSearchResponse

logger = logging.getLogger(__name__)

# Essential fields requested from OpenAlex to minimize bandwidth and processing
OPENALEX_SELECT_FIELDS = (
    "id,doi,title,display_name,publication_year,authorships,"
    "primary_location,best_oa_location,topics,keywords,cited_by_count,abstract_inverted_index"
)

MIN_USABLE_ABSTRACT_WORDS = 10


class OpenAlexServiceError(Exception):
    """Base exception for OpenAlex service operations."""
    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class OpenAlexConfigurationError(OpenAlexServiceError):
    """Raised when OpenAlex is not configured properly."""
    def __init__(self, message: str = "OpenAlex API service is not configured."):
        super().__init__(message, status_code=503)


class OpenAlexTimeoutError(OpenAlexServiceError):
    """Raised when an OpenAlex upstream request times out."""
    def __init__(self, message: str = "OpenAlex service request timed out."):
        super().__init__(message, status_code=504)


class OpenAlexRateLimitError(OpenAlexServiceError):
    """Raised when OpenAlex upstream returns HTTP 429."""
    def __init__(self, message: str = "OpenAlex API rate limit exceeded or credit exhausted. Please try again later."):
        super().__init__(message, status_code=429)


def reconstruct_abstract(inverted_index: Optional[Dict[str, Any]]) -> str:
    """
    Safely reconstruct plain-text abstract from OpenAlex abstract_inverted_index.

    OpenAlex structures abstracts as { word: [position_0, position_1, ...] }.
    This function sorts tokens by their original integer position to reproduce
    the original abstract text. Handles malformed values, non-dict input,
    non-int positions, and empty data gracefully without raising exceptions.
    """
    if not inverted_index or not isinstance(inverted_index, dict):
        return ""

    word_positions: List[Tuple[int, str]] = []
    for word, positions in inverted_index.items():
        if isinstance(positions, list):
            for pos in positions:
                if isinstance(pos, int) and pos >= 0:
                    word_positions.append((pos, str(word)))

    if not word_positions:
        return ""

    word_positions.sort(key=lambda x: x[0])
    return " ".join(word for _, word in word_positions).strip()


def is_usable_abstract(abstract_text: str, min_words: int = MIN_USABLE_ABSTRACT_WORDS) -> bool:
    """Check if the reconstructed abstract meets minimum length and readability requirements."""
    if not abstract_text or not abstract_text.strip():
        return False
    words = abstract_text.split()
    return len(words) >= min_words


def normalize_work(work: Dict[str, Any]) -> Optional[OpenAlexPaperResult]:
    """
    Normalize raw OpenAlex work dictionary into an OpenAlexPaperResult schema.
    Returns None if the work lacks a usable abstract.
    """
    # 1. Reconstruct and validate abstract
    inverted_index = work.get("abstract_inverted_index")
    abstract_text = reconstruct_abstract(inverted_index)
    if not is_usable_abstract(abstract_text):
        return None

    # 2. Title
    raw_title = work.get("title") or work.get("display_name") or "Untitled"
    title = str(raw_title).strip()

    # 3. Authors
    authors_list: List[str] = []
    authorships = work.get("authorships")
    if isinstance(authorships, list):
        for authorship in authorships:
            if isinstance(authorship, dict):
                author_obj = authorship.get("author")
                if isinstance(author_obj, dict):
                    name = author_obj.get("display_name")
                    if name and str(name).strip():
                        authors_list.append(str(name).strip())

    authors_display = ", ".join(authors_list) if authors_list else None

    # 4. Publication Year
    year = work.get("publication_year")
    if year is not None:
        try:
            year = int(year)
        except (ValueError, TypeError):
            year = None

    # 5. DOI
    doi = work.get("doi")
    if doi and isinstance(doi, str):
        doi = doi.strip()
    else:
        doi = None

    # 6. Venue
    venue: Optional[str] = None
    primary_loc = work.get("primary_location") or {}
    if isinstance(primary_loc, dict):
        source_obj = primary_loc.get("source") or {}
        if isinstance(source_obj, dict):
            vname = source_obj.get("display_name")
            if vname and str(vname).strip():
                venue = str(vname).strip()

    # 7. Original Landing Page & Source URL
    best_oa_loc = work.get("best_oa_location") or {}
    source_url = None
    if isinstance(primary_loc, dict) and primary_loc.get("landing_page_url"):
        source_url = str(primary_loc["landing_page_url"]).strip()
    elif isinstance(best_oa_loc, dict) and best_oa_loc.get("landing_page_url"):
        source_url = str(best_oa_loc["landing_page_url"]).strip()
    elif doi:
        source_url = doi
    elif work.get("id"):
        source_url = str(work["id"]).strip()

    # 8. PDF URL
    pdf_url: Optional[str] = None
    if isinstance(primary_loc, dict) and primary_loc.get("pdf_url"):
        pdf_url = str(primary_loc["pdf_url"]).strip()
    elif isinstance(best_oa_loc, dict) and best_oa_loc.get("pdf_url"):
        pdf_url = str(best_oa_loc["pdf_url"]).strip()

    # 9. Topics
    topics_list: List[str] = []
    topics = work.get("topics")
    if isinstance(topics, list):
        for t in topics:
            if isinstance(t, dict):
                tname = t.get("display_name")
                if tname and str(tname).strip():
                    topics_list.append(str(tname).strip())

    # 10. Keywords
    keywords_list: List[str] = []
    keywords = work.get("keywords")
    if isinstance(keywords, list):
        for k in keywords:
            if isinstance(k, dict):
                kname = k.get("display_name")
                if kname and str(kname).strip():
                    keywords_list.append(str(kname).strip())

    # 11. OpenAlex ID
    openalex_id = str(work.get("id") or "").strip()

    # 12. Citation count
    citations = work.get("cited_by_count", 0)
    try:
        citations = int(citations)
    except (ValueError, TypeError):
        citations = 0

    return OpenAlexPaperResult(
        openalex_id=openalex_id,
        title=title,
        abstract=abstract_text,
        authors=authors_list,
        authors_display=authors_display,
        publication_year=year,
        doi=doi,
        venue=venue,
        topics=topics_list,
        keywords=keywords_list,
        citation_count=citations,
        source_url=source_url,
        pdf_url=pdf_url,
        source="OpenAlex",
    )


from app.services.openalex_cache import (
    OpenAlexInMemoryCache,
    get_openalex_cache,
    make_cache_key,
)


class OpenAlexService:
    """
    Dedicated client service for querying OpenAlex Works API.
    Maintains clean boundaries:
    - Never logs or exposes API keys.
    - Requests only necessary fields.
    - Filters by has_abstract:true.
    - Reconstructs and normalizes records into OpenAlexPaperResult.
    - Protects caller against network timeouts, rate limits, and upstream failures.
    - Employs thread-safe bounded in-memory TTL caching for successful responses.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        timeout: int = OPENALEX_REQUEST_TIMEOUT,
        cache: Optional[OpenAlexInMemoryCache] = None,
        use_cache: bool = True,
    ):
        self.api_key = (api_key or OPENALEX_API_KEY or "").strip()
        self.base_url = (base_url or OPENALEX_BASE_URL or "https://api.openalex.org").rstrip("/")
        self.timeout = timeout
        self.cache = cache if cache is not None else (get_openalex_cache() if use_cache else None)


    def _get_headers(self) -> Dict[str, str]:
        """Build request headers without exposing keys in logs."""
        headers = {
            "User-Agent": "ResearchPaperDiscovery-Backend/1.0 (academic-search)",
            "Accept": "application/json",
        }
        if self.api_key:
            headers["api-key"] = self.api_key
        return headers

    def search_works(
        self,
        query: str,
        limit: int = DEFAULT_OPENALEX_LIMIT,
    ) -> LiveSearchResponse:
        """
        Execute live search for works on OpenAlex matching the given query.

        Args:
            query: Research topic or search string.
            limit: Maximum number of works to return (bounded between 1 and MAX_OPENALEX_LIMIT).

        Returns:
            LiveSearchResponse containing normalized works with validated abstracts.

        Raises:
            OpenAlexTimeoutError: On upstream request timeout.
            OpenAlexRateLimitError: On HTTP 429 response.
            OpenAlexServiceError: On other upstream errors.
        """
        clean_query = query.strip()
        bounded_limit = max(1, min(limit, MAX_OPENALEX_LIMIT))

        # Check in-memory cache before hitting upstream API
        cache_key = make_cache_key(clean_query, bounded_limit)
        if self.cache is not None:
            cached_result = self.cache.get(cache_key)
            if cached_result is not None:
                logger.debug("OpenAlex cache hit for query: '%s' (limit=%d)", clean_query, bounded_limit)
                return cached_result

        # We request bounded_limit works directly with documented has_abstract:true filter
        endpoint = f"{self.base_url}/works"
        params = {
            "search": clean_query,
            "filter": "has_abstract:true",
            "per-page": bounded_limit,
            "select": OPENALEX_SELECT_FIELDS,
        }

        headers = self._get_headers()

        try:
            response = requests.get(
                endpoint,
                headers=headers,
                params=params,
                timeout=self.timeout,
            )
        except requests.exceptions.Timeout:
            logger.warning("OpenAlex search request timed out for query: %s", clean_query)
            raise OpenAlexTimeoutError("OpenAlex upstream search timed out. Please try again.")
        except requests.exceptions.RequestException as e:
            logger.error("OpenAlex request failed: %s", type(e).__name__)
            raise OpenAlexServiceError(f"Unable to connect to OpenAlex: {type(e).__name__}")

        if response.status_code == 429:
            logger.warning("OpenAlex rate limit reached (HTTP 429).")
            raise OpenAlexRateLimitError()
        elif response.status_code in (401, 403):
            logger.error("OpenAlex authentication/quota error (HTTP %d).", response.status_code)
            raise OpenAlexServiceError("OpenAlex upstream authorization or plan quota error.", status_code=502)
        elif response.status_code != 200:
            logger.error("OpenAlex upstream returned unexpected status %d", response.status_code)
            raise OpenAlexServiceError(
                f"OpenAlex upstream returned status code {response.status_code}.",
                status_code=502,
            )

        try:
            data = response.json()
        except Exception as e:
            logger.error("Failed to parse OpenAlex JSON response: %s", e)
            raise OpenAlexServiceError("Received malformed JSON from OpenAlex upstream.", status_code=502)

        raw_results = data.get("results") or []
        meta = data.get("meta") or {}
        total_in_catalog = meta.get("count")

        # Normalize and filter works with usable abstracts
        normalized_papers: List[OpenAlexPaperResult] = []
        for raw_work in raw_results:
            if not isinstance(raw_work, dict):
                continue
            paper = normalize_work(raw_work)
            if paper is not None:
                normalized_papers.append(paper)
                if len(normalized_papers) >= bounded_limit:
                    break

        live_response = LiveSearchResponse(
            query=clean_query,
            source="OpenAlex",
            result_count=len(normalized_papers),
            limit=bounded_limit,
            total_matching_catalog=total_in_catalog,
            papers=normalized_papers,
        )

        # Cache successful response (do not cache exceptions or failed requests)
        if self.cache is not None and len(normalized_papers) > 0:
            self.cache.set(cache_key, live_response)

        return live_response



def get_openalex_service() -> OpenAlexService:
    """FastAPI dependency provider for OpenAlexService."""
    return OpenAlexService()
