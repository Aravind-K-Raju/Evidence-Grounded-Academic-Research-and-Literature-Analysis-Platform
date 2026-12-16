"""
Hybrid Retrieval Service combining Lexical (Keyword) and Dense Semantic Retrieval
using Reciprocal Rank Fusion (RRF).

Architecture & Theory:
----------------------
1. Why raw scores are not directly added:
   - Lexical scoring (BM25 / field-weighted term counts) yields unbounded positive scores
     (e.g., 1.0 to 100.0+) representing term frequency and field matches.
   - Semantic scoring (Sentence-Transformers + FAISS IndexFlatIP) yields normalized
     cosine similarities in [-1.0, 1.0] (typically 0.30 to 0.70 for relevant academic papers).
   - Directly adding these raw values would cause lexical scores to completely dominate
     semantic similarity by 50x-100x without well-calibrated scaling.

2. What Reciprocal Rank Fusion (RRF) does:
   - RRF transforms heterogeneous score distributions into rank positions r (1-based),
     calculating a reciprocal score contribution:
         contribution = weight / (k + rank)
   - This provides robust, parameter-insensitive rank aggregation without requiring
     complex cross-model score normalization or training data.

3. Why k = 60 is used:
   - k = 60 is the standard empirical constant established by Cormack, Clarke, and Büttcher
     (SIGIR 2009). It dampens the high-rank advantage and smoothly rewards items appearing
     near the top of multiple independent retrieval channels.

4. Hybrid Score Meaning:
   - `hybrid_score` represents a pure RRF fusion score. It is neither a cosine similarity
     nor a raw keyword match score.
"""

from dataclasses import dataclass
import logging
from typing import Dict, List, Optional, Union
from sqlalchemy.orm import Session
from app.core.config import (
    DEFAULT_RRF_K,
    DEFAULT_LEXICAL_WEIGHT,
    DEFAULT_SEMANTIC_WEIGHT,
    MIN_CANDIDATE_POOL_SIZE,
    CANDIDATE_POOL_MULTIPLIER,
    DEFAULT_RERANKER_POOL_SIZE
)
from app.models.paper import Paper
from app.schemas.paper import PaperSearchResult
from app.schemas.research_input import ResearchInput
from app.services.retrieval import execute_keyword_retrieval
from app.services.semantic_retrieval import (
    SemanticRetrievalService,
    get_semantic_retrieval_service
)
from app.services.reranker import (
    RerankerService,
    get_reranker_service
)
from app.services.input_processor import process_research_input

logger = logging.getLogger(__name__)


@dataclass
class HybridSearchResult:
    """
    Data model representing a candidate paper ranked via Reciprocal Rank Fusion
    and optionally reranked via a cross-encoder model.
    """
    paper: Paper
    hybrid_score: float
    lexical_rank: Optional[int] = None
    semantic_rank: Optional[int] = None
    lexical_score: Optional[float] = None
    semantic_score: Optional[float] = None
    reranker_score: Optional[float] = None
    abstract_snippet: Optional[str] = None

    @property
    def id(self) -> int:
        return self.paper.id

    @property
    def title(self) -> str:
        return self.paper.title

    @property
    def authors(self) -> Optional[str]:
        return self.paper.authors

    @property
    def abstract(self) -> Optional[str]:
        return self.paper.abstract

    @property
    def publication_year(self) -> Optional[int]:
        return self.paper.publication_year

    @property
    def venue(self) -> Optional[str]:
        return self.paper.venue

    @property
    def doi(self) -> Optional[str]:
        return self.paper.doi

    @property
    def url(self) -> Optional[str]:
        return self.paper.url

    @property
    def keywords(self) -> Optional[str]:
        return self.paper.keywords


def compute_candidate_pool_size(top_k: int) -> int:
    """
    Calculates the candidate pool size for each retrieval channel.
    For requested top_k = N, candidate_k = max(20, N * 4).
    """
    if top_k < 1:
        raise ValueError("top_k must be at least 1")
    return max(MIN_CANDIDATE_POOL_SIZE, top_k * CANDIDATE_POOL_MULTIPLIER)


