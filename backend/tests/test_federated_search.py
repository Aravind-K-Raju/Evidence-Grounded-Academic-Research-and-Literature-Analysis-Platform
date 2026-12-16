import time
import pytest
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient

from app.main import app
from app.models.paper import Paper
from app.schemas.federated import (
    FederatedPaperResult,
    FederatedSearchRequest,
    FederatedSearchResponse,
)
from app.schemas.openalex import LiveSearchResponse, OpenAlexPaperResult
from app.services.hybrid_retrieval import HybridSearchResult
from app.services.federated_deduplication import (
    normalize_doi,
    extract_arxiv_id,
    normalize_title,
    are_titles_matching,
    is_duplicate_pair,
    merge_duplicate_records,
    deduplicate_federated_candidates,
)
from app.services.openalex_cache import (
    OpenAlexInMemoryCache,
    make_cache_key,
)
from app.services.openalex_service import OpenAlexServiceError, OpenAlexTimeoutError
from app.services.federated_search_service import (
    FederatedSearchService,
    FederatedSearchError,
)

from app.database.connection import SessionLocal
from app.models.user import User
from app.services.auth.token import create_access_token
from app.services.auth.password import hash_password

client = TestClient(app)


@pytest.fixture(scope="session", autouse=True)
def setup_test_auth():
    """Ensure a valid test user exists and configure Bearer token headers on test client."""
    db = SessionLocal()
    user = db.query(User).filter(User.email == "federated_test_user@example.com").first()
    if not user:
        user = User(
            email="federated_test_user@example.com",
            password_hash=hash_password("FederatedPassword123!"),
            full_name="Federated Test User",
            is_active=True
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    token = create_access_token(user_id=user.id, email=user.email)
    client.headers = {"Authorization": f"Bearer {token}"}
    db.close()
    yield
    client.headers = {}



# ============================================================================
# 1. Deduplication Helper Unit Tests (DOI, arXiv, Title, Near-matches)
# ============================================================================

def test_normalize_doi():
    """Verify DOI normalization handles URL prefixes, case-insensitivity, and invalid values."""
    assert normalize_doi("https://doi.org/10.1000/182") == "10.1000/182"
    assert normalize_doi("http://dx.doi.org/10.1000/182") == "10.1000/182"
    assert normalize_doi("http://doi.org/10.1000/182") == "10.1000/182"
    assert normalize_doi("10.1000/182") == "10.1000/182"
    assert normalize_doi("  10.1000/ABC-DEF  ") == "10.1000/abc-def"

    # Invalid / missing DOIs
    assert normalize_doi(None) is None
    assert normalize_doi("") is None
    assert normalize_doi("none") is None
    assert normalize_doi("N/A") is None
    assert normalize_doi("not-a-doi") is None


def test_extract_arxiv_id():
    """Verify arXiv extraction from DOIs, URLs, and local external IDs with version stripping."""
    # From OpenAlex DOI
    assert extract_arxiv_id("https://doi.org/10.48550/arXiv.2312.10997") == "2312.10997"
    assert extract_arxiv_id("10.48550/arxiv.2312.10997v2") == "2312.10997"

    # From URLs
    assert extract_arxiv_id("http://arxiv.org/abs/2312.10997") == "2312.10997"
    assert extract_arxiv_id("https://arxiv.org/pdf/2305.06983v1") == "2305.06983"

    # From local external IDs
    assert extract_arxiv_id("2312.10997") == "2312.10997"
    assert extract_arxiv_id("2312.10997v3") == "2312.10997"
    assert extract_arxiv_id("arXiv:2312.10997") == "2312.10997"
    assert extract_arxiv_id("cs/0101001v2") == "cs/0101001"

    # Invalid / missing
    assert extract_arxiv_id(None) is None
    assert extract_arxiv_id("not-an-arxiv") is None


def test_title_matching_exact_and_fuzzy():
    """Verify title normalization catches identical papers with case/punctuation variance."""
    t1 = "Attention Is All You Need"
    t2 = "Attention is all you need!"
    assert are_titles_matching(t1, t2) is True

    t3 = "BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding"
    t4 = "BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding."
    assert are_titles_matching(t3, t4) is True


def test_near_matches_negative_tests():
    """Ensure distinct papers with similar titles are NOT merged (threshold >= 0.95)."""
    # Distinct papers in same subfield
    assert are_titles_matching(
        "Graph Neural Networks",
        "Graph Neural Networks for Social Recommendation"
    ) is False

    assert are_titles_matching(
        "Large Language Models in Medicine",
        "Large Language Models in Finance"
    ) is False

    assert are_titles_matching(
        "Active Retrieval Augmented Generation",
        "Corrective Retrieval Augmented Generation"
    ) is False

    assert are_titles_matching(
        "Benchmarking Graph Neural Networks",
        "Benchmarking Large Language Models in Retrieval-Augmented Generation"
    ) is False


def test_is_duplicate_pair_reasons():
    """Verify duplicate detection correctly identifies DOI, arXiv, and title matches."""
    # 1. DOI match
    p1 = FederatedPaperResult(title="Paper One", doi="10.1000/1", source="local", local_paper_id=1)
    p2 = FederatedPaperResult(title="Paper One Alt", doi="https://doi.org/10.1000/1", source="openalex", openalex_id="W1")
    is_dup, reason = is_duplicate_pair(p1, p2)
    assert is_dup is True
    assert "DOI" in reason

    # 2. arXiv ID match
    p3 = FederatedPaperResult(title="Preprint Alpha", source_url="http://arxiv.org/abs/2301.00001v1", source="local", local_paper_id=2)
    p4 = FederatedPaperResult(title="Preprint Alpha Revised", doi="10.48550/arXiv.2301.00001v2", source="openalex", openalex_id="W2")
    is_dup, reason = is_duplicate_pair(p3, p4)
    assert is_dup is True
    assert "arXiv" in reason

    # 3. Title match
    p5 = FederatedPaperResult(title="Self-Supervised Learning for Graph Representations", source="local", local_paper_id=3)
    p6 = FederatedPaperResult(title="Self-Supervised Learning for Graph Representations.", source="openalex", openalex_id="W3")
    is_dup, reason = is_duplicate_pair(p5, p6)
    assert is_dup is True
    assert "Title" in reason


def test_conflict_resolution_and_metadata_merging():
    """Verify conflict resolution preserves canonical local ID and backfills missing metadata."""
    local_p = FederatedPaperResult(
        title="Canonical Local Paper",
        abstract="Local abstract text.",
        authors="Alice Local",
        publication_year=2024,
        venue=None,  # Missing in local
        doi=None,    # Missing in local
        source="local",
        local_paper_id=101,
        openalex_id=None,
        citation_count=None,
    )

    openalex_p = FederatedPaperResult(
        title="Canonical Local Paper",
        abstract="OpenAlex abstract text.",
        authors="Alice Local, Bob Live",
        publication_year=2024,
        venue="NeurIPS 2024",
        doi="10.1234/neurips.2024.1",
        source="openalex",
        local_paper_id=None,
        openalex_id="W888",
        citation_count=52,
    )

    merged = merge_duplicate_records(local_p, openalex_p)

    # Local ID and title preserved
    assert merged.local_paper_id == 101
    assert merged.title == "Canonical Local Paper"
    assert merged.abstract == "Local abstract text."
    assert merged.source == "both"

    # OpenAlex ID and missing metadata backfilled
    assert merged.openalex_id == "W888"
    assert merged.venue == "NeurIPS 2024"
    assert merged.doi == "10.1234/neurips.2024.1"
    assert merged.citation_count == 52


# ============================================================================
# 2. In-Memory Cache Unit Tests
# ============================================================================

def test_openalex_in_memory_cache_hit_and_miss():
    """Verify cache stores successful responses and respects TTL."""
    cache = OpenAlexInMemoryCache(ttl_seconds=2, max_entries=5)
    key = make_cache_key("RAG", 10)

    # Cache miss
    assert cache.get(key) is None

    # Store
    sample_response = LiveSearchResponse(
        query="RAG",
        source="OpenAlex",
        result_count=1,
        limit=10,
        papers=[]
    )
    cache.set(key, sample_response)

    # Cache hit
    cached = cache.get(key)
    assert cached is not None
    assert cached.query == "RAG"

    # Wait for expiration
    time.sleep(2.1)
    assert cache.get(key) is None


def test_openalex_in_memory_cache_eviction():
    """Verify cache evicts oldest entry when max_entries is exceeded."""
    cache = OpenAlexInMemoryCache(ttl_seconds=60, max_entries=2)

    cache.set("k1", LiveSearchResponse(query="q1", source="OpenAlex", result_count=0, limit=10, papers=[]))
    time.sleep(0.01)
    cache.set("k2", LiveSearchResponse(query="q2", source="OpenAlex", result_count=0, limit=10, papers=[]))
    time.sleep(0.01)
    # Exceed capacity
    cache.set("k3", LiveSearchResponse(query="q3", source="OpenAlex", result_count=0, limit=10, papers=[]))

    assert len(cache) == 2
    assert cache.get("k1") is None  # Oldest evicted
    assert cache.get("k2") is not None
    assert cache.get("k3") is not None


# ============================================================================
# 3. Federated Search Service Mocked Unit Tests
# ============================================================================

def test_federated_search_combined_success():
    """Test federated search combining local and OpenAlex candidates with reranking."""
    mock_hybrid = MagicMock()
    mock_openalex = MagicMock()
    mock_reranker = MagicMock()

    # Local candidate
    local_paper = Paper(
        id=10,
        title="Local RAG Study",
        abstract="Local RAG abstract description.",
        authors="Researcher A",
        publication_year=2023,
        doi="10.1111/local.1",
        url="http://local.org/1",
        keywords="RAG, LLM",
        created_at=None
    )
    mock_hybrid.search_hybrid.return_value = [
        HybridSearchResult(paper=local_paper, hybrid_score=0.85)
    ]

    # OpenAlex candidate
    openalex_res = OpenAlexPaperResult(
        openalex_id="https://openalex.org/W999",
        title="Live OpenAlex RAG Advances",
        abstract="Live abstract text about RAG.",
        authors=["Researcher B"],
        authors_display="Researcher B",
        publication_year=2024,
        doi="10.2222/live.2",
        source_url="https://doi.org/10.2222/live.2",
        topics=["Information Retrieval"],
        keywords=["RAG"],
        citation_count=15,
        source="OpenAlex"
    )
    mock_openalex.search_works.return_value = LiveSearchResponse(
        query="RAG",
        source="OpenAlex",
        result_count=1,
        limit=10,
        papers=[openalex_res]
    )

    # Reranker returns scores: live paper scored higher
    mock_reranker.rerank_pairs.return_value = [1.2, 3.4]

    service = FederatedSearchService(
        hybrid_service=mock_hybrid,
        openalex_service=mock_openalex,
        reranker_service=mock_reranker
    )

    db = MagicMock()
    res = service.search_federated(db=db, query="RAG", limit=10)

    assert res.result_count == 2
    assert res.sources_searched == ["local", "openalex"]
    assert res.local_count == 1
    assert res.openalex_count == 1
    assert res.deduplicated_count == 0

    # Reranking order: paper with score 3.4 should be first
    assert res.papers[0].title == "Live OpenAlex RAG Advances"
    assert res.papers[0].reranker_score == 3.4
    assert res.papers[0].source == "openalex"
    assert res.papers[0].local_paper_id is None
    assert res.papers[0].openalex_id == "https://openalex.org/W999"

    assert res.papers[1].title == "Local RAG Study"
    assert res.papers[1].reranker_score == 1.2
    assert res.papers[1].source == "local"
    assert res.papers[1].local_paper_id == 10
    assert res.papers[1].openalex_id is None


def test_federated_search_local_only_fallback_on_openalex_failure():
    """Verify local results are returned when OpenAlex fails."""
    mock_hybrid = MagicMock()
    mock_openalex = MagicMock()
    mock_reranker = MagicMock()

    local_p = Paper(id=1, title="Local Only Paper", abstract="Abstract", created_at=None)
    mock_hybrid.search_hybrid.return_value = [HybridSearchResult(paper=local_p, hybrid_score=0.9)]
    mock_openalex.search_works.side_effect = OpenAlexTimeoutError("Request timed out")
    mock_reranker.rerank_pairs.return_value = [2.0]

    service = FederatedSearchService(
        hybrid_service=mock_hybrid,
        openalex_service=mock_openalex,
        reranker_service=mock_reranker
    )

    res = service.search_federated(db=MagicMock(), query="test query", limit=5)
    assert res.result_count == 1
    assert res.sources_searched == ["local"]
    assert res.local_count == 1
    assert res.openalex_count == 0
    assert len(res.warnings) == 1
    assert "OpenAlex live search was unavailable" in res.warnings[0]


def test_federated_search_openalex_only_fallback_on_local_failure():
    """Verify OpenAlex results are returned when local retrieval fails."""
    mock_hybrid = MagicMock()
    mock_openalex = MagicMock()
    mock_reranker = MagicMock()

    mock_hybrid.search_hybrid.side_effect = RuntimeError("Database connection pool exhausted")
    openalex_res = OpenAlexPaperResult(
        openalex_id="W1",
        title="Live Only Paper",
        abstract="Valid abstract with many words here.",
        source="OpenAlex"
    )
    mock_openalex.search_works.return_value = LiveSearchResponse(
        query="test query",
        source="OpenAlex",
        result_count=1,
        limit=5,
        papers=[openalex_res]
    )
    mock_reranker.rerank_pairs.return_value = [1.5]

    service = FederatedSearchService(
        hybrid_service=mock_hybrid,
        openalex_service=mock_openalex,
        reranker_service=mock_reranker
    )

    res = service.search_federated(db=MagicMock(), query="test query", limit=5)
    assert res.result_count == 1
    assert res.sources_searched == ["openalex"]
    assert res.local_count == 0
    assert res.openalex_count == 1
    assert len(res.warnings) == 1
    assert "Local corpus retrieval was temporarily unavailable" in res.warnings[0]


def test_federated_search_error_when_both_fail():
    """Verify FederatedSearchError is raised when both local and live sources fail."""
    mock_hybrid = MagicMock()
    mock_openalex = MagicMock()

    mock_hybrid.search_hybrid.side_effect = Exception("DB error")
    mock_openalex.search_works.side_effect = OpenAlexServiceError("API error")

    service = FederatedSearchService(
        hybrid_service=mock_hybrid,
        openalex_service=mock_openalex
    )

    with pytest.raises(FederatedSearchError) as exc_info:
        service.search_federated(db=MagicMock(), query="test", limit=5)

    assert "Both local corpus retrieval and OpenAlex live search failed" in exc_info.value.message


def test_federated_search_empty_response_when_both_succeed_with_zero():
    """Verify successful empty response when both sources return 0 candidates."""
    mock_hybrid = MagicMock()
    mock_openalex = MagicMock()

    mock_hybrid.search_hybrid.return_value = []
    mock_openalex.search_works.return_value = LiveSearchResponse(
        query="obscure term",
        source="OpenAlex",
        result_count=0,
        limit=5,
        papers=[]
    )

    service = FederatedSearchService(
        hybrid_service=mock_hybrid,
        openalex_service=mock_openalex
    )

    res = service.search_federated(db=MagicMock(), query="obscure term", limit=5)
    assert res.result_count == 0
    assert res.papers == []
    assert res.sources_searched == ["local", "openalex"]
    assert res.warnings == []


# ============================================================================
# 4. API Route Endpoint Mocked Integration Tests
# ============================================================================

def test_api_federated_search_request_validation():
    """Verify POST /api/search/federated rejects invalid inputs."""
    # Blank query
    resp = client.post("/api/search/federated", json={"query": "   ", "limit": 10})
    assert resp.status_code == 422

    # Limit out of bounds
    resp = client.post("/api/search/federated", json={"query": "test", "limit": 0})
    assert resp.status_code == 422

    resp = client.post("/api/search/federated", json={"query": "test", "limit": 55})
    assert resp.status_code == 422


from app.services.federated_search_service import get_federated_search_service
from app.services.auth.token import create_access_token


def test_api_federated_search_success_schema():
    """Verify POST /api/search/federated returns full FederatedSearchResponse schema using dependency override."""
    mock_service = MagicMock()
    mock_service.search_federated.return_value = FederatedSearchResponse(
        query="Retrieval-Augmented Generation",
        result_count=1,
        limit=10,
        sources_searched=["local", "openalex"],
        local_count=1,
        openalex_count=1,
        deduplicated_count=1,
        papers=[
            FederatedPaperResult(
                title="Active Retrieval Augmented Generation",
                abstract="Full abstract text.",
                authors="Jiang et al.",
                publication_year=2023,
                venue="EMNLP 2023",
                doi="10.18653/v1/2023.emnlp-main.495",
                source_url="https://doi.org/10.18653/v1/2023.emnlp-main.495",
                keywords="RAG, NLP",
                citation_count=480,
                source="both",
                local_paper_id=42,
                openalex_id="https://openalex.org/W4389519118",
                reranker_score=4.125
            )
        ]
    )
    app.dependency_overrides[get_federated_search_service] = lambda: mock_service

    try:
        payload = {"query": "Retrieval-Augmented Generation", "limit": 10}
        response = client.post("/api/search/federated", json=payload)

        assert response.status_code == 200
        data = response.json()
        assert data["query"] == "Retrieval-Augmented Generation"
        assert data["result_count"] == 1
        assert data["sources_searched"] == ["local", "openalex"]
        assert data["deduplicated_count"] == 1

        paper = data["papers"][0]
        assert paper["title"] == "Active Retrieval Augmented Generation"
        assert paper["source"] == "both"
        assert paper["local_paper_id"] == 42
        assert paper["openalex_id"] == "https://openalex.org/W4389519118"
        assert paper["reranker_score"] == 4.125
    finally:
        app.dependency_overrides.pop(get_federated_search_service, None)


def test_api_federated_search_both_fail_502():
    """Verify HTTP 502 error when both sources fail."""
    mock_service = MagicMock()
    mock_service.search_federated.side_effect = FederatedSearchError("Both sources failed", status_code=502)
    app.dependency_overrides[get_federated_search_service] = lambda: mock_service

    try:
        response = client.post("/api/search/federated", json={"query": "test query", "limit": 5})
        assert response.status_code == 502
        assert "Both sources failed" in response.json()["detail"]
    finally:
        app.dependency_overrides.pop(get_federated_search_service, None)


# ============================================================================
# 5. Regression Coverage for Existing /api/search Modes
# ============================================================================

def test_existing_search_modes_preserved():
    """Verify existing POST /api/search modes (lexical, semantic, hybrid) work with authentication."""
    # Lexical mode
    resp_lex = client.post("/api/search", json={"query": "transformer", "mode": "lexical", "top_k": 3})
    assert resp_lex.status_code == 200
    assert resp_lex.json()["mode"] == "lexical"

    # Semantic mode
    resp_sem = client.post("/api/search", json={"query": "transformer", "mode": "semantic", "top_k": 3})
    assert resp_sem.status_code == 200
    assert resp_sem.json()["mode"] == "semantic"

    # Hybrid mode
    resp_hyb = client.post("/api/search", json={"query": "transformer", "mode": "hybrid", "top_k": 3})
    assert resp_hyb.status_code == 200
    assert resp_hyb.json()["mode"] == "hybrid"


# ============================================================================
# 6. Candidate-Pool Fairness, Top-K > 30, and Rerank Query Tests
# ============================================================================

def test_federated_search_reranks_all_40_candidates_without_truncating_openalex_11_to_20():
    """
    With 20 local + 20 OpenAlex candidates and 0 duplicates, all 40 candidates must reach
    the cross-encoder so OpenAlex ranks 11-20 are never dropped before reranking.
    """
    mock_hybrid = MagicMock()
    mock_openalex = MagicMock()
    mock_reranker = MagicMock()

    local_results = [
        HybridSearchResult(
            paper=Paper(
                id=100 + i,
                title=f"Local Candidate {i}",
                abstract="Local abstract text.",
                doi=f"10.1000/local.{i}",
            ),
            hybrid_score=0.9 - i * 0.01,
        )
        for i in range(20)
    ]
    mock_hybrid.search_hybrid.return_value = local_results

    oa_results = [
        OpenAlexPaperResult(
            openalex_id=f"https://openalex.org/W{200 + i}",
            title=f"OpenAlex Candidate {i}",
            abstract="OpenAlex abstract text.",
            doi=f"https://doi.org/10.2000/oa.{i}",
            source="OpenAlex",
        )
        for i in range(20)
    ]
    mock_openalex.search_works.return_value = LiveSearchResponse(
        query="legal clause retrieval",
        source="OpenAlex",
        result_count=20,
        limit=20,
        papers=oa_results,
    )

    def _score_by_candidate(query, papers):
        # Score OpenAlex candidates 10..19 highest to verify they were not dropped
        scores = []
        for p in papers:
            if p.title.startswith("OpenAlex Candidate "):
                idx = int(p.title.split()[-1])
                scores.append(10.0 + idx if idx >= 10 else 1.0)
            else:
                scores.append(0.5)
        return scores

    mock_reranker.rerank_pairs.side_effect = _score_by_candidate

    service = FederatedSearchService(
        hybrid_service=mock_hybrid,
        openalex_service=mock_openalex,
        reranker_service=mock_reranker,
    )

    res = service.search_federated(db=MagicMock(), query="legal clause retrieval", limit=15)

    assert len(mock_reranker.rerank_pairs.call_args.kwargs["papers"]) == 40
    assert res.result_count == 15
    assert res.local_count == 20
    assert res.openalex_count == 20
    top_10_titles = [p.title for p in res.papers[:10]]
    assert "OpenAlex Candidate 19" in top_10_titles
    assert "OpenAlex Candidate 10" in top_10_titles


def test_federated_search_supports_top_k_above_30_and_balanced_capping():
    mock_hybrid = MagicMock()
    mock_openalex = MagicMock()
    mock_reranker = MagicMock()

    # 1. Top-K = 40 with 40 local + 40 OpenAlex -> all 80 eligible, 40 returned
    mock_hybrid.search_hybrid.return_value = [
        HybridSearchResult(
            paper=Paper(id=i + 1, title=f"Local Research Domain {i}", abstract="Abstract.", doi=f"10.1000/loc.{i}"),
            hybrid_score=0.5,
        )
        for i in range(40)
    ]
    mock_openalex.search_works.return_value = LiveSearchResponse(
        query="test",
        source="OpenAlex",
        result_count=40,
        limit=40,
        papers=[
            OpenAlexPaperResult(
                openalex_id=f"https://openalex.org/W{i}",
                title=f"OpenAlex Empirical Study {i}",
                abstract="Abstract.",
                doi=f"https://doi.org/10.2000/oa40.{i}",
                source="OpenAlex",
            )
            for i in range(40)
        ],
    )
    mock_reranker.rerank_pairs.side_effect = lambda query, papers: [float(len(papers) - idx) for idx in range(len(papers))]

    service = FederatedSearchService(
        hybrid_service=mock_hybrid,
        openalex_service=mock_openalex,
        reranker_service=mock_reranker,
    )
    res_40 = service.search_federated(db=MagicMock(), query="test", limit=40)
    assert len(mock_reranker.rerank_pairs.call_args.kwargs["papers"]) == 80
    assert res_40.result_count == 40

    # 2. Explicit smaller cap (e.g. max_rerank_pool=30, limit=15) still selects balanced 15+15
    capped_service = FederatedSearchService(
        hybrid_service=mock_hybrid,
        openalex_service=mock_openalex,
        reranker_service=mock_reranker,
        max_rerank_pool=30,
    )
    capped_service.search_federated(db=MagicMock(), query="test", limit=15)
    capped_papers = mock_reranker.rerank_pairs.call_args.kwargs["papers"]
    assert len(capped_papers) == 30
    assert sum(1 for p in capped_papers if p.source in ("local", "both")) == 15
    assert sum(1 for p in capped_papers if p.source == "openalex") == 15


def test_federated_search_deduplicates_before_reranking_and_handles_smaller_pool():
    mock_hybrid = MagicMock()
    mock_openalex = MagicMock()
    mock_reranker = MagicMock()

    mock_hybrid.search_hybrid.return_value = [
        HybridSearchResult(
            paper=Paper(id=1, title="Shared Paper Alpha", abstract="Abstract", doi="10.1000/shared"),
            hybrid_score=0.9,
        ),
        HybridSearchResult(
            paper=Paper(id=2, title="Local Unique Beta", abstract="Abstract"),
            hybrid_score=0.8,
        ),
    ]
    mock_openalex.search_works.return_value = LiveSearchResponse(
        query="test",
        source="OpenAlex",
        result_count=2,
        limit=20,
        papers=[
            OpenAlexPaperResult(
                openalex_id="W1",
                title="Shared Paper Alpha",
                abstract="Abstract",
                doi="https://doi.org/10.1000/shared",
                source="OpenAlex",
            ),
            OpenAlexPaperResult(
                openalex_id="W2",
                title="OpenAlex Unique Gamma",
                abstract="Abstract",
                source="OpenAlex",
            ),
        ],
    )
    mock_reranker.rerank_pairs.side_effect = lambda query, papers: [1.0, 2.0, 3.0]

    service = FederatedSearchService(
        hybrid_service=mock_hybrid,
        openalex_service=mock_openalex,
        reranker_service=mock_reranker,
    )
    res = service.search_federated(db=MagicMock(), query="test", limit=15)

    assert res.deduplicated_count == 1
    assert len(mock_reranker.rerank_pairs.call_args.kwargs["papers"]) == 3
    assert res.result_count == 3  # Pool smaller than top_k=15 returns exact 3 valid papers
    assert res.papers[0].title == "OpenAlex Unique Gamma"
    assert any(p.source == "both" for p in res.papers)


# ============================================================================
# 7. OpenAlex Low-Recall Fallback & Source-Count Transparency Tests (A-F, I)
# ============================================================================

from app.services.federated_deduplication import PdfSourceIdentity


def test_openalex_self_match_exhaustion_triggers_single_fallback():
    """Test A: Primary returns only self-match -> excluded -> single fallback runs -> uploaded paper stays excluded."""
    identity = PdfSourceIdentity(
        title="Semantic clause retrieval for trademark law using transformer encoders and lexical baselines: a cross-domain agri-robotics compliance case study",
        doi="10.1038/s41598-026-43098-3",
    )
    mock_hybrid = MagicMock()
    mock_hybrid.search_hybrid.return_value = [
        HybridSearchResult(
            paper=Paper(
                id=i + 1,
                title=f"Local Legal Corpus Study {i}",
                abstract="Legal compliance.",
                doi=f"10.1000/loc_a.{i}",
            ),
            hybrid_score=0.8 - i * 0.05,
        )
        for i in range(4)
    ]

    self_work = OpenAlexPaperResult(
        openalex_id="W7133853426",
        title="Semantic clause retrieval for trademark law using transformer encoders and lexical baselines: a cross-domain agri-robotics compliance case study",
        abstract="Uploaded paper itself.",
        doi="https://doi.org/10.1038/s41598-026-43098-3",
        source="OpenAlex",
    )
    fallback_oa_papers = [
        self_work,  # Must still be excluded if returned again in fallback
        OpenAlexPaperResult(openalex_id="W11", title="Trademark Statute Clause Matching", abstract="Legal clause search.", doi="https://doi.org/10.1/oa11", source="OpenAlex"),
        OpenAlexPaperResult(openalex_id="W12", title="Statutory Obligation Retrieval Benchmark", abstract="Statutory retrieval.", doi="https://doi.org/10.1/oa12", source="OpenAlex"),
        OpenAlexPaperResult(openalex_id="W13", title="Regulatory Provision Discovery via Ontologies", abstract="Regulatory compliance.", doi="https://doi.org/10.1/oa13", source="OpenAlex"),
        OpenAlexPaperResult(openalex_id="W14", title="Legal Exception Extraction From Statutes", abstract="Legal exceptions.", doi="https://doi.org/10.1/oa14", source="OpenAlex"),
        OpenAlexPaperResult(openalex_id="W15", title="Judicial Norm Retrieval Across Ordinances", abstract="Norm retrieval.", doi="https://doi.org/10.1/oa15", source="OpenAlex"),
    ]

    mock_openalex = MagicMock()
    mock_openalex.search_works.side_effect = [
        LiveSearchResponse(query="primary", source="OpenAlex", result_count=1, limit=20, papers=[self_work]),
        LiveSearchResponse(query="broad", source="OpenAlex", result_count=6, limit=20, papers=fallback_oa_papers),
    ]

    mock_reranker = MagicMock()
    mock_reranker.rerank_pairs.side_effect = lambda query, papers: [
        5.0 if p.source == "openalex" else 1.0 for p in papers
    ]

    service = FederatedSearchService(
        hybrid_service=mock_hybrid,
        openalex_service=mock_openalex,
        reranker_service=mock_reranker,
    )
    res = service.search_federated(
        db=MagicMock(),
        query="semantic clause retrieval trademark law regulatory compliance",
        broad_query="semantic clause retrieval legal statutes",
        limit=15,
        exclude_identity=identity,
    )

    assert mock_openalex.search_works.call_count == 2
    assert mock_openalex.search_works.call_args_list[1].kwargs["query"] == "semantic clause retrieval legal statutes"
    assert res.openalex_fallback_triggered is True
    assert res.openalex_primary_count == 1
    assert res.openalex_fallback_count == 6
    assert res.openalex_excluded_self_count == 2
    assert res.eligible_openalex_count == 5
    assert res.eligible_local_count == 4
    assert res.reranked_count == 9
    assert res.result_count == 9
    assert all(p.openalex_id != "W7133853426" for p in res.papers)
    assert any(p.source == "openalex" for p in res.papers)


def test_no_fallback_when_primary_openalex_results_sufficient():
    """Test B: Sufficient eligible OpenAlex candidates on primary query -> zero fallback calls."""
    mock_hybrid = MagicMock()
    mock_hybrid.search_hybrid.return_value = []

    primary_oa = [
        OpenAlexPaperResult(
            openalex_id=f"W{i}",
            title=f"Distinct Legal Topic Paper {i * 1000}",
            abstract="Legal retrieval.",
            doi=f"https://doi.org/10.1000/suf.{i}",
            source="OpenAlex",
        )
        for i in range(6)
    ]
    mock_openalex = MagicMock()
    mock_openalex.search_works.return_value = LiveSearchResponse(
        query="primary", source="OpenAlex", result_count=6, limit=20, papers=primary_oa
    )
    mock_reranker = MagicMock()
    mock_reranker.rerank_pairs.side_effect = lambda query, papers: [1.0] * len(papers)

    service = FederatedSearchService(
        hybrid_service=mock_hybrid,
        openalex_service=mock_openalex,
        reranker_service=mock_reranker,
    )
    res = service.search_federated(
        db=MagicMock(),
        query="semantic clause retrieval legal statutes",
        broad_query="legal clause retrieval",
        limit=15,
    )

    assert mock_openalex.search_works.call_count == 1
    assert res.openalex_fallback_triggered is False
    assert res.openalex_fallback_count == 0
    assert res.eligible_openalex_count == 6


def test_no_fallback_when_broad_query_normalizes_to_primary():
    """Test C: Identical normalized primary and broad queries -> no redundant fallback request."""
    mock_hybrid = MagicMock()
    mock_hybrid.search_hybrid.return_value = []
    mock_openalex = MagicMock()
    mock_openalex.search_works.return_value = LiveSearchResponse(
        query="legal clause retrieval", source="OpenAlex", result_count=0, limit=20, papers=[]
    )
    mock_reranker = MagicMock()

    service = FederatedSearchService(
        hybrid_service=mock_hybrid,
        openalex_service=mock_openalex,
        reranker_service=mock_reranker,
    )
    res = service.search_federated(
        db=MagicMock(),
        query="Legal Clause Retrieval",
        broad_query="  legal   clause retrieval  ",
        limit=15,
    )

    assert mock_openalex.search_works.call_count == 1
    assert res.openalex_fallback_triggered is False
    assert res.result_count == 0


def test_fallback_deduplication_across_primary_fallback_and_local():
    """Test D: Duplicate papers across primary, fallback, and local are merged before reranking."""
    mock_hybrid = MagicMock()
    mock_hybrid.search_hybrid.return_value = [
        HybridSearchResult(
            paper=Paper(id=1, title="Shared Local And Fallback Paper", abstract="Abstract", doi="10.1000/shared.loc"),
            hybrid_score=0.9,
        )
    ]

    oa_primary_dup = OpenAlexPaperResult(
        openalex_id="W10",
        title="Primary And Fallback Shared Paper",
        abstract="Abstract.",
        doi="https://doi.org/10.1000/shared.oa",
        source="OpenAlex",
    )
    oa_local_dup = OpenAlexPaperResult(
        openalex_id="W20",
        title="Shared Local And Fallback Paper",
        abstract="Abstract.",
        doi="https://doi.org/10.1000/shared.loc",
        source="OpenAlex",
    )
    oa_unique = OpenAlexPaperResult(
        openalex_id="W30",
        title="Unique Fallback Discovery Paper",
        abstract="Abstract.",
        doi="https://doi.org/10.1000/unique.oa",
        source="OpenAlex",
    )

    mock_openalex = MagicMock()
    mock_openalex.search_works.side_effect = [
        LiveSearchResponse(query="primary", source="OpenAlex", result_count=1, limit=20, papers=[oa_primary_dup]),
        LiveSearchResponse(query="broad", source="OpenAlex", result_count=3, limit=20, papers=[oa_primary_dup, oa_local_dup, oa_unique]),
    ]
    mock_reranker = MagicMock()
    mock_reranker.rerank_pairs.side_effect = lambda query, papers: [2.0] * len(papers)

    service = FederatedSearchService(
        hybrid_service=mock_hybrid,
        openalex_service=mock_openalex,
        reranker_service=mock_reranker,
    )
    res = service.search_federated(
        db=MagicMock(),
        query="specific legal query",
        broad_query="broad legal query",
        limit=15,
    )

    assert res.deduplicated_count == 2
    assert res.reranked_count == 3
    assert res.eligible_local_count == 1
    assert res.eligible_openalex_count == 3  # 'both' (W20) + W10 + W30
    assert len(mock_reranker.rerank_pairs.call_args.kwargs["papers"]) == 3


def test_openalex_fallback_failure_completes_gracefully():
    """Test E: Fallback timeout/failure completes gracefully with remaining candidates; primary failure skips fallback."""
    mock_hybrid = MagicMock()
    mock_hybrid.search_hybrid.return_value = [
        HybridSearchResult(paper=Paper(id=1, title="Local Surviving Paper", abstract="Abstract"), hybrid_score=0.9)
    ]
    mock_reranker = MagicMock()
    mock_reranker.rerank_pairs.side_effect = lambda query, papers: [1.5] * len(papers)

    # 1. Primary returns 0, fallback times out -> gracefully returns local paper with warning
    mock_oa_fb_fail = MagicMock()
    mock_oa_fb_fail.search_works.side_effect = [
        LiveSearchResponse(query="primary", source="OpenAlex", result_count=0, limit=20, papers=[]),
        OpenAlexTimeoutError("Fallback timed out"),
    ]
    svc1 = FederatedSearchService(hybrid_service=mock_hybrid, openalex_service=mock_oa_fb_fail, reranker_service=mock_reranker)
    res1 = svc1.search_federated(db=MagicMock(), query="narrow query", broad_query="broad query", limit=15)
    assert res1.openalex_fallback_triggered is True
    assert res1.result_count == 1
    assert res1.papers[0].source == "local"
    assert any("fallback" in w.lower() for w in res1.warnings)

    # 2. Primary itself fails -> fallback is NOT triggered
    mock_oa_pri_fail = MagicMock()
    mock_oa_pri_fail.search_works.side_effect = OpenAlexTimeoutError("Primary timed out")
    svc2 = FederatedSearchService(hybrid_service=mock_hybrid, openalex_service=mock_oa_pri_fail, reranker_service=mock_reranker)
    res2 = svc2.search_federated(db=MagicMock(), query="narrow query", broad_query="broad query", limit=15)
    assert mock_oa_pri_fail.search_works.call_count == 1
    assert res2.openalex_fallback_triggered is False
    assert res2.result_count == 1


def test_source_provenance_and_fallback_top_k_enforcement():
    """Tests F & I: Provenance ('local', 'openalex', 'both') preserved and Top-K respected with fallback."""
    identity = PdfSourceIdentity(title="Uploaded Self Paper", doi="10.1000/self")
    mock_hybrid = MagicMock()
    mock_hybrid.search_hybrid.return_value = [
        HybridSearchResult(paper=Paper(id=1, title="Local Only Study", abstract="A", doi="10.1000/l1"), hybrid_score=0.9),
        HybridSearchResult(paper=Paper(id=2, title="Cross Source Study", abstract="A", doi="10.1000/both"), hybrid_score=0.8),
    ]
    fallback_oa = [
        OpenAlexPaperResult(openalex_id="W_SELF", title="Uploaded Self Paper", abstract="Self.", doi="https://doi.org/10.1000/self", source="OpenAlex"),
        OpenAlexPaperResult(openalex_id="W_BOTH", title="Cross Source Study", abstract="A", doi="https://doi.org/10.1000/both", source="OpenAlex"),
        *[
            OpenAlexPaperResult(
                openalex_id=f"W_FB_{i}",
                title=f"OpenAlex Fallback Paper Number {i * 100}",
                abstract="Relevant legal text.",
                doi=f"https://doi.org/10.2000/fb.{i}",
                source="OpenAlex",
            )
            for i in range(18)
        ],
    ]
    mock_openalex = MagicMock()
    mock_openalex.search_works.side_effect = [
        LiveSearchResponse(query="primary", source="OpenAlex", result_count=0, limit=20, papers=[]),
        LiveSearchResponse(query="broad", source="OpenAlex", result_count=20, limit=20, papers=fallback_oa),
    ]
    mock_reranker = MagicMock()
    mock_reranker.rerank_pairs.side_effect = lambda query, papers: [
        5.0 if p.source == "both" else (4.0 if p.source == "local" else 3.0) for p in papers
    ]

    svc = FederatedSearchService(hybrid_service=mock_hybrid, openalex_service=mock_openalex, reranker_service=mock_reranker)
    res = svc.search_federated(
        db=MagicMock(),
        query="narrow query",
        broad_query="broad query",
        limit=15,
        exclude_identity=identity,
    )

    assert res.result_count == 15
    assert all(p.openalex_id != "W_SELF" for p in res.papers)
    sources = {p.source for p in res.papers}
    assert {"local", "both", "openalex"}.issubset(sources)
    assert res.eligible_local_count == 2
    assert res.eligible_openalex_count == 19
    assert res.openalex_excluded_self_count == 1


