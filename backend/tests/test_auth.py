import pytest
import time
from datetime import timedelta
from fastapi.testclient import TestClient
from app.main import app
from app.database.connection import SessionLocal
from app.models.user import User, UserSession
from app.services.auth.password import hash_password, verify_password
from app.services.auth.token import create_access_token, verify_access_token

client = TestClient(app)


@pytest.fixture(autouse=True)
def cleanup_test_users():
    """Ensure test users are cleaned up before and after each test."""
    db = SessionLocal()
    try:
        db.query(User).filter(User.email.like("test_%@example.com")).delete(synchronize_session=False)
        db.commit()
    finally:
        db.close()
    yield
    db = SessionLocal()
    try:
        db.query(User).filter(User.email.like("test_%@example.com")).delete(synchronize_session=False)
        db.commit()
    finally:
        db.close()


def test_password_hashing_argon2id():
    password = "SecurePassword123!"
    pw_hash = hash_password(password)

    # Verify that the hash starts with argon2id prefix
    assert pw_hash.startswith("$argon2id$")
    assert verify_password(password, pw_hash) is True
    assert verify_password("WrongPassword!", pw_hash) is False
    assert verify_password("", pw_hash) is False


def test_jwt_access_token_creation_and_verification():
    token = create_access_token(user_id=42, email="user42@example.com")
    payload = verify_access_token(token)

    assert payload["sub"] == "42"
    assert payload["email"] == "user42@example.com"
    assert payload["type"] == "access"
    assert "exp" in payload
    assert "iat" in payload


def test_jwt_access_token_expiry():
    # Expired token with negative timedelta
    expired_token = create_access_token(
        user_id=1,
        email="test@example.com",
        expires_delta=timedelta(seconds=-10)
    )
    with pytest.raises(Exception):
        verify_access_token(expired_token)


def test_user_registration_success():
    payload = {
        "email": "test_user1@example.com",
        "password": "Password123!",
        "full_name": "Test User One"
    }
    response = client.post("/api/auth/register", json=payload)
    assert response.status_code == 201
    data = response.json()

    assert "access_token" in data
    assert "refresh_token" in data
    assert data["token_type"] == "bearer"
    assert data["user"]["email"] == "test_user1@example.com"
    assert data["user"]["full_name"] == "Test User One"
    assert data["user"]["is_active"] is True
    assert "password_hash" not in data["user"]


def test_user_registration_duplicate_email():
    payload = {
        "email": "test_dup@example.com",
        "password": "Password123!",
        "full_name": "Duplicate Test"
    }
    # First registration
    resp1 = client.post("/api/auth/register", json=payload)
    assert resp1.status_code == 201

    # Second registration with same email (even with case difference)
    payload_dup = {
        "email": "TEST_DUP@example.com",
        "password": "DifferentPassword123!",
    }
    resp2 = client.post("/api/auth/register", json=payload_dup)
    assert resp2.status_code == 409
    assert "already exists" in resp2.json()["detail"].lower()


def test_user_registration_validation_errors():
    # Password too short (< 8 chars)
    resp = client.post("/api/auth/register", json={
        "email": "test_short@example.com",
        "password": "short"
    })
    assert resp.status_code == 422

    # Invalid email format
    resp2 = client.post("/api/auth/register", json={
        "email": "not-an-email",
        "password": "ValidPassword123!"
    })
    assert resp2.status_code == 422


def test_user_login_success_and_failure():
    # Register user
    reg_payload = {
        "email": "test_login@example.com",
        "password": "CorrectPassword123!",
        "full_name": "Login Tester"
    }
    reg_resp = client.post("/api/auth/register", json=reg_payload)
    assert reg_resp.status_code == 201

    # Login with correct credentials
    login_resp = client.post("/api/auth/login", json={
        "email": "test_login@example.com",
        "password": "CorrectPassword123!"
    })
    assert login_resp.status_code == 200
    login_data = login_resp.json()
    assert "access_token" in login_data
    assert "refresh_token" in login_data
    assert login_data["user"]["email"] == "test_login@example.com"

    # Login with wrong password
    wrong_pw_resp = client.post("/api/auth/login", json={
        "email": "test_login@example.com",
        "password": "WrongPassword999!"
    })
    assert wrong_pw_resp.status_code == 401
    assert "invalid email or password" in wrong_pw_resp.json()["detail"].lower()

    # Login with non-existent user
    wrong_user_resp = client.post("/api/auth/login", json={
        "email": "test_nonexistent@example.com",
        "password": "Password123!"
    })
    assert wrong_user_resp.status_code == 401
    assert "invalid email or password" in wrong_user_resp.json()["detail"].lower()


