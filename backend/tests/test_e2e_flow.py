import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.database.connection import SessionLocal
from app.models.user import User
from app.services.auth.token import create_access_token
from app.services.auth.password import hash_password

client = TestClient(app)

@pytest.fixture(scope="session", autouse=True)
def setup_test_e2e_auth():
    db = SessionLocal()
    user = db.query(User).filter(User.email == "e2e_test_user@example.com").first()
    if not user:
        user = User(
            email="e2e_test_user@example.com",
            password_hash=hash_password("E2EPassword123!"),
            full_name="E2E Test User",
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

def test_end_to_end_acceptance_flow():
    """
    Acceptance Test Flow:
    1. Dashboard loads initially and retrieves stats
    2. User executes single-line search: 'machine learning healthcare' with top_k = 5
    3. FastAPI validates input via input_processor and executes weighted keyword retrieval
    4. Top-K ranked papers returned with relevance scores and input_type = 'single_line'
    5. User inspects top paper details via /api/papers/{id}
    6. User executes paragraph search query with input_type = 'paragraph'
    7. Results returned with ranked scores and snippet generation
    8. Dashboard is queried again and confirms updated total searches and recent search records
    """
    # Step 1: Initial Dashboard fetch
    dash_initial = client.get("/api/dashboard")
    assert dash_initial.status_code == 200
    initial_stats = dash_initial.json()
    initial_searches = initial_stats["total_searches"]
    assert initial_stats["total_papers"] >= 7

    # Step 2, 3, 4: Execute Single-line Search
    search_payload = {
        "query": "machine learning healthcare",
        "input_type": "single_line",
        "top_k": 5
    }
    search_resp = client.post("/api/search", json=search_payload)
    assert search_resp.status_code == 200
    results = search_resp.json()
    
    assert results["query"] == "machine learning healthcare"
    assert results["input_type"] == "single_line"
    assert results["top_k"] == 5
    assert results["result_count"] > 0
    assert len(results["papers"]) <= 5
    
    # Assert ranking integrity (scores monotonic non-increasing)
    scores = [p["relevance_score"] for p in results["papers"]]
    assert scores == sorted(scores, reverse=True)
    
    # Ensure relevant papers are returned matching keywords
    top_paper = results["papers"][0]
    top_text = (top_paper["title"] + " " + (top_paper.get("abstract") or "") + " " + (top_paper.get("keywords") or "")).lower()
    assert (
        "learning" in top_text
        or "machine" in top_text
        or "health" in top_text
        or "model" in top_text
    )
    
    # Step 5: Paper Details fetch
    top_id = top_paper["id"]
    details_resp = client.get(f"/api/papers/{top_id}")
    assert details_resp.status_code == 200
    details = details_resp.json()
    assert details["id"] == top_id
    assert details["title"] == top_paper["title"]
    assert details["abstract"] is not None

    # Step 6 & 7: Execute Paragraph Search
    paragraph_payload = {
        "query": "I am interested in transformer-based approaches for medical image classification, especially methods that improve classification performance when limited labeled data is available.",
        "input_type": "paragraph",
        "top_k": 5
    }
    para_resp = client.post("/api/search", json=paragraph_payload)
    assert para_resp.status_code == 200
    para_results = para_resp.json()
    assert para_results["input_type"] == "paragraph"
    assert para_results["result_count"] > 0
    assert len(para_results["papers"]) <= 5
    para_scores = [p["relevance_score"] for p in para_results["papers"]]
    assert para_scores == sorted(para_scores, reverse=True)

    # Step 8: Verify Dashboard reflects new search records
    dash_after = client.get("/api/dashboard")
    assert dash_after.status_code == 200
    after_stats = dash_after.json()
    assert after_stats["total_searches"] >= initial_searches + 2
    recent_queries = [item["query"] for item in after_stats["recent_searches"]]
    assert any("machine learning healthcare" in q for q in recent_queries)
