import math
import pytest
from unittest.mock import MagicMock

from app.models.paper import Paper
from app.schemas.paper import PaperSearchResult
from app.schemas.research_input import ResearchInput, ResearchInputType
from app.database.connection import SessionLocal
from app.services.hybrid_retrieval import (
    HybridRetrievalService,
    HybridSearchResult,
    compute_candidate_pool_size,
    fuse_rankings_rrf,
    DEFAULT_RRF_K,
    DEFAULT_LEXICAL_WEIGHT,
    DEFAULT_SEMANTIC_WEIGHT
)


def _make_search_result(
    paper_id: int,
    title: str = "Test Title",
    relevance_score: float = 10.0,
    semantic_score: float = None,
    snippet: str = "Test snippet"
) -> PaperSearchResult:
    return PaperSearchResult(
        id=paper_id,
        title=title,
        relevance_score=relevance_score,
        semantic_score=semantic_score,
        abstract_snippet=snippet,
        publication_year=2024
    )


# ==============================================================================
# 1. Candidate Pool Size Calculation Tests
# ==============================================================================

def test_compute_candidate_pool_size():
    # top_k = 5 -> max(20, 5 * 4) = 20
    assert compute_candidate_pool_size(5) == 20
    # top_k = 10 -> max(20, 10 * 4) = 40
    assert compute_candidate_pool_size(10) == 40
    # top_k = 1 -> max(20, 1 * 4) = 20
    assert compute_candidate_pool_size(1) == 20
    # top_k = 3 -> max(20, 3 * 4) = 20
    assert compute_candidate_pool_size(3) == 20
    # top_k = 15 -> max(20, 15 * 4) = 60
    assert compute_candidate_pool_size(15) == 60

    with pytest.raises(ValueError, match="top_k must be at least 1"):
        compute_candidate_pool_size(0)

    with pytest.raises(ValueError, match="top_k must be at least 1"):
        compute_candidate_pool_size(-5)


# ==============================================================================
# 2. Reciprocal Rank Fusion (RRF) Unit Tests with Mocked Inputs
# ==============================================================================

def test_rrf_paper_appearing_in_both_lists():
    # Paper 10: Lexical Rank 1, Semantic Rank 2
    # Paper 20: Lexical Rank 2, Semantic Rank 1
    lexical = [
        _make_search_result(10, "Paper 10", relevance_score=35.0),
        _make_search_result(20, "Paper 20", relevance_score=20.0),
    ]
    semantic = [
        _make_search_result(20, "Paper 20", relevance_score=0.85, semantic_score=0.85),
        _make_search_result(10, "Paper 10", relevance_score=0.75, semantic_score=0.75),
    ]

    results = fuse_rankings_rrf(lexical, semantic, k=60, lexical_weight=1.0, semantic_weight=1.0)

    assert len(results) == 2

    # Paper 10: 1/(60+1) + 1/(60+2) = 1/61 + 1/62
    expected_score = round(1.0 / 61.0 + 1.0 / 62.0, 6)

    # Both have the same score, so tie-breaker picks lower ID first (10 before 20)
    assert results[0].id == 10
    assert results[0].lexical_rank == 1
    assert results[0].semantic_rank == 2
    assert results[0].hybrid_score == expected_score
    assert results[0].lexical_score == 35.0
    assert results[0].semantic_score == 0.75

    assert results[1].id == 20
    assert results[1].lexical_rank == 2
    assert results[1].semantic_rank == 1
    assert results[1].hybrid_score == expected_score
    assert results[1].lexical_score == 20.0
    assert results[1].semantic_score == 0.85


def test_rrf_paper_only_in_lexical():
    lexical = [
        _make_search_result(101, "Lexical Only Paper", relevance_score=40.0),
    ]
    semantic = []

    results = fuse_rankings_rrf(lexical, semantic, k=60)
    assert len(results) == 1

    item = results[0]
    assert item.id == 101
    assert item.lexical_rank == 1
    assert item.semantic_rank is None
    assert item.lexical_score == 40.0
    assert item.semantic_score is None

    expected_score = round(1.0 / (60 + 1), 6)
    assert item.hybrid_score == expected_score


