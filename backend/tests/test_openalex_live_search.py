import pytest
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient
import requests

from app.main import app
from app.core.config import OPENALEX_API_KEY
from app.schemas.openalex import (
    LiveSearchRequest,
    LiveSearchResponse,
    OpenAlexPaperResult,
)
from app.services.openalex_service import (
    OpenAlexService,
    reconstruct_abstract,
    is_usable_abstract,
    normalize_work,
    OpenAlexServiceError,
    OpenAlexTimeoutError,
    OpenAlexRateLimitError,
)

client = TestClient(app)


# ============================================================================
# 1. Abstract Reconstruction and Malformed Inverted Index Tests
# ============================================================================

def test_reconstruct_abstract_ordered():
    """Verify reconstruct_abstract accurately positions tokens in ascending order."""
    index = {
        "A": [0],
        "systematic": [1],
        "survey": [2],
        "on": [3],
        "large": [4],
        "language": [5],
        "models.": [6],
    }
    result = reconstruct_abstract(index)
    assert result == "A systematic survey on large language models."


def test_reconstruct_abstract_multitoken():
    """Verify repeated words at multiple positions reconstruct properly."""
    index = {
        "the": [0, 4],
        "model": [1],
        "outperforms": [2],
        "all": [3],
        "baselines.": [5],
    }
    result = reconstruct_abstract(index)
    assert result == "the model outperforms all the baselines."


def test_reconstruct_abstract_malformed_inputs():
    """Verify corrupt and unexpected inverted index formats degrade safely."""
    assert reconstruct_abstract(None) == ""
    assert reconstruct_abstract({}) == ""
    assert reconstruct_abstract([]) == ""
    assert reconstruct_abstract("not a dict") == ""
    assert reconstruct_abstract({"word": "not a list"}) == ""
    assert reconstruct_abstract({"word": [-1, "invalid_pos"]}) == ""
    assert reconstruct_abstract({"valid": [0], "bad": "str"}) == "valid"


def test_is_usable_abstract_threshold():
    """Verify abstract usability checks enforce minimum length and reject stubs."""
    assert is_usable_abstract("", min_words=10) is False
    assert is_usable_abstract("   ", min_words=10) is False
    assert is_usable_abstract("Short stub abstract.", min_words=10) is False
    
    valid_text = "This is a full research paper abstract with more than ten words included."
    assert is_usable_abstract(valid_text, min_words=10) is True


# ============================================================================
# 2. Metadata Normalization and Missing Optional Fields Tests
# ============================================================================

def test_normalize_work_full():
    """Verify all fields normalize properly when fully present."""
    sample_work = {
        "id": "https://openalex.org/W123456789",
        "doi": "https://doi.org/10.1000/182",
        "title": "Deep Learning with Graph Neural Networks",
        "publication_year": 2024,
        "authorships": [
            {"author": {"display_name": "Alice Smith"}},
            {"author": {"display_name": "Bob Jones"}},
        ],
        "primary_location": {
            "source": {"display_name": "IEEE Transactions on Neural Networks"},
            "landing_page_url": "https://ieeexplore.ieee.org/document/123456",
            "pdf_url": "https://ieeexplore.ieee.org/stamp/stamp.jsp?arnumber=123456",
        },
        "topics": [{"display_name": "Graph Neural Networks"}],
        "keywords": [{"display_name": "representation learning"}],
        "cited_by_count": 142,
        "abstract_inverted_index": {
            "This": [0],
            "paper": [1],
            "introduces": [2],
            "novel": [3],
            "graph": [4],
            "neural": [5],
            "network": [6],
            "architectures": [7],
            "for": [8],
            "molecular": [9],
            "learning.": [10],
        },
    }

    normalized = normalize_work(sample_work)
    assert normalized is not None
    assert normalized.openalex_id == "https://openalex.org/W123456789"
    assert normalized.title == "Deep Learning with Graph Neural Networks"
    assert normalized.authors == ["Alice Smith", "Bob Jones"]
    assert normalized.authors_display == "Alice Smith, Bob Jones"
    assert normalized.publication_year == 2024
    assert normalized.doi == "https://doi.org/10.1000/182"
    assert normalized.venue == "IEEE Transactions on Neural Networks"
    assert normalized.source_url == "https://ieeexplore.ieee.org/document/123456"
    assert normalized.pdf_url == "https://ieeexplore.ieee.org/stamp/stamp.jsp?arnumber=123456"
    assert normalized.topics == ["Graph Neural Networks"]
    assert normalized.keywords == ["representation learning"]
    assert normalized.citation_count == 142
    assert normalized.source == "OpenAlex"


