import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.database.connection import SessionLocal
from app.models.user import User
from app.services.auth.token import create_access_token
from app.services.auth.password import hash_password

client = TestClient(app)

@pytest.fixture(scope="session", autouse=True)
def setup_test_api_auth():
    db = SessionLocal()
    user = db.query(User).filter(User.email == "api_test_user@example.com").first()
    if not user:
        user = User(
            email="api_test_user@example.com",
            password_hash=hash_password("ApiPassword123!"),
            full_name="API Test User",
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

def test_root_and_health():
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["status"] == "online"

    health_resp = client.get("/health")
    assert health_resp.status_code == 200
    assert health_resp.json()["status"] == "healthy"

def test_dashboard_api():
    response = client.get("/api/dashboard")
    assert response.status_code == 200
    data = response.json()
    assert "total_papers" in data
    assert "total_searches" in data
    assert "recent_searches" in data
    assert data["total_papers"] >= 7
    assert isinstance(data["recent_searches"], list)

def test_search_papers_single_line():
    query_payload = {
        "query": "transformer based medical image classification",
        "input_type": "single_line",
        "top_k": 5
    }
    response = client.post("/api/search", json=query_payload)
    assert response.status_code == 200
    data = response.json()
    assert data["query"] == "transformer based medical image classification"
    assert data["input_type"] == "single_line"
    assert data["mode"] == "lexical"
    assert data["top_k"] == 5
    assert len(data["papers"]) > 0
    
    # Verify rankings: top result should have highest relevance score
    scores = [p["relevance_score"] for p in data["papers"]]
    assert scores == sorted(scores, reverse=True)
    
    first_paper = data["papers"][0]
    assert "title" in first_paper
    assert "authors" in first_paper
    assert "relevance_score" in first_paper
    assert "abstract_snippet" in first_paper

def test_search_papers_paragraph():
    paragraph_text = (
        "I am interested in transformer-based approaches for medical image classification, "
        "especially methods that improve classification performance when only a limited amount "
        "of labelled medical data is available."
    )
    payload = {
        "query": paragraph_text,
        "input_type": "paragraph",
        "top_k": 5
    }
    response = client.post("/api/search", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["input_type"] == "paragraph"
    assert data["mode"] == "lexical"
    assert data["result_count"] > 0
    assert len(data["papers"]) <= 5
    
    # Verify ranking logic
    scores = [p["relevance_score"] for p in data["papers"]]
    assert scores == sorted(scores, reverse=True)
    
    # Ensure relevant vision/medical transformer papers emerge
    titles = " ".join([p["title"].lower() for p in data["papers"]])
    assert "transformer" in titles or "medical" in titles or "image" in titles or "classification" in titles or "model" in titles

def test_search_papers_default_input_type():
    # If input_type is omitted, backend defaults to single_line and lexical mode
    response = client.post("/api/search", json={"query": "graph neural networks", "top_k": 3})
    assert response.status_code == 200
    data = response.json()
    assert data["input_type"] == "single_line"
    assert data["mode"] == "lexical"
    assert data["top_k"] == 3

def test_search_papers_mode_default_is_lexical():
    # TEST A: Backward compatibility - omitting mode defaults to lexical
    payload = {"query": "deep learning for healthcare", "top_k": 5}
    response = client.post("/api/search", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["mode"] == "lexical"
    assert len(data["papers"]) > 0
    for p in data["papers"]:
        assert p["relevance_score"] > 0
        assert p["semantic_score"] is None

def test_search_papers_explicit_lexical_mode():
    # TEST B: Explicit mode="lexical" produces identical result to omitting mode
    query = "deep learning for healthcare"
    resp_default = client.post("/api/search", json={"query": query, "top_k": 5})
    resp_explicit = client.post("/api/search", json={"query": query, "top_k": 5, "mode": "lexical"})

    assert resp_default.status_code == 200
    assert resp_explicit.status_code == 200

    data_default = resp_default.json()
    data_explicit = resp_explicit.json()

    assert data_default["papers"] == data_explicit["papers"]
    assert data_explicit["mode"] == "lexical"

def test_search_papers_semantic_mode_graph_query():
    # TEST C: Semantic mode with graph query
    payload = {
        "query": "graph neural networks for node classification",
        "mode": "semantic",
        "top_k": 5
    }
    response = client.post("/api/search", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["mode"] == "semantic"
    assert data["query"] == "graph neural networks for node classification"
    assert len(data["papers"]) == 5

    scores = [p["relevance_score"] for p in data["papers"]]
    assert scores == sorted(scores, reverse=True)
    for p in data["papers"]:
        assert p["id"] is not None
        assert p["title"] is not None
        assert p["semantic_score"] is not None
        assert pytest.approx(p["semantic_score"], 1e-4) == p["relevance_score"]
        assert -1.0 <= p["semantic_score"] <= 1.01

def test_search_papers_semantic_mode_medical_query():
    # TEST D: Semantic mode with medical query
    payload = {
        "query": "transformer models for medical image classification",
        "mode": "semantic",
        "top_k": 5
    }
    response = client.post("/api/search", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["mode"] == "semantic"
    assert len(data["papers"]) == 5

    first_paper = data["papers"][0]
    assert first_paper["id"] is not None
    assert first_paper["title"] is not None
    assert first_paper["semantic_score"] is not None
    assert first_paper["relevance_score"] == first_paper["semantic_score"]

def test_search_papers_invalid_mode():
    # TEST E: Invalid mode string receives 422 Unprocessable Entity
    payload = {
        "query": "medical imaging",
        "mode": "invalid_mode"
    }
    response = client.post("/api/search", json=payload)
    assert response.status_code == 422

def test_search_validation_empty_query():
    # TEST F: Empty query should fail validation with 422
    response = client.post("/api/search", json={"query": "", "top_k": 5})
    assert response.status_code == 422

def test_search_validation_whitespace_only():
    # Whitespace only should fail validation with 422
    response = client.post("/api/search", json={"query": "    \n\t   ", "top_k": 5})
    assert response.status_code == 422

def test_search_validation_invalid_top_k():
    # Top-k > 20 should fail validation
    response = client.post("/api/search", json={"query": "medical", "top_k": 50})
    assert response.status_code == 422

    # Top-k < 1 should fail validation
    response2 = client.post("/api/search", json={"query": "medical", "top_k": 0})
    assert response2.status_code == 422

def test_search_validation_max_length_exceeded():
    # TEST G: Input > 5000 characters should fail validation
    excessive_text = "transformer " * 600
    response = client.post("/api/search", json={"query": excessive_text, "top_k": 5})
    assert response.status_code == 422

def test_search_history_paragraph_db_length_safety():
    long_paragraph = (
        "We explore deep learning techniques for automated biomedical literature discovery, "
        "focusing on transformers, attention mechanisms, keyword extraction, and ranking algorithms "
        "applied across medical abstracts and clinical diagnostics. "
    ) * 4  # ~680 characters
    
    response = client.post("/api/search", json={"query": long_paragraph, "input_type": "paragraph", "top_k": 5})
    assert response.status_code == 200
    data = response.json()
    assert data["result_count"] > 0
    
    # Check dashboard shows recorded search without crash
    dash_resp = client.get("/api/dashboard")
    assert dash_resp.status_code == 200
    recent = dash_resp.json()["recent_searches"]
    assert len(recent) > 0

def test_search_papers_hybrid_mode_graph_query():
    # TEST H: Hybrid mode with graph query
    payload = {
        "query": "graph neural networks for node classification",
        "mode": "hybrid",
        "top_k": 5
    }
    response = client.post("/api/search", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["mode"] == "hybrid"
    assert data["query"] == "graph neural networks for node classification"
    assert len(data["papers"]) == 5

    paper_ids = [p["id"] for p in data["papers"]]
    assert len(paper_ids) == len(set(paper_ids)), "Duplicate paper IDs in hybrid response"

    scores = [p["hybrid_score"] for p in data["papers"]]
    assert all(s is not None and s > 0 for s in scores)
    reranker_scores = [p["reranker_score"] for p in data["papers"]]
    assert all(s is not None for s in reranker_scores)
    assert reranker_scores == sorted(reranker_scores, reverse=True)

    for p in data["papers"]:
        assert p["id"] is not None
        assert p["title"] is not None
        assert p["hybrid_score"] is not None
        assert p["reranker_score"] is not None
        assert p["lexical_rank"] is not None or p["semantic_rank"] is not None

        # Verify RRF formula integrity from API response
        expected_score = 0.0
        if p["lexical_rank"] is not None:
            assert p["lexical_rank"] >= 1
            expected_score += 1.0 / (60 + p["lexical_rank"])
        if p["semantic_rank"] is not None:
            assert p["semantic_rank"] >= 1
            expected_score += 1.0 / (60 + p["semantic_rank"])

        assert p["hybrid_score"] == pytest.approx(expected_score, abs=1e-5)

def test_search_papers_hybrid_mode_medical_query():
    # TEST I: Hybrid mode with medical query
    payload = {
        "query": "transformer models for medical image classification",
        "mode": "hybrid",
        "top_k": 5
    }
    response = client.post("/api/search", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["mode"] == "hybrid"
    assert len(data["papers"]) == 5

    scores = [p["hybrid_score"] for p in data["papers"]]
    assert all(s is not None and s > 0 for s in scores)
    reranker_scores = [p["reranker_score"] for p in data["papers"]]
    assert all(s is not None for s in reranker_scores)
    assert reranker_scores == sorted(reranker_scores, reverse=True)

def test_openapi_schema_contains_three_modes():
    # TEST J: OpenAPI schema naturally documents lexical, semantic, hybrid
    response = client.get("/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    search_req_schema = schema["components"]["schemas"]["SearchRequest"]
    mode_prop = search_req_schema["properties"]["mode"]
    
    # Check for enum / valid values in schema
    if "enum" in mode_prop:
        modes = mode_prop["enum"]
    elif "anyOf" in mode_prop:
        modes = [opt.get("const") or opt.get("enum", [None])[0] for opt in mode_prop["anyOf"]]
    else:
        modes = []
    
    assert "lexical" in modes
    assert "semantic" in modes
    assert "hybrid" in modes

def test_get_paper_details_success():
    # Dynamically search and retrieve an existing paper to verify paper details
    search_resp = client.post("/api/search", json={"query": "neural", "top_k": 1})
    assert search_resp.status_code == 200
    papers = search_resp.json()["papers"]
    assert len(papers) > 0
    paper_id = papers[0]["id"]

    response = client.get(f"/api/papers/{paper_id}")
    assert response.status_code == 200
    paper = response.json()
    assert paper["id"] == paper_id
    assert "title" in paper
    assert "abstract" in paper

def test_get_paper_details_not_found():
    response = client.get("/api/papers/999999")
    assert response.status_code == 404