def fuse_rankings_rrf(
    lexical_results: List[PaperSearchResult],
    semantic_results: List[PaperSearchResult],
    paper_lookup: Optional[Dict[int, Paper]] = None,
    k: int = DEFAULT_RRF_K,
    lexical_weight: float = DEFAULT_LEXICAL_WEIGHT,
    semantic_weight: float = DEFAULT_SEMANTIC_WEIGHT,
    top_k: Optional[int] = None
) -> List[HybridSearchResult]:
    """
    Combines ranked results from lexical and semantic retrieval channels using
    Reciprocal Rank Fusion (RRF).

    Ranks are 1-based (1, 2, ...).
    For each paper p:
        hybrid_score(p) = (lexical_weight / (k + lexical_rank)) + (semantic_weight / (k + semantic_rank))
    If a paper is absent from a channel, that channel contributes 0.0 and its rank is None.

    Deterministic tie-breaking:
        1. hybrid_score descending (higher score first)
        2. paper ID ascending (lower ID first)
    """
    # Map paper ID to candidate aggregation state
    # entry format: {
    #     "paper": Paper,
    #     "lexical_rank": int | None,
    #     "semantic_rank": int | None,
    #     "lexical_score": float | None,
    #     "semantic_score": float | None,
    #     "abstract_snippet": str | None,
    # }
    candidates: Dict[int, Dict] = {}

    # 1. Process Lexical Candidates (1-based ranking)
    for rank_idx, item in enumerate(lexical_results, start=1):
        paper_id = item.id
        paper_obj = paper_lookup.get(paper_id) if paper_lookup else None
        if paper_obj is None:
            # Reconstruct fallback Paper object if lookup not provided
            paper_obj = Paper(
                id=item.id,
                source=item.source,
                external_id=item.external_id,
                title=item.title,
                authors=item.authors,
                abstract=item.abstract,
                publication_year=item.publication_year,
                venue=item.venue,
                doi=item.doi,
                url=item.url,
                keywords=item.keywords,
                created_at=item.created_at
            )

        candidates[paper_id] = {
            "paper": paper_obj,
            "lexical_rank": rank_idx,
            "semantic_rank": None,
            "lexical_score": item.relevance_score,
            "semantic_score": None,
            "abstract_snippet": item.abstract_snippet
        }

    # 2. Process Semantic Candidates (1-based ranking)
    for rank_idx, item in enumerate(semantic_results, start=1):
        paper_id = item.id
        if paper_id in candidates:
            # Paper exists in both retrieval lists
            candidates[paper_id]["semantic_rank"] = rank_idx
            candidates[paper_id]["semantic_score"] = item.semantic_score if item.semantic_score is not None else item.relevance_score
            if not candidates[paper_id]["abstract_snippet"] and item.abstract_snippet:
                candidates[paper_id]["abstract_snippet"] = item.abstract_snippet
        else:
            # Paper only exists in semantic results
            paper_obj = paper_lookup.get(paper_id) if paper_lookup else None
            if paper_obj is None:
                paper_obj = Paper(
                    id=item.id,
                    source=item.source,
                    external_id=item.external_id,
                    title=item.title,
                    authors=item.authors,
                    abstract=item.abstract,
                    publication_year=item.publication_year,
                    venue=item.venue,
                    doi=item.doi,
                    url=item.url,
                    keywords=item.keywords,
                    created_at=item.created_at
                )

            candidates[paper_id] = {
                "paper": paper_obj,
                "lexical_rank": None,
                "semantic_rank": rank_idx,
                "lexical_score": None,
                "semantic_score": item.semantic_score if item.semantic_score is not None else item.relevance_score,
                "abstract_snippet": item.abstract_snippet
            }

    # 3. Calculate RRF Hybrid Score for each candidate
    fused_list: List[HybridSearchResult] = []
    for paper_id, data in candidates.items():
        score = 0.0
        if data["lexical_rank"] is not None:
            score += lexical_weight / (k + data["lexical_rank"])
        if data["semantic_rank"] is not None:
            score += semantic_weight / (k + data["semantic_rank"])

        result_item = HybridSearchResult(
            paper=data["paper"],
            hybrid_score=round(score, 6),
            lexical_rank=data["lexical_rank"],
            semantic_rank=data["semantic_rank"],
            lexical_score=data["lexical_score"],
            semantic_score=data["semantic_score"],
            abstract_snippet=data["abstract_snippet"]
        )
        fused_list.append(result_item)

    # 4. Deterministic sorting: hybrid_score descending, paper ID ascending
    fused_list.sort(key=lambda item: (-item.hybrid_score, item.paper.id))

    # 5. Truncate to top_k
    if top_k is not None and top_k > 0:
        return fused_list[:top_k]

    return fused_list