def test_normalize_work_missing_optional_fields():
    """Verify sparse work gracefully normalizes with default and None fallbacks."""
    sparse_work = {
        "id": "https://openalex.org/W987654321",
        "title": "Minimal Paper Title",
        "abstract_inverted_index": {
            "A": [0],
            "comprehensive": [1],
            "study": [2],
            "evaluating": [3],
            "algorithmic": [4],
            "fairness": [5],
            "across": [6],
            "large": [7],
            "tabular": [8],
            "datasets.": [9],
        },
    }

    normalized = normalize_work(sparse_work)
    assert normalized is not None
    assert normalized.openalex_id == "https://openalex.org/W987654321"
    assert normalized.title == "Minimal Paper Title"
    assert normalized.authors == []
    assert normalized.authors_display is None
    assert normalized.publication_year is None
    assert normalized.doi is None
    assert normalized.venue is None
    assert normalized.source_url == "https://openalex.org/W987654321"
    assert normalized.pdf_url is None
    assert normalized.topics == []
    assert normalized.keywords == []
    assert normalized.citation_count == 0


def test_normalize_work_skips_missing_abstract():
    """Verify normalize_work returns None if abstract is absent or stub."""
    work_without_abstract = {
        "id": "https://openalex.org/W000",
        "title": "Paper Without Abstract",
        "abstract_inverted_index": None,
    }
    assert normalize_work(work_without_abstract) is None


# ============================================================================
# 3. has_abstract:true Query Construction Tests
# ============================================================================

@patch("requests.get")
def test_openalex_service_query_construction(mock_get):
    """Verify service sends filter=has_abstract:true, bounded per-page, and select fields."""
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "meta": {"count": 42},
        "results": [],
    }
    mock_get.return_value = mock_response

    service = OpenAlexService(api_key="test-key", base_url="https://api.openalex.org")
    response = service.search_works(query="Retrieval-Augmented Generation", limit=15)

    assert mock_get.called
    call_args, call_kwargs = mock_get.call_args

    # Check endpoint
    assert call_args[0] == "https://api.openalex.org/works"

    # Check params
    params = call_kwargs["params"]
    assert params["search"] == "Retrieval-Augmented Generation"
    assert params["filter"] == "has_abstract:true"
    assert params["per-page"] == 15
    assert "abstract_inverted_index" in params["select"]
    assert "primary_location" in params["select"]

    # Check headers (api-key present)
    headers = call_kwargs["headers"]
    assert headers["api-key"] == "test-key"
    assert "User-Agent" in headers


# ============================================================================
# 4. Input Validation and Result Limit Bounding Tests
# ============================================================================

def test_live_search_request_validation():
    """Verify LiveSearchRequest rejects empty or whitespace-only queries and limits."""
    # Empty query
    with pytest.raises(ValueError):
        LiveSearchRequest(query="")

    with pytest.raises(ValueError):
        LiveSearchRequest(query="   \t\n  ")

    # Invalid limits
    with pytest.raises(ValueError):
        LiveSearchRequest(query="valid query", limit=0)

    with pytest.raises(ValueError):
        LiveSearchRequest(query="valid query", limit=51)

    # Valid request strips whitespace
    req = LiveSearchRequest(query="  machine learning  ", limit=20)
    assert req.query == "machine learning"
    assert req.limit == 20


def test_endpoint_get_validation_errors():
    """Verify GET /api/search/live validates query and limit parameters."""
    # Blank query
    resp = client.get("/api/search/live?query=   ")
    assert resp.status_code == 422

    # Limit too large
    resp = client.get("/api/search/live?query=test&limit=100")
    assert resp.status_code == 422

    # Limit negative
    resp = client.get("/api/search/live?query=test&limit=-1")
    assert resp.status_code == 422


# ============================================================================
# 5. Upstream Timeout, Rate-Limit, and Server-Error Handling Tests
# ============================================================================

@patch("requests.get")
def test_openalex_service_timeout_handling(mock_get):
    """Verify requests.exceptions.Timeout maps to OpenAlexTimeoutError (HTTP 504)."""
    mock_get.side_effect = requests.exceptions.Timeout("Connection timed out")

    service = OpenAlexService()
    with pytest.raises(OpenAlexTimeoutError):
        service.search_works(query="timeout test")

    resp = client.post("/api/search/live", json={"query": "timeout test"})
    assert resp.status_code == 504
    assert "timed out" in resp.json()["detail"].lower()


@patch("requests.get")
def test_openalex_service_rate_limit_handling(mock_get):
    """Verify HTTP 429 maps to OpenAlexRateLimitError (HTTP 429)."""
    mock_resp = MagicMock()
    mock_resp.status_code = 429
    mock_get.return_value = mock_resp

    service = OpenAlexService()
    with pytest.raises(OpenAlexRateLimitError):
        service.search_works(query="rate limit test")

    resp = client.post("/api/search/live", json={"query": "rate limit test"})
    assert resp.status_code == 429
    assert "rate limit" in resp.json()["detail"].lower()


@patch("requests.get")
def test_openalex_service_upstream_500_handling(mock_get):
    """Verify upstream 500 maps to OpenAlexServiceError (HTTP 502)."""
    mock_resp = MagicMock()
    mock_resp.status_code = 500
    mock_get.return_value = mock_resp

    service = OpenAlexService()
    with pytest.raises(OpenAlexServiceError) as exc_info:
        service.search_works(query="error test")
    assert exc_info.value.status_code == 502

    resp = client.post("/api/search/live", json={"query": "error test"})
    assert resp.status_code == 502


