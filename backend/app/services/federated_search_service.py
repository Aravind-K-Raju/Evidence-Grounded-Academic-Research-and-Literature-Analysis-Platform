import logging
from typing import List, Optional, Tuple, Dict, Any
from sqlalchemy.orm import Session

from app.core.config import (
    DEFAULT_FEDERATED_CANDIDATE_POOL,
    DEFAULT_FEDERATED_RERANK_POOL,
    DEFAULT_OPENALEX_MIN_ELIGIBLE,
    MAX_OPENALEX_LIMIT,
)
from app.models.paper import Paper
from app.schemas.federated import (
    FederatedPaperResult,
    FederatedSearchRequest,
    FederatedSearchResponse,
)
from app.schemas.openalex import OpenAlexPaperResult
from app.services.hybrid_retrieval import (
    HybridRetrievalService,
    get_hybrid_retrieval_service,
)
from app.services.openalex_service import (
    OpenAlexService,
    get_openalex_service,
    OpenAlexServiceError,
)
from app.services.reranker import (
    RerankerService,
    get_reranker_service,
)
from app.services.federated_deduplication import (
    PdfSourceIdentity,
    deduplicate_federated_candidates,
    is_self_match,
)

logger = logging.getLogger(__name__)


class FederatedSearchError(Exception):
    """Raised when federated search cannot complete because all sources failed."""
    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _select_balanced_rerank_pool(
    candidates: List[FederatedPaperResult],
    cap: int,
) -> List[FederatedPaperResult]:
    """
    Select up to `cap` candidates without systematically dropping one source due to
    list concatenation order. When len(candidates) <= cap, returns all candidates.
    When capping is needed, interleaves local/both and openalex streams round-robin.
    """
    if cap <= 0 or not candidates:
        return []
    if len(candidates) <= cap:
        return list(candidates)

    local_stream = [c for c in candidates if c.source in ("local", "both")]
    openalex_stream = [c for c in candidates if c.source == "openalex"]
    other_stream = [c for c in candidates if c.source not in ("local", "both", "openalex")]

    selected: List[FederatedPaperResult] = []
    idx_l = 0
    idx_o = 0
    idx_other = 0

    while len(selected) < cap and (
        idx_l < len(local_stream)
        or idx_o < len(openalex_stream)
        or idx_other < len(other_stream)
    ):
        if idx_l < len(local_stream) and len(selected) < cap:
            selected.append(local_stream[idx_l])
            idx_l += 1
        if idx_o < len(openalex_stream) and len(selected) < cap:
            selected.append(openalex_stream[idx_o])
            idx_o += 1
        if idx_other < len(other_stream) and len(selected) < cap:
            selected.append(other_stream[idx_other])
            idx_other += 1

    return selected


def _normalize_query_for_compare(text: Optional[str]) -> str:
    """Normalize whitespace and casing for query equality checks."""
    return " ".join((text or "").lower().split())


def _to_openalex_federated_result(p: OpenAlexPaperResult) -> FederatedPaperResult:
    """Convert normalized OpenAlex paper result into unified FederatedPaperResult."""
    kw_str = ", ".join(p.keywords or p.topics or []) or None
    return FederatedPaperResult(
        title=p.title,
        abstract=p.abstract,
        authors=p.authors_display,
        publication_year=p.publication_year,
        venue=p.venue,
        doi=p.doi,
        source_url=p.source_url,
        keywords=kw_str,
        citation_count=p.citation_count,
        source="openalex",
        local_paper_id=None,  # Never fabricate DB IDs for OpenAlex
        openalex_id=p.openalex_id,
        reranker_score=None,
    )


def _filter_self_matches(
    candidates: List[FederatedPaperResult],
    exclude_identity: Optional[PdfSourceIdentity],
) -> Tuple[List[FederatedPaperResult], int]:
    """Return (eligible_candidates, excluded_count) using strict transient identity matching."""
    if exclude_identity is None or not exclude_identity.has_signals():
        return list(candidates), 0
    eligible: List[FederatedPaperResult] = []
    excluded = 0
    for cand in candidates:
        matched, _ = is_self_match(cand, exclude_identity)
        if matched:
            excluded += 1
        else:
            eligible.append(cand)
    return eligible, excluded


