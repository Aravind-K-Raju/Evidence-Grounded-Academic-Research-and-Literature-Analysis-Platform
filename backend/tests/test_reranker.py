from unittest.mock import MagicMock
import numpy as np
import pytest

from app.models.paper import Paper
from app.services.reranker import RerankerService, build_reranker_document_text
from app.services.hybrid_retrieval import HybridSearchResult, HybridRetrievalService


def _create_paper(paper_id: int, title: str, abstract: str = "", keywords: str = "") -> Paper:
    return Paper(
        id=paper_id,
        title=title,
        abstract=abstract,
        keywords=keywords,
        publication_year=2024
    )


def test_build_reranker_document_text():
    p1 = _create_paper(1, "Deep Learning for Vision", "An empirical study of vision models.", "cs.CV, cs.AI")
    text1 = build_reranker_document_text(p1)
    assert "Title: Deep Learning for Vision" in text1
    assert "Keywords: cs.CV, cs.AI" in text1
    assert "Abstract: An empirical study of vision models." in text1

    # Missing abstract and keywords
    p2 = _create_paper(2, "Minimal Paper", "", "")
    text2 = build_reranker_document_text(p2)
    assert text2 == "Title: Minimal Paper"


def test_build_reranker_document_text_prioritizes_title_and_abstract_over_long_keywords():
    long_kw = ", ".join([f"keyword_{i}" for i in range(15)])
    p = _create_paper(
        3,
        "Statutory Clause Accessibility",
        "Addresses retrieving legal obligations when users lack exact statutory terminology.",
        long_kw,
    )
    text = build_reranker_document_text(p)
    title_pos = text.index("Title:")
    abstract_pos = text.index("Abstract:")
    keywords_pos = text.index("Keywords:")
    assert title_pos < abstract_pos < keywords_pos
    assert "keyword_0" in text
    assert "keyword_14" not in text


def test_reranker_service_mocked_scoring():
    service = RerankerService(lazy_load=True, batch_size=2)
    mock_model = MagicMock()
    mock_model.predict.return_value = np.array([0.8234, -1.2456, 3.8912], dtype=np.float32)
    service._model = mock_model

    papers = [
        _create_paper(1, "Paper 1"),
        _create_paper(2, "Paper 2"),
        _create_paper(3, "Paper 3")
    ]

    scores = service.rerank_pairs("machine learning", papers)
    assert len(scores) == 3
    assert scores[0] == pytest.approx(0.8234, 1e-4)
    assert scores[1] == pytest.approx(-1.2456, 1e-4)
    assert scores[2] == pytest.approx(3.8912, 1e-4)

    # Empty list
    assert service.rerank_pairs("query", []) == []


def test_hybrid_service_with_mocked_reranker():
    mock_semantic = MagicMock()
    mock_semantic.validate_query.return_value = "graph neural networks"
    # Return 2 semantic candidates
    mock_semantic.search_semantic.return_value = []

    mock_reranker = MagicMock()
    # Reranker reverses the RRF order: Paper 10 gets 2.5, Paper 20 gets 5.0
    mock_reranker.rerank_pairs.return_value = [2.5, 5.0]

    service = HybridRetrievalService(
        semantic_service=mock_semantic,
        reranker_service=mock_reranker,
        reranker_pool_size=10
    )

    mock_db = MagicMock()
    p10 = _create_paper(10, "Paper 10")
    p20 = _create_paper(20, "Paper 20")
    mock_db.query.return_value.all.return_value = [p10, p20]

    # Mock lexical retrieval
    from app.schemas.paper import PaperSearchResult
    lex_res = [
        PaperSearchResult(id=10, title="Paper 10", relevance_score=10.0),
        PaperSearchResult(id=20, title="Paper 20", relevance_score=5.0),
    ]

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr("app.services.hybrid_retrieval.execute_keyword_retrieval", lambda **kw: lex_res)
        results = service.search_hybrid(db=mock_db, query="graph neural networks", top_k=2, rerank=True)

    assert len(results) == 2
    # Paper 20 has higher reranker_score (5.0 vs 2.5) so it must rank #1
    assert results[0].id == 20
    assert results[0].reranker_score == 5.0
    assert results[1].id == 10
    assert results[1].reranker_score == 2.5


def test_reranker_tie_breaking():
    # If reranker scores are identical, tie break by hybrid_score descending
    item1 = HybridSearchResult(
        paper=_create_paper(10, "Paper 10"),
        hybrid_score=0.032,
        reranker_score=1.5
    )
    item2 = HybridSearchResult(
        paper=_create_paper(20, "Paper 20"),
        hybrid_score=0.016,
        reranker_score=1.5
    )

    candidates = [item2, item1]
    candidates.sort(
        key=lambda item: (
            -(item.reranker_score if item.reranker_score is not None else -999999.0),
            -item.hybrid_score,
            item.paper.id
        )
    )

    assert candidates[0].id == 10  # higher hybrid score wins tie
    assert candidates[1].id == 20
