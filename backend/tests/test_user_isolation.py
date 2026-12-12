import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.database.connection import SessionLocal
from app.models.user import User
from app.models.paper import SearchHistory, Paper

client = TestClient(app)


@pytest.fixture(autouse=True)
def cleanup_test_data():
    """Ensure test users and their search histories are cleaned up."""
    db = SessionLocal()
    try:
        db.query(User).filter(User.email.like("iso_%@example.com")).delete(synchronize_session=False)
        db.commit()
    finally:
        db.close()
    yield
    db = SessionLocal()
    try:
        db.query(User).filter(User.email.like("iso_%@example.com")).delete(synchronize_session=False)
        db.commit()
    finally:
        db.close()


def test_endpoints_reject_unauthenticated_requests():
    """Verify that all core endpoints reject requests from anonymous users with 401."""
    # Dashboard endpoint
    dash_resp = client.get("/api/dashboard")
    assert dash_resp.status_code in (401, 403)

    # Search endpoint
    search_resp = client.post("/api/search", json={"query": "machine learning", "top_k": 3})
    assert search_resp.status_code in (401, 403)

    # Paper details endpoint
    paper_resp = client.get("/api/papers/1")
    assert paper_resp.status_code in (401, 403)


def test_user_search_history_and_dashboard_isolation():
    """
    Verify that each user has their own data:
    - Queries performed by User A are recorded ONLY for User A.
    - Queries performed by User B are recorded ONLY for User B.
    - Neither user can see the other's search history or search counts.
    """
    # 1. Register User A
    resp_a = client.post("/api/auth/register", json={
        "email": "iso_user_a@example.com",
        "password": "PasswordA123!",
        "full_name": "Alice Researcher"
    })
    assert resp_a.status_code == 201
    token_a = resp_a.json()["access_token"]
    headers_a = {"Authorization": f"Bearer {token_a}"}

    # 2. Register User B
    resp_b = client.post("/api/auth/register", json={
        "email": "iso_user_b@example.com",
        "password": "PasswordB123!",
        "full_name": "Bob Scientist"
    })
    assert resp_b.status_code == 201
    token_b = resp_b.json()["access_token"]
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # Initial check: both dashboards have 0 searches
    dash_a_init = client.get("/api/dashboard", headers=headers_a)
    assert dash_a_init.status_code == 200
    assert dash_a_init.json()["total_searches"] == 0
    assert len(dash_a_init.json()["recent_searches"]) == 0

    dash_b_init = client.get("/api/dashboard", headers=headers_b)
    assert dash_b_init.status_code == 200
    assert dash_b_init.json()["total_searches"] == 0
    assert len(dash_b_init.json()["recent_searches"]) == 0

    # 3. User A searches for "deep learning healthcare"
    search_a1 = client.post("/api/search", json={
        "query": "deep learning healthcare",
        "input_type": "single_line",
        "top_k": 3,
        "mode": "lexical"
    }, headers=headers_a)
    assert search_a1.status_code == 200

    # 4. User B searches for "graph neural networks"
    search_b1 = client.post("/api/search", json={
        "query": "graph neural networks",
        "input_type": "single_line",
        "top_k": 3,
        "mode": "lexical"
    }, headers=headers_b)
    assert search_b1.status_code == 200

    # 5. Verify User A dashboard
    dash_a = client.get("/api/dashboard", headers=headers_a).json()
    assert dash_a["total_searches"] == 1
    recent_a = [item["query"] for item in dash_a["recent_searches"]]
    assert "deep learning healthcare" in recent_a
    assert "graph neural networks" not in recent_a

    # 6. Verify User B dashboard
    dash_b = client.get("/api/dashboard", headers=headers_b).json()
    assert dash_b["total_searches"] == 1
    recent_b = [item["query"] for item in dash_b["recent_searches"]]
    assert "graph neural networks" in recent_b
    assert "deep learning healthcare" not in recent_b

    # 7. User A performs a 2nd search
    search_a2 = client.post("/api/search", json={
        "query": "medical image classification",
        "input_type": "single_line",
        "top_k": 3,
        "mode": "lexical"
    }, headers=headers_a)
    assert search_a2.status_code == 200

    # Check counts: User A has 2, User B still has 1
    dash_a_after = client.get("/api/dashboard", headers=headers_a).json()
    assert dash_a_after["total_searches"] == 2
    dash_b_after = client.get("/api/dashboard", headers=headers_b).json()
    assert dash_b_after["total_searches"] == 1

    # 8. User A logs out
    client.post("/api/auth/logout", json={"refresh_token": resp_a.json()["refresh_token"]})
    # User B can still access paper details
    db = SessionLocal()
    first_paper = db.query(Paper).first()
    db.close()
    paper_b = client.get(f"/api/papers/{first_paper.id}", headers=headers_b)
    assert paper_b.status_code == 200