def test_get_current_user_profile():
    # Register and get access token
    reg_resp = client.post("/api/auth/register", json={
        "email": "test_profile@example.com",
        "password": "Password123!",
        "full_name": "Profile User"
    })
    tokens = reg_resp.json()
    access_token = tokens["access_token"]

    # Call /api/auth/me with Bearer token
    headers = {"Authorization": f"Bearer {access_token}"}
    me_resp = client.get("/api/auth/me", headers=headers)
    assert me_resp.status_code == 200
    me_data = me_resp.json()
    assert me_data["email"] == "test_profile@example.com"
    assert me_data["full_name"] == "Profile User"
    assert "id" in me_data

    # Call /api/auth/me without token -> 401 or 403
    unauth_resp = client.get("/api/auth/me")
    assert unauth_resp.status_code in (401, 403)

    # Call /api/auth/me with invalid token -> 401
    bad_token_resp = client.get("/api/auth/me", headers={"Authorization": "Bearer invalid.jwt.token"})
    assert bad_token_resp.status_code == 401


def test_refresh_token_rotation():
    # Register
    reg_resp = client.post("/api/auth/register", json={
        "email": "test_rotation@example.com",
        "password": "Password123!",
    })
    refresh_token_1 = reg_resp.json()["refresh_token"]

    # Exchange refresh_token_1 for new token pair
    rot_resp = client.post("/api/auth/refresh", json={"refresh_token": refresh_token_1})
    assert rot_resp.status_code == 200
    rot_data = rot_resp.json()
    assert "access_token" in rot_data
    assert "refresh_token" in rot_data
    refresh_token_2 = rot_data["refresh_token"]
    assert refresh_token_2 != refresh_token_1

    # Verify new access token works
    headers = {"Authorization": f"Bearer {rot_data['access_token']}"}
    me_resp = client.get("/api/auth/me", headers=headers)
    assert me_resp.status_code == 200


def test_refresh_token_reuse_detection():
    # Register
    reg_resp = client.post("/api/auth/register", json={
        "email": "test_reuse@example.com",
        "password": "Password123!",
    })
    token_1 = reg_resp.json()["refresh_token"]

    # Legitimate client rotates token_1 -> gets token_2
    rot_resp = client.post("/api/auth/refresh", json={"refresh_token": token_1})
    assert rot_resp.status_code == 200
    token_2 = rot_resp.json()["refresh_token"]

    # Attacker tries to use already-revoked token_1!
    reuse_resp = client.post("/api/auth/refresh", json={"refresh_token": token_1})
    assert reuse_resp.status_code == 401
    assert "compromised" in reuse_resp.json()["detail"].lower() or "suspicious" in reuse_resp.json()["detail"].lower()

    # Reuse detection should have revoked the entire family, so token_2 is now ALSO revoked!
    token_2_resp = client.post("/api/auth/refresh", json={"refresh_token": token_2})
    assert token_2_resp.status_code == 401


def test_logout():
    # Register
    reg_resp = client.post("/api/auth/register", json={
        "email": "test_logout@example.com",
        "password": "Password123!",
    })
    refresh_token = reg_resp.json()["refresh_token"]

    # Logout
    logout_resp = client.post("/api/auth/logout", json={"refresh_token": refresh_token})
    assert logout_resp.status_code == 200
    assert logout_resp.json()["message"] == "Logged out successfully"

    # Trying to refresh with the logged out token should fail
    refresh_resp = client.post("/api/auth/refresh", json={"refresh_token": refresh_token})
    assert refresh_resp.status_code == 401