class HybridRetrievalService:
    """
    Orchestration service for Hybrid (Lexical + Dense Semantic) retrieval.
    Executes lexical and semantic candidate generation, fuses candidates via RRF,
    and applies cross-encoder reranking (BAAI/bge-reranker-base) to return top-k results.
    """

    def __init__(
        self,
        semantic_service: Optional[SemanticRetrievalService] = None,
        reranker_service: Optional[RerankerService] = None,
        rrf_k: int = DEFAULT_RRF_K,
        lexical_weight: float = DEFAULT_LEXICAL_WEIGHT,
        semantic_weight: float = DEFAULT_SEMANTIC_WEIGHT,
        reranker_pool_size: int = DEFAULT_RERANKER_POOL_SIZE
    ):
        self.semantic_service = semantic_service or get_semantic_retrieval_service()
        self.reranker_service = reranker_service or get_reranker_service()
        self.rrf_k = rrf_k
        self.lexical_weight = lexical_weight
        self.semantic_weight = semantic_weight
        self.reranker_pool_size = reranker_pool_size

    def search_hybrid(
        self,
        db: Session,
        query: Union[ResearchInput, str],
        top_k: int = 5,
        candidate_k: Optional[int] = None,
        rerank: bool = True,
        rerank_query: Optional[str] = None,
    ) -> List[HybridSearchResult]:
        """
        Executes end-to-end hybrid retrieval:
        1. Validates query text using existing validation constraints.
        2. Computes candidate pool size: max(20, top_k * 4, reranker_pool_size).
        3. Retrieves lexical candidates using BM25.
        4. Retrieves semantic candidates using BGE-base + FAISS.
        5. Fuses candidates using Reciprocal Rank Fusion (RRF).
        6. Reranks fused candidates using BAAI/bge-reranker-base cross-encoder (if rerank=True).
        7. Returns top_k reranked results with deterministic tie-breaking.
        """
        if top_k < 1:
            raise ValueError("top_k must be at least 1")

        # Step 1: Validate query via semantic service to preserve exact length/whitespace rules
        cleaned_query_text = self.semantic_service.validate_query(query)
        if isinstance(query, ResearchInput):
            research_input = query
        else:
            research_input = process_research_input(cleaned_query_text)

        # Step 2: Determine candidate pool size
        rerank_pool = max(self.reranker_pool_size, top_k) if rerank else top_k
        base_pool = compute_candidate_pool_size(top_k)
        pool_size = candidate_k if candidate_k is not None else max(base_pool, rerank_pool)

        # Step 3: Fetch all papers for lexical channel (cached lookup avoids duplicate DB fetches)
        all_papers = db.query(Paper).all()
        paper_lookup = {p.id: p for p in all_papers}

        # Step 4: Execute Lexical Candidate Generation
        lexical_candidates = execute_keyword_retrieval(
            papers=all_papers,
            query=research_input,
            top_k=pool_size
        )

        # Step 5: Execute Semantic Candidate Generation
        semantic_candidates = self.semantic_service.search_semantic(
            db=db,
            query=research_input,
            top_k=pool_size
        )

        # Step 6: Reciprocal Rank Fusion
        fused_results = fuse_rankings_rrf(
            lexical_results=lexical_candidates,
            semantic_results=semantic_candidates,
            paper_lookup=paper_lookup,
            k=self.rrf_k,
            lexical_weight=self.lexical_weight,
            semantic_weight=self.semantic_weight,
            top_k=rerank_pool if rerank else top_k
        )

        if not rerank or not fused_results:
            return fused_results[:top_k]

        # Step 7: Cross-Encoder Reranking
        candidates_to_rerank = fused_results[:rerank_pool]
        papers_to_score = [item.paper for item in candidates_to_rerank]
        effective_rerank_query = (rerank_query or "").strip() or cleaned_query_text
        reranker_scores = self.reranker_service.rerank_pairs(
            query=effective_rerank_query,
            papers=papers_to_score
        )

        for item, r_score in zip(candidates_to_rerank, reranker_scores):
            item.reranker_score = round(r_score, 6)

        # Deterministic sorting:
        # 1. reranker_score descending
        # 2. hybrid_score descending
        # 3. paper.id ascending
        candidates_to_rerank.sort(
            key=lambda item: (
                -(item.reranker_score if item.reranker_score is not None else -999999.0),
                -item.hybrid_score,
                item.paper.id
            )
        )

        return candidates_to_rerank[:top_k]


# Module-level singleton instance for convenient access
_hybrid_service_instance: Optional[HybridRetrievalService] = None


def get_hybrid_retrieval_service() -> HybridRetrievalService:
    global _hybrid_service_instance
    if _hybrid_service_instance is None:
        _hybrid_service_instance = HybridRetrievalService()
    return _hybrid_service_instance
