import pytest
from app.models.paper import Paper
from app.services.retrieval import (
    FieldAwareBM25Index,
    SingleFieldBM25,
    execute_keyword_retrieval,
    invalidate_bm25_index,
    get_or_build_bm25_index,
    tokenize_query,
    normalize_text
)


def _create_test_paper(paper_id: int, title: str, abstract: str = "", keywords: str = "", year: int = 2024) -> Paper:
    return Paper(
        id=paper_id,
        title=title,
        abstract=abstract,
        keywords=keywords,
        publication_year=year,
        source="arxiv",
        authors="Test Author"
    )


def test_bm25_single_field_scoring():
    corpus = [
        ["transformer", "models", "vision"],
        ["graph", "neural", "networks"],
        ["transformer", "attention", "mechanism", "transformer"]
    ]
    bm25 = SingleFieldBM25(corpus)
    scores = bm25.score_query(["transformer"])
    assert len(scores) == 2
    assert 0 in scores and 2 in scores
    assert 1 not in scores
    # Doc 2 has two occurrences of transformer, but BM25 saturates cleanly
    assert scores[2] > scores[0]


def test_bm25_title_weighting_outranks_abstract_only():
    # Paper 1 has term in title
    p1 = _create_test_paper(1, title="Graph Neural Networks Research", abstract="Various machine learning topics.")
    # Paper 2 has term in abstract only
    p2 = _create_test_paper(2, title="General Deep Learning", abstract="Studying graph neural networks in applications.")

    index = FieldAwareBM25Index([p1, p2])
    results = index.search("graph neural networks", top_k=2)

    assert len(results) == 2
    # Title match with weight 3.5 should rank above abstract match with weight 1.0
    assert results[0].id == 1
    assert results[1].id == 2
    assert results[0].relevance_score > results[1].relevance_score


def test_bm25_exact_phrase_boost():
    # Paper 1 has words scattered
    p1 = _create_test_paper(1, title="Classification of images using deep models", abstract="Text")
    # Paper 2 has exact phrase "image classification" in title
    p2 = _create_test_paper(2, title="Deep Learning for Image Classification", abstract="Text")

    index = FieldAwareBM25Index([p1, p2])
    results = index.search("image classification", top_k=2)

    assert len(results) == 2
    # Exact phrase boost in title should give Paper 2 higher score
    assert results[0].id == 2
    assert results[0].relevance_score > results[1].relevance_score


def test_bm25_missing_optional_fields_no_crash():
    p1 = _create_test_paper(1, title="Minimal Paper", abstract=None, keywords=None)
    p2 = _create_test_paper(2, title="Paper with abstract", abstract="Detailed description", keywords=None)

    index = FieldAwareBM25Index([p1, p2])
    results = index.search("minimal", top_k=5)
    assert len(results) == 1
    assert results[0].id == 1


def test_bm25_empty_and_stopword_queries():
    p1 = _create_test_paper(1, title="Attention is all you need", abstract="Transformer architecture.")
    index = FieldAwareBM25Index([p1])

    # Empty query returns empty list
    assert index.search("", top_k=5) == []
    assert index.search("    ", top_k=5) == []

    # Stopword-only query: fallback preserves stopwords rather than dropping to empty
    results = index.search("all you need", top_k=5)
    assert len(results) == 1
    assert results[0].id == 1


def test_bm25_index_caching_and_invalidation():
    invalidate_bm25_index()
    p1 = _create_test_paper(1, "Deep Learning")
    p2 = _create_test_paper(2, "Quantum Computing")

    papers = [p1, p2]
    idx1 = get_or_build_bm25_index(papers)
    idx2 = get_or_build_bm25_index(papers)
    assert idx1 is idx2  # Cached instance returned

    invalidate_bm25_index()
    idx3 = get_or_build_bm25_index(papers)
    assert idx3 is not idx1  # Rebuilt after invalidation


def test_bm25_deterministic_tie_breaking():
    # Two papers with identical title and abstract
    p1 = _create_test_paper(10, title="Neural Networks", year=2024)
    p2 = _create_test_paper(20, title="Neural Networks", year=2024)

    results = execute_keyword_retrieval([p2, p1], "neural networks", top_k=5)
    assert len(results) == 2
    # Scores are equal, years are equal -> tie breaker by paper.id ascending (10 then 20)
    assert results[0].id == 10
    assert results[1].id == 20