@patch("requests.get")
def test_openalex_service_malformed_json_handling(mock_get):
    """Verify malformed JSON payload returns HTTP 502 safely."""
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.side_effect = ValueError("Invalid JSON")
    mock_get.return_value = mock_resp

    resp = client.post("/api/search/live", json={"query": "json error test"})
    assert resp.status_code == 502


# ============================================================================
# 6. API Endpoint Response Schema Tests
# ============================================================================

@patch("requests.get")
def test_api_endpoint_post_live_search_success(mock_get):
    """Verify POST /api/search/live returns full normalized response schema."""
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "meta": {"count": 1250},
        "results": [
            {
                "id": "https://openalex.org/W441000",
                "doi": "https://doi.org/10.1234/test",
                "title": "A Novel RAG Architecture for Clinical QA",
                "publication_year": 2025,
                "authorships": [{"author": {"display_name": "Dr. AI"}}],
                "primary_location": {
                    "source": {"display_name": "Journal of Medical AI"},
                    "landing_page_url": "https://journal.org/rag",
                },
                "topics": [{"display_name": "Healthcare AI"}],
                "keywords": [{"display_name": "clinical decision support"}],
                "cited_by_count": 28,
                "abstract_inverted_index": {
                    "Retrieval-augmented": [0],
                    "generation": [1],
                    "provides": [2],
                    "accurate": [3],
                    "answers": [4],
                    "to": [5],
                    "complex": [6],
                    "medical": [7],
                    "questions": [8],
                    "in": [9],
                    "clinical": [10],
                    "practice.": [11],
                },
            }
        ],
    }
    mock_get.return_value = mock_resp

    payload = {"query": "clinical retrieval augmented generation", "limit": 5}
    response = client.post("/api/search/live", json=payload)

    assert response.status_code == 200
    data = response.json()

    assert data["query"] == "clinical retrieval augmented generation"
    assert data["source"] == "OpenAlex"
    assert data["result_count"] == 1
    assert data["limit"] == 5
    assert data["total_matching_catalog"] == 1250
    assert len(data["papers"]) == 1

    paper = data["papers"][0]
    assert paper["openalex_id"] == "https://openalex.org/W441000"
    assert paper["title"] == "A Novel RAG Architecture for Clinical QA"
    assert paper["authors"] == ["Dr. AI"]
    assert paper["authors_display"] == "Dr. AI"
    assert paper["venue"] == "Journal of Medical AI"
    assert paper["source_url"] == "https://journal.org/rag"
    assert paper["citation_count"] == 28
    assert "Retrieval-augmented generation provides accurate answers" in paper["abstract"]


@patch("requests.get")
def test_api_endpoint_get_live_search_success(mock_get):
    """Verify GET /api/search/live query parameters return identical schema."""
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "meta": {"count": 85},
        "results": [
            {
                "id": "https://openalex.org/W999",
                "title": "Explainable AI in Decision Support",
                "abstract_inverted_index": {
                    "Explainable": [0],
                    "AI": [1],
                    "methods": [2],
                    "clarify": [3],
                    "deep": [4],
                    "learning": [5],
                    "predictions": [6],
                    "for": [7],
                    "critical": [8],
                    "domain": [9],
                    "experts.": [10],
                },
            }
        ],
    }
    mock_get.return_value = mock_resp

    response = client.get("/api/search/live?query=Explainable+AI&limit=3")
    assert response.status_code == 200
    data = response.json()
    assert data["query"] == "Explainable AI"
    assert data["source"] == "OpenAlex"
    assert data["result_count"] == 1
    assert data["limit"] == 3
    assert data["papers"][0]["title"] == "Explainable AI in Decision Support"


# ============================================================================
# 7. Secrets Protection Tests (API Key Never Returned or Leaked)
# ============================================================================

@patch("requests.get")
def test_secrets_never_returned_in_success_or_errors(mock_get):
    """Verify OPENALEX_API_KEY is never exposed in response body on success or error."""
    secret_key = OPENALEX_API_KEY or "super-secret-key-12345"

    # 1. Success response
    mock_resp_success = MagicMock()
    mock_resp_success.status_code = 200
    mock_resp_success.json.return_value = {"meta": {"count": 1}, "results": []}
    mock_get.return_value = mock_resp_success

    res_success = client.post("/api/search/live", json={"query": "test query"})
    assert res_success.status_code == 200
    assert secret_key not in res_success.text

    # 2. 429 Rate limit error
    mock_resp_429 = MagicMock()
    mock_resp_429.status_code = 429
    mock_get.return_value = mock_resp_429

    res_429 = client.post("/api/search/live", json={"query": "test query"})
    assert res_429.status_code == 429
    assert secret_key not in res_429.text

    # 3. 504 Timeout error
    mock_get.side_effect = requests.exceptions.Timeout("Connection timeout")
    res_504 = client.post("/api/search/live", json={"query": "test query"})
    assert res_504.status_code == 504
    assert secret_key not in res_504.text
