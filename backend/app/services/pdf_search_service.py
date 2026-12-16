import logging
from typing import List, Optional
from sqlalchemy.orm import Session

from app.core.config import MAX_OPENALEX_LIMIT
from app.models.paper import SearchHistory
from app.schemas.federated import FederatedPaperResult
from app.schemas.pdf_search import PdfSearchResponse
from app.schemas.research_input import ResearchInput, ResearchInputType
from app.services.federated_deduplication import (
    PdfSourceIdentity,
    is_self_match,
)
from app.services.federated_search_service import (
    FederatedSearchService,
    get_federated_search_service,
)
from app.services.paper_service import PaperService
from app.services.pdf_query_preparer import prepare_topic_problem_query
from app.services.pdf_text_extractor import extract_text_from_pdf_bytes

logger = logging.getLogger(__name__)

VALID_PDF_SEARCH_MODES = {"federated", "hybrid", "semantic", "lexical"}


def _merge_transient_identity(
    extracted_identity: Optional[PdfSourceIdentity],
    llm_title: Optional[str],
) -> Optional[PdfSourceIdentity]:
    """Combine PDF-extracted identity and optional transient LLM title strictly in memory."""
    base_title = extracted_identity.title if extracted_identity else None
    alt_titles = list(extracted_identity.alternative_titles) if extracted_identity else []
    doi = extracted_identity.doi if extracted_identity else None
    arxiv_id = extracted_identity.arxiv_id if extracted_identity else None

    if llm_title and llm_title.strip():
        clean_llm_title = llm_title.strip()
        if not base_title:
            base_title = clean_llm_title
        elif clean_llm_title.lower() != base_title.lower():
            alt_titles.append(clean_llm_title)

    merged = PdfSourceIdentity(
        title=base_title,
        alternative_titles=alt_titles,
        doi=doi,
        arxiv_id=arxiv_id,
    )
    return merged if merged.has_signals() else None