class FederatedSearchService:
    """
    Orchestrates federated paper discovery combining:
    1. Local research-paper corpus via Hybrid Retrieval (BM25 + BGE Dense + FAISS + RRF).
    2. Live OpenAlex academic works API (with single broader fallback on low eligible recall).
    3. Unit-tested deduplication (DOI, arXiv ID, and title matching) & transient self-match exclusion.
    4. Cross-encoder reranking (BAAI/bge-reranker-base) for the unified candidate pool.
    5. Graceful partial-result handling when one source is unavailable.
    """

    def __init__(
        self,
        hybrid_service: Optional[HybridRetrievalService] = None,
        openalex_service: Optional[OpenAlexService] = None,
        reranker_service: Optional[RerankerService] = None,
        candidate_pool_size: int = DEFAULT_FEDERATED_CANDIDATE_POOL,
        max_rerank_pool: int = DEFAULT_FEDERATED_RERANK_POOL,
        min_openalex_eligible: int = DEFAULT_OPENALEX_MIN_ELIGIBLE,
    ):
        self.hybrid_service = hybrid_service or get_hybrid_retrieval_service()
        self.openalex_service = openalex_service or get_openalex_service()
        self.reranker_service = reranker_service or get_reranker_service()
        self.candidate_pool_size = candidate_pool_size
        self.max_rerank_pool = max_rerank_pool
        self.min_openalex_eligible = min_openalex_eligible

    def search_federated(
        self,
        db: Session,
        query: str,
        limit: int = 10,
        rerank_query: Optional[str] = None,
        broad_query: Optional[str] = None,
        exclude_identity: Optional[PdfSourceIdentity] = None,
    ) -> FederatedSearchResponse:
        """
        Execute federated search across local corpus and OpenAlex.

        Args:
            db: SQLAlchemy session for local corpus queries.
            query: Concise retrieval query for lexical, dense, and OpenAlex channels.
            limit: Final number of reranked results to return (1-50).
            rerank_query: Optional natural-language research-problem representation
                used by the cross-encoder reranker instead of `query`.
            exclude_identity: Optional transient uploaded-paper identity used to
                exclude exact self-matches before reranking and Top-K selection.

        Returns:
            FederatedSearchResponse with unified, deduplicated, and reranked papers.

        Raises:
            FederatedSearchError: When all retrieval sources fail.
        """
        clean_query = query.strip()
        bounded_limit = max(1, min(limit, MAX_OPENALEX_LIMIT))
        extra_buffer = 1 if (exclude_identity is not None and exclude_identity.has_signals()) else 0
        pool_size = min(MAX_OPENALEX_LIMIT, max(bounded_limit + extra_buffer, self.candidate_pool_size))

        sources_searched: List[str] = []
        warnings: List[str] = []

        local_candidates: List[FederatedPaperResult] = []
        openalex_candidates: List[FederatedPaperResult] = []

        local_failed = False
        local_error_msg = ""
        openalex_failed = False
        openalex_error_msg = ""

        # ---------------------------------------------------------------------
        # 1. Local Retrieval Channel
        # ---------------------------------------------------------------------
        try:
            hybrid_results = self.hybrid_service.search_hybrid(
                db=db,
                query=clean_query,
                top_k=pool_size,
                rerank=False  # We defer cross-encoder reranking to the unified pool
            )
            sources_searched.append("local")
            for item in hybrid_results:
                paper = item.paper
                local_candidates.append(
                    FederatedPaperResult(
                        title=paper.title,
                        abstract=paper.abstract,
                        authors=paper.authors,
                        publication_year=paper.publication_year,
                        venue=paper.venue,
                        doi=paper.doi,
                        source_url=paper.url,
                        keywords=paper.keywords,
                        citation_count=None,
                        source="local",
                        local_paper_id=paper.id,  # Genuine local DB ID
                        openalex_id=None,
                        reranker_score=None,
                    )
                )
        except Exception as e:
            local_failed = True
            local_error_msg = f"{type(e).__name__}: {str(e)}"
            logger.error("Local hybrid retrieval failed during federated search: %s", local_error_msg)
            warnings.append(f"Local corpus retrieval was temporarily unavailable: {type(e).__name__}")

        # ---------------------------------------------------------------------
        # 2. OpenAlex Live Retrieval Channel (Primary)
        # ---------------------------------------------------------------------
        primary_oa_candidates: List[FederatedPaperResult] = []
        try:
            live_response = self.openalex_service.search_works(
                query=clean_query,
                limit=pool_size
            )
            sources_searched.append("openalex")
            primary_oa_candidates = [_to_openalex_federated_result(p) for p in live_response.papers]
        except OpenAlexServiceError as e:
            openalex_failed = True
            openalex_error_msg = e.message
            logger.warning("OpenAlex search failed during federated search: %s", e.message)
            warnings.append(f"OpenAlex live search was unavailable: {e.message}")
        except Exception as e:
            openalex_failed = True
            openalex_error_msg = f"{type(e).__name__}: {str(e)}"
            logger.error("Unexpected error querying OpenAlex: %s", openalex_error_msg)
            warnings.append(f"OpenAlex live search was unavailable: {type(e).__name__}")

        # ---------------------------------------------------------------------
        # 3. Handle Total Source Failure Gracefully
        # ---------------------------------------------------------------------
        if local_failed and openalex_failed:
            logger.error("All federated search sources failed. Local: %s | OpenAlex: %s", local_error_msg, openalex_error_msg)
            raise FederatedSearchError(
                "Both local corpus retrieval and OpenAlex live search failed. Please try again later.",
                status_code=502
            )

        # ---------------------------------------------------------------------
        # 4. Self-Match Exclusion & Single OpenAlex Low-Recall Fallback
        # ---------------------------------------------------------------------
        eligible_local, excluded_local_self = _filter_self_matches(local_candidates, exclude_identity)
        primary_eligible_oa, primary_oa_excluded = _filter_self_matches(primary_oa_candidates, exclude_identity)

        openalex_primary_count = len(primary_oa_candidates)
        openalex_fallback_count = 0
        openalex_fallback_triggered = False
        fallback_eligible_oa: List[FederatedPaperResult] = []
        fallback_oa_excluded = 0

        min_eligible_threshold = min(max(1, self.min_openalex_eligible), bounded_limit)
        clean_broad = (broad_query or "").strip()
        distinct_broad = bool(
            clean_broad
            and _normalize_query_for_compare(clean_broad) != _normalize_query_for_compare(clean_query)
        )

        if not openalex_failed and len(primary_eligible_oa) < min_eligible_threshold and distinct_broad:
            openalex_fallback_triggered = True
            try:
                fallback_resp = self.openalex_service.search_works(
                    query=clean_broad,
                    limit=pool_size,
                )
                fallback_oa_candidates = [_to_openalex_federated_result(p) for p in fallback_resp.papers]
                openalex_fallback_count = len(fallback_oa_candidates)
                fallback_eligible_oa, fallback_oa_excluded = _filter_self_matches(
                    fallback_oa_candidates,
                    exclude_identity,
                )
            except OpenAlexServiceError as e:
                logger.warning("OpenAlex fallback search failed during federated search: %s", e.message)
                warnings.append(f"OpenAlex fallback search was unavailable: {e.message}")
            except Exception as e:
                logger.warning("Unexpected error during OpenAlex fallback search: %s", type(e).__name__)
                warnings.append(f"OpenAlex fallback search was unavailable: {type(e).__name__}")

        openalex_excluded_self_count = primary_oa_excluded + fallback_oa_excluded
        total_excluded_self = excluded_local_self + openalex_excluded_self_count
        if total_excluded_self:
            logger.info("Excluded %d exact uploaded-paper self-match candidate(s).", total_excluded_self)

        raw_local_count = len(local_candidates)
        raw_openalex_count = openalex_primary_count + openalex_fallback_count

        # ---------------------------------------------------------------------
        # 5. Deduplicate Combined Eligible Candidates
        # ---------------------------------------------------------------------
        combined_eligible = eligible_local + primary_eligible_oa + fallback_eligible_oa
        eligible_pool, deduplicated_count = deduplicate_federated_candidates(combined_eligible)

        eligible_local_count = sum(1 for c in eligible_pool if c.source in ("local", "both"))
        eligible_openalex_count = sum(1 for c in eligible_pool if c.source in ("openalex", "both"))

        if not eligible_pool:
            return FederatedSearchResponse(
                query=clean_query,
                result_count=0,
                limit=bounded_limit,
                sources_searched=sources_searched,
                local_count=raw_local_count,
                openalex_count=raw_openalex_count,
                openalex_primary_count=openalex_primary_count,
                openalex_fallback_count=openalex_fallback_count,
                openalex_fallback_triggered=openalex_fallback_triggered,
                openalex_excluded_self_count=openalex_excluded_self_count,
                eligible_openalex_count=0,
                eligible_local_count=0,
                reranked_count=0,
                deduplicated_count=deduplicated_count,
                warnings=warnings,
                papers=[],
            )

        # ---------------------------------------------------------------------
        # 6. Cross-Encoder Reranking on Unified Eligible Pool
        # ---------------------------------------------------------------------
        # Ensure pool cap never drops requested limit or silently truncates one source
        effective_rerank_cap = max(self.max_rerank_pool, bounded_limit)
        candidates_to_rerank = _select_balanced_rerank_pool(eligible_pool, effective_rerank_cap)
        effective_rerank_query = (rerank_query or "").strip() or clean_query
        reranked_count = 0

        try:
            reranker_scores = self.reranker_service.rerank_pairs(
                query=effective_rerank_query,
                papers=candidates_to_rerank  # Adapter works via getattr on title/abstract/keywords
            )
            reranked_count = len(candidates_to_rerank)
            for item, score in zip(candidates_to_rerank, reranker_scores):
                item.reranker_score = round(score, 6)

            # Sort by reranker_score descending (higher = more relevant)
            # Use deterministic secondary sort: prefer genuine local records, then title
            candidates_to_rerank.sort(
                key=lambda item: (
                    -(item.reranker_score if item.reranker_score is not None else -999999.0),
                    0 if item.source in ("both", "local") else 1,
                    item.title.lower()
                )
            )
            final_papers = candidates_to_rerank[:bounded_limit]
            logger.debug(
                "Federated reranking complete: eligible_local=%d eligible_openalex=%d reranked=%d top_score=%s",
                eligible_local_count,
                eligible_openalex_count,
                reranked_count,
                final_papers[0].reranker_score if final_papers else None,
            )
        except Exception as e:
            logger.warning("Cross-encoder reranking failed in federated search; using balanced ordering: %s", e)
            final_papers = _select_balanced_rerank_pool(eligible_pool, bounded_limit)

        return FederatedSearchResponse(
            query=clean_query,
            result_count=len(final_papers),
            limit=bounded_limit,
            sources_searched=sources_searched,
            local_count=raw_local_count,
            openalex_count=raw_openalex_count,
            openalex_primary_count=openalex_primary_count,
            openalex_fallback_count=openalex_fallback_count,
            openalex_fallback_triggered=openalex_fallback_triggered,
            openalex_excluded_self_count=openalex_excluded_self_count,
            eligible_openalex_count=eligible_openalex_count,
            eligible_local_count=eligible_local_count,
            reranked_count=reranked_count,
            deduplicated_count=deduplicated_count,
            warnings=warnings,
            papers=final_papers,
        )


def get_federated_search_service() -> FederatedSearchService:
    """FastAPI dependency provider for FederatedSearchService."""
    return FederatedSearchService()
