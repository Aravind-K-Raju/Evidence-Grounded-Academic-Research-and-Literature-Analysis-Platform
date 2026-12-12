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