class PdfSearchService:
    """
    Orchestrates temporary PDF-based research search:
    1. In-memory validation & text extraction (zero persistent PDF/text storage).
    2. Research-topic & problem query preparation (Gemini with explicit fallback).
    3. Dispatch to existing Federated, Hybrid, Semantic, or Lexical retrieval.
    4. Safe search-history logging of only the concise prepared topic/problem query.
    """

    def __init__(
        self,
        db: Session,
        federated_service: Optional[FederatedSearchService] = None,
    ):
        self.db = db
        self.federated_service = federated_service or get_federated_search_service()

    def search_from_pdf(
        self,
        pdf_bytes: bytes,
        filename: Optional[str],
        mode: str = "federated",
        top_k: int = 15,
        user_id: Optional[int] = None,
    ) -> PdfSearchResponse:
        normalized_mode = (mode or "federated").strip().lower()
        if normalized_mode not in VALID_PDF_SEARCH_MODES:
            raise ValueError(
                f"Invalid retrieval mode '{mode}'. Choose from: federated, hybrid, semantic, lexical."
            )

        max_allowed = MAX_OPENALEX_LIMIT if normalized_mode == "federated" else 20
        if top_k < 1 or top_k > max_allowed:
            raise ValueError(
                f"top_k for {normalized_mode} mode must be between 1 and {max_allowed}."
            )

        # 1. Extract text strictly in memory
        extraction = extract_text_from_pdf_bytes(pdf_bytes=pdf_bytes, filename=filename)

        # 2. Identify concise method-agnostic research topic & problem
        prepared = prepare_topic_problem_query(extraction)
        search_query = prepared.search_query
        rerank_query = (prepared.rerank_query or "").strip() or search_query
        source_identity = _merge_transient_identity(
            extracted_identity=extraction.source_identity,
            llm_title=prepared.transient_paper_title,
        )

        # 3. Record search history cleanly (only concise prepared query; never PDF bytes, full text, or identity)
        if user_id is not None:
            try:
                history_entry = SearchHistory(
                    user_id=user_id,
                    query=search_query[:500],
                    mode=normalized_mode,
                    top_k=top_k,
                    input_type=ResearchInputType.PDF.value,
                )
                self.db.add(history_entry)
                self.db.commit()
            except Exception as e:
                self.db.rollback()
                logger.warning("Failed to record PDF search history for user %s: %s", user_id, type(e).__name__)

        # 4. Execute retrieval with concise retrieval query, broad fallback query, problem rerank query, and self-match exclusion
        if normalized_mode == "federated":
            fed_resp = self.federated_service.search_federated(
                db=self.db,
                query=search_query,
                limit=top_k,
                rerank_query=rerank_query,
                broad_query=(prepared.broad_search_query or "").strip() or None,
                exclude_identity=source_identity,
            )
            final_papers = fed_resp.papers[:top_k]
            return PdfSearchResponse(
                query=search_query,
                prepared_query=search_query,
                research_topic=prepared.research_topic,
                research_problem=prepared.research_problem,
                research_objective=prepared.research_objective,
                research_context=prepared.research_context,
                preparation_method=prepared.preparation_method,
                fallback_reason=prepared.fallback_reason,
                source_filename=extraction.sanitized_filename,
                extracted_page_count=extraction.page_count,
                input_type=ResearchInputType.PDF.value,
                mode="federated",
                top_k=top_k,
                result_count=len(final_papers),
                sources_searched=fed_resp.sources_searched,
                local_count=fed_resp.local_count,
                openalex_count=fed_resp.openalex_count,
                openalex_primary_count=fed_resp.openalex_primary_count,
                openalex_fallback_count=fed_resp.openalex_fallback_count,
                openalex_fallback_triggered=fed_resp.openalex_fallback_triggered,
                openalex_excluded_self_count=fed_resp.openalex_excluded_self_count,
                eligible_openalex_count=fed_resp.eligible_openalex_count,
                eligible_local_count=fed_resp.eligible_local_count,
                reranked_count=fed_resp.reranked_count,
                deduplicated_count=fed_resp.deduplicated_count,
                warnings=fed_resp.warnings,
                papers=final_papers,
            )

        # Local modes: hybrid, semantic, or lexical
        paper_service = PaperService(self.db)
        research_input = ResearchInput(
            text=search_query,
            input_type=ResearchInputType.PDF,
            raw_text=search_query,
        )
        fetch_k = top_k + 2 if (source_identity is not None and source_identity.has_signals()) else top_k
        local_candidates = paper_service.search_papers(
            research_input=research_input,
            user_id=None,  # Already persisted above with input_type="pdf"
            top_k=fetch_k,
            mode=normalized_mode,
            rerank_query=rerank_query if normalized_mode == "hybrid" else None,
        )
        if source_identity is not None and source_identity.has_signals():
            local_results = [p for p in local_candidates if not is_self_match(p, source_identity)[0]][:top_k]
        else:
            local_results = local_candidates[:top_k]

        converted_papers: List[FederatedPaperResult] = [
            FederatedPaperResult(
                title=p.title,
                abstract=p.abstract,
                authors=p.authors,
                publication_year=p.publication_year,
                venue=p.venue,
                doi=p.doi,
                source_url=p.url,
                keywords=p.keywords,
                citation_count=None,
                source="local",
                local_paper_id=p.id,
                openalex_id=None,
                reranker_score=p.reranker_score if p.reranker_score is not None else p.relevance_score,
            )
            for p in local_results
        ]

        return PdfSearchResponse(
            query=search_query,
            prepared_query=search_query,
            research_topic=prepared.research_topic,
            research_problem=prepared.research_problem,
            research_objective=prepared.research_objective,
            research_context=prepared.research_context,
            preparation_method=prepared.preparation_method,
            fallback_reason=prepared.fallback_reason,
            source_filename=extraction.sanitized_filename,
            extracted_page_count=extraction.page_count,
            input_type=ResearchInputType.PDF.value,
            mode=normalized_mode,
            top_k=top_k,
            result_count=len(converted_papers),
            sources_searched=["local"],
            local_count=len(local_candidates),
            openalex_count=0,
            eligible_local_count=len(converted_papers),
            reranked_count=len(converted_papers) if normalized_mode == "hybrid" else 0,
            deduplicated_count=0,
            warnings=[],
            papers=converted_papers,
        )