def test_rrf_paper_only_in_semantic():
    lexical = []
    semantic = [
        _make_search_result(202, "Semantic Only Paper", relevance_score=0.68, semantic_score=0.68),
    ]

    results = fuse_rankings_rrf(lexical, semantic, k=60)
    assert len(results) == 1

    item = results[0]
    assert item.id == 202
    assert item.lexical_rank is None
    assert item.semantic_rank == 1
    assert item.lexical_score is None
    assert item.semantic_score == 0.68

    expected_score = round(1.0 / (60 + 1), 6)
    assert item.hybrid_score == expected_score


def test_rrf_constants_and_custom_weights():
    lexical = [_make_search_result(1, "P1")]
    semantic = [_make_search_result(1, "P1", relevance_score=0.5, semantic_score=0.5)]

    # Custom k=20, lexical_weight=2.0, semantic_weight=0.5
    results = fuse_rankings_rrf(
        lexical,
        semantic,
        k=20,
        lexical_weight=2.0,
        semantic_weight=0.5
    )
    assert len(results) == 1
    expected = round((2.0 / (20 + 1)) + (0.5 / (20 + 1)), 6)
    assert results[0].hybrid_score == expected


def test_rrf_descending_ranking():
    lexical = [
        _make_search_result(1, "P1"),  # Lex 1 -> 1/61
        _make_search_result(2, "P2"),  # Lex 2 -> 1/62
        _make_search_result(3, "P3"),  # Lex 3 -> 1/63
    ]
    semantic = [
        _make_search_result(1, "P1"),  # Sem 1 -> 1/61 (Total: 1/61 + 1/61)
        _make_search_result(4, "P4"),  # Sem 2 -> 1/62 (Total: 1/62)
    ]

    results = fuse_rankings_rrf(lexical, semantic, k=60)

    # Expected order:
    # 1. P1: 1/61 + 1/61 = 0.032787
    # 2. P2: 1/62 = 0.016129 (tied with P4: 1/62, but P2.id < P4.id)
    # 3. P4: 1/62 = 0.016129
    # 4. P3: 1/63 = 0.015873
    assert len(results) == 4
    assert [r.id for r in results] == [1, 2, 4, 3]
    scores = [r.hybrid_score for r in results]
    assert scores == sorted(scores, reverse=True)


def test_rrf_deterministic_tie_breaking():
    # P30 and P10 have exact same ranks and scores in separate lists
    lexical = [_make_search_result(30, "P30")]  # Lex 1
    semantic = [_make_search_result(10, "P10", relevance_score=0.9, semantic_score=0.9)]  # Sem 1

    results = fuse_rankings_rrf(lexical, semantic, k=60)
    assert len(results) == 2
    # Both have score 1/61. Tie breaker must order by ID ascending: 10 then 30
    assert results[0].id == 10
    assert results[1].id == 30


def test_rrf_top_k_truncation():
    lexical = [_make_search_result(i, f"P{i}") for i in range(1, 21)]
    semantic = [_make_search_result(i, f"P{i}", relevance_score=0.5, semantic_score=0.5) for i in range(21, 41)]

    results = fuse_rankings_rrf(lexical, semantic, k=60, top_k=5)
    assert len(results) == 5


# ==============================================================================
# 3. Service Query Validation & Error Handling Tests
# ==============================================================================

def test_hybrid_service_invalid_top_k():
    service = HybridRetrievalService()
    mock_db = MagicMock()

    with pytest.raises(ValueError, match="top_k must be at least 1"):
        service.search_hybrid(db=mock_db, query="valid query", top_k=0)

    with pytest.raises(ValueError, match="top_k must be at least 1"):
        service.search_hybrid(db=mock_db, query="valid query", top_k=-1)


def test_hybrid_service_invalid_queries():
    service = HybridRetrievalService()
    mock_db = MagicMock()

    with pytest.raises(ValueError, match="cannot be empty or whitespace only"):
        service.search_hybrid(db=mock_db, query="")

    with pytest.raises(ValueError, match="cannot be empty or whitespace only"):
        service.search_hybrid(db=mock_db, query="   \n\t  ")

    with pytest.raises(ValueError, match="Query length exceeds maximum limit"):
        service.search_hybrid(db=mock_db, query="query " * 1100)


