import logging
from typing import List, Optional, Tuple, Dict, Any
from sqlalchemy.orm import Session

from app.core.config import (
    DEFAULT_FEDERATED_CANDIDATE_POOL,
    DEFAULT_RERANKER_POOL_SIZE,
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
    deduplicate_federated_candidates,
)

logger = logging.getLogger(__name__)


class FederatedSearchError(Exception):
    """Raised when federated search cannot complete because all sources failed."""
    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class FederatedSearchService:
    """
    Orchestrates federated paper discovery combining:
    1. Local research-paper corpus via Hybrid Retrieval (BM25 + BGE Dense + FAISS + RRF).
    2. Live OpenAlex academic works API.
    3. Unit-tested deduplication (DOI, arXiv ID, and title matching).
    4. Cross-encoder reranking (BAAI/bge-reranker-base) for the unified candidate pool.
    5. Graceful partial-result handling when one source is unavailable.
    """

    def __init__(
        self,
        hybrid_service: Optional[HybridRetrievalService] = None,
        openalex_service: Optional[OpenAlexService] = None,
        reranker_service: Optional[RerankerService] = None,
        candidate_pool_size: int = DEFAULT_FEDERATED_CANDIDATE_POOL,
        max_rerank_pool: int = DEFAULT_RERANKER_POOL_SIZE,
    ):
        self.hybrid_service = hybrid_service or get_hybrid_retrieval_service()
        self.openalex_service = openalex_service or get_openalex_service()
        self.reranker_service = reranker_service or get_reranker_service()
        self.candidate_pool_size = candidate_pool_size
        self.max_rerank_pool = max_rerank_pool

    def search_federated(
        self,
        db: Session,
        query: str,
        limit: int = 10,
    ) -> FederatedSearchResponse:
        """
        Execute federated search across local corpus and OpenAlex.

        Args:
            db: SQLAlchemy session for local corpus queries.
            query: User's research topic or search text.
            limit: Final number of reranked results to return (1-50).

        Returns:
            FederatedSearchResponse with unified, deduplicated, and reranked papers.

        Raises:
            FederatedSearchError: When all retrieval sources fail.
        """
        clean_query = query.strip()
        bounded_limit = max(1, min(limit, MAX_OPENALEX_LIMIT))
        pool_size = max(bounded_limit, self.candidate_pool_size)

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
        # 2. OpenAlex Live Retrieval Channel
        # ---------------------------------------------------------------------
        try:
            live_response = self.openalex_service.search_works(
                query=clean_query,
                limit=pool_size
            )
            sources_searched.append("openalex")
            for p in live_response.papers:
                kw_str = ", ".join(p.keywords or p.topics or []) or None
                openalex_candidates.append(
                    FederatedPaperResult(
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
                )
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
        # 3. Handle Failure Cases Gracefully
        # ---------------------------------------------------------------------
        if local_failed and openalex_failed:
            logger.error("All federated search sources failed. Local: %s | OpenAlex: %s", local_error_msg, openalex_error_msg)
            raise FederatedSearchError(
                "Both local corpus retrieval and OpenAlex live search failed. Please try again later.",
                status_code=502
            )

        raw_local_count = len(local_candidates)
        raw_openalex_count = len(openalex_candidates)

        # ---------------------------------------------------------------------
        # 4. Deduplicate Combined Candidates
        # ---------------------------------------------------------------------
        combined_candidates = local_candidates + openalex_candidates
        deduplicated_pool, deduplicated_count = deduplicate_federated_candidates(combined_candidates)

        if not deduplicated_pool:
            return FederatedSearchResponse(
                query=clean_query,
                result_count=0,
                limit=bounded_limit,
                sources_searched=sources_searched,
                local_count=raw_local_count,
                openalex_count=raw_openalex_count,
                deduplicated_count=0,
                warnings=warnings,
                papers=[],
            )

        # ---------------------------------------------------------------------
        # 5. Cross-Encoder Reranking on Unified Pool
        # ---------------------------------------------------------------------
        # Bound candidates to rerank pool to avoid excessive inference
        candidates_to_rerank = deduplicated_pool[:self.max_rerank_pool]

        try:
            reranker_scores = self.reranker_service.rerank_pairs(
                query=clean_query,
                papers=candidates_to_rerank  # Adapter works via getattr on title/abstract/keywords
            )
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
        except Exception as e:
            logger.warning("Cross-encoder reranking failed in federated search; using default ordering: %s", e)
            final_papers = candidates_to_rerank[:bounded_limit]

        return FederatedSearchResponse(
            query=clean_query,
            result_count=len(final_papers),
            limit=bounded_limit,
            sources_searched=sources_searched,
            local_count=raw_local_count,
            openalex_count=raw_openalex_count,
            deduplicated_count=deduplicated_count,
            warnings=warnings,
            papers=final_papers,
        )


def get_federated_search_service() -> FederatedSearchService:
    """FastAPI dependency provider for FederatedSearchService."""
    return FederatedSearchService()