# ==============================================================================
# 4. Real Corpus Integration Test
# ==============================================================================

def test_hybrid_retrieval_real_corpus():
    """
    Integration test against the 1,350-paper corpus in MySQL and the FAISS index.
    Verifies that HybridRetrievalService produces valid, consistent RRF rankings.
    """
    db = SessionLocal()
    try:
        service = HybridRetrievalService()
        query = "graph neural networks for node classification"
        top_k = 5

        results = service.search_hybrid(db=db, query=query, top_k=top_k)

        # 1. Non-empty results
        assert len(results) > 0
        assert len(results) <= top_k

        # 2. No duplicate paper IDs
        paper_ids = [r.id for r in results]
        assert len(paper_ids) == len(set(paper_ids))

        # 3. Finite scores and descending reranker score ordering
        scores = [r.hybrid_score for r in results]
        assert all(math.isfinite(s) and s > 0 for s in scores)
        reranker_scores = [r.reranker_score for r in results]
        assert all(math.isfinite(s) for s in reranker_scores)
        assert reranker_scores == sorted(reranker_scores, reverse=True)

        # 4. Rank consistency: every result must have at least one rank
        for item in results:
            assert item.lexical_rank is not None or item.semantic_rank is not None
            if item.lexical_rank is not None:
                assert item.lexical_rank >= 1
            if item.semantic_rank is not None:
                assert item.semantic_rank >= 1

            # Verify paper data integrity
            assert item.title is not None
            assert item.id in paper_ids

            # Recalculate RRF score independently to verify mathematics
            expected_rrf = 0.0
            if item.lexical_rank is not None:
                expected_rrf += 1.0 / (60 + item.lexical_rank)
            if item.semantic_rank is not None:
                expected_rrf += 1.0 / (60 + item.semantic_rank)
            assert item.hybrid_score == round(expected_rrf, 6)

    finally:
        db.close()


# ==============================================================================
# 5. PaperService Routing Mode Tests (Mocked)
# ==============================================================================

def test_paper_service_routing_modes(monkeypatch):
    from app.services.paper_service import PaperService

    mock_db = MagicMock()
    service = PaperService(mock_db)

    # 1. Lexical routing
    mock_lexical = MagicMock(return_value=[_make_search_result(1, "Lexical Result")])
    monkeypatch.setattr("app.services.paper_service.execute_keyword_retrieval", mock_lexical)
    mock_db.query.return_value.all.return_value = [Paper(id=1, title="Lexical Result")]

    lex_res = service.search_papers("test query", top_k=5, mode="lexical")
    assert len(lex_res) == 1
    mock_lexical.assert_called_once()

    # 2. Semantic routing
    mock_semantic = MagicMock(return_value=[_make_search_result(2, "Semantic Result", relevance_score=0.8)])
    monkeypatch.setattr("app.services.paper_service.execute_semantic_retrieval", mock_semantic)

    sem_res = service.search_papers("test query", top_k=5, mode="semantic")
    assert len(sem_res) == 1
    mock_semantic.assert_called_once()
    assert sem_res[0].semantic_score == 0.8

    # 3. Hybrid routing
    mock_hybrid_service = MagicMock()
    mock_hybrid_res = HybridSearchResult(
        paper=Paper(id=3, title="Hybrid Result"),
        hybrid_score=0.032,
        lexical_rank=1,
        semantic_rank=2
    )
    mock_hybrid_service.search_hybrid.return_value = [mock_hybrid_res]
    monkeypatch.setattr("app.services.paper_service.get_hybrid_retrieval_service", lambda: mock_hybrid_service)

    hyb_res = service.search_papers("test query", top_k=5, mode="hybrid")
    assert len(hyb_res) == 1
    assert hyb_res[0].id == 3
    assert hyb_res[0].hybrid_score == 0.032
    assert hyb_res[0].lexical_rank == 1
    assert hyb_res[0].semantic_rank == 2
    mock_hybrid_service.search_hybrid.assert_called_once()

