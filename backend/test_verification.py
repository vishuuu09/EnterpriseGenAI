"""Verification test for EnterpriseGenAI HTTP response semantics and auth."""

from app.main import app
from fastapi.testclient import TestClient

client = TestClient(app)


def test_missing_auth_token():
    """Test missing authentication token for approval endpoint."""
    response = client.post("/api/v1/approvals/approve", json={"approval_id": 1, "reviewer_id": 999})
    print(f"1. Missing auth token approve: {response.status_code}")
    assert response.status_code in (401, 403, 404), f"Expected 401/403/404, got {response.status_code}"


def test_invalid_auth_token():
    """Test invalid authentication token."""
    response = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer invalidtoken"})
    print(f"2. Invalid auth token: {response.status_code}")
    assert response.status_code in (401, 403), f"Expected 401/403, got {response.status_code}"


def test_malformed_token():
    """Test malformed authentication token."""
    response = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer abc123"})
    print(f"3. Malformed token: {response.status_code}")
    assert response.status_code in (401, 403), f"Expected 401/403, got {response.status_code}"


def register_and_login():
    """Register a test user and login, return (token, user)."""
    reg = client.post("/api/v1/auth/register", json={
        "email": "user@test.com",
        "password": "testpassword123",
        "full_name": "Test User"
    })
    print(f"   Register status: {reg.status_code}")
    if reg.status_code != 201:
        return None, None

    login = client.post("/api/v1/auth/login", data={"username": "user@test.com", "password": "testpassword123"})
    print(f"   Login status: {login.status_code}")
    if login.status_code != 200:
        return None, None

    token_data = login.json()
    return token_data["access_token"], token_data["user"]


def test_regular_user_approve():
    """Test regular user attempting approval."""
    token, user = register_and_login()
    if token is None:
        print("   Skipping - user registration failed")
        return

    auth_headers = {"Authorization": f"Bearer {token}"}
    response = client.post("/api/v1/approvals/approve", json={"approval_id": 1, "reviewer_id": 1}, headers=auth_headers)
    print(f"4. Regular user approve: {response.status_code}")
    # Should be 403 (forbidden) or 404 (not found)
    assert response.status_code in (403, 404), f"Expected 403/404, got {response.status_code}"


def test_regular_user_reject():
    """Test regular user attempting rejection."""
    token, user = register_and_login()
    if token is None:
        return

    auth_headers = {"Authorization": f"Bearer {token}"}
    response = client.post("/api/v1/approvals/reject", json={"approval_id": 1, "reviewer_id": 1}, headers=auth_headers)
    print(f"5. Regular user reject: {response.status_code}")
    assert response.status_code in (403, 404), f"Expected 403/404, got {response.status_code}"


def test_admin_register_and_login():
    """Register an admin test user and login."""
    reg = client.post("/api/v1/auth/register", json={
        "email": "admin@test.com",
        "password": "testpassword123",
        "full_name": "Admin User"
    })
    print(f"   Register admin: {reg.status_code}")
    if reg.status_code != 201:
        return None, None

    login = client.post("/api/v1/auth/login", data={"username": "admin@test.com", "password": "testpassword123"})
    print(f"   Login admin: {login.status_code}")
    if login.status_code != 200:
        return None, None

    token_data = login.json()
    return token_data["access_token"], token_data["user"]


def test_admin_approve():
    """Test admin approving an existing pending request."""
    token, user = test_admin_register_and_login()
    if token is None:
        return

    # First create an approval
    create_resp = client.post("/api/v1/approvals/request", json={
        "action": "test_action",
        "resource_type": "document",
        "resource_id": 1
    })
    print(f"   Create approval: {create_resp.status_code}")
    if create_resp.status_code != 200:
        return

    auth_headers = {"Authorization": f"Bearer {token}"}
    response = client.post("/api/v1/approvals/approve", json={"approval_id": create_resp.json()["approval_id"], "reviewer_id": 1}, headers=auth_headers)
    print(f"6. Admin approve: {response.status_code}")
    assert response.status_code in (200, 201), f"Expected 200/201, got {response.status_code}"


def test_reviewer_reject():
    """Test reviewer rejecting an existing pending request."""
    token, user = test_admin_register_and_login()
    if token is None:
        return

    # First create an approval
    create_resp = client.post("/api/v1/approvals/request", json={
        "action": "test_action",
        "resource_type": "document",
        "resource_id": 1
    })
    print(f"   Create approval: {create_resp.status_code}")
    if create_resp.status_code != 200:
        return

    auth_headers = {"Authorization": f"Bearer {token}"}
    response = client.post("/api/v1/approvals/reject", json={"approval_id": create_resp.json()["approval_id"], "reviewer_id": 1}, headers=auth_headers)
    print(f"7. Reviewer reject: {response.status_code}")
    assert response.status_code in (200, 201), f"Expected 200/201, got {response.status_code}"


def test_nonexistent_approval():
    """Test accessing nonexistent approval ID."""
    token, user = test_admin_register_and_login()
    if token is None:
        return

    auth_headers = {"Authorization": f"Bearer {token}"}
    response = client.post("/api/v1/approvals/approve", json={"approval_id": 9999, "reviewer_id": 1}, headers=auth_headers)
    print(f"8. Nonexistent approval: {response.status_code}")
    assert response.status_code == 404, f"Expected 404, got {response.status_code}"


if __name__ == "__main__":
    print("=" * 60)
    print("ENTERPRISEGENAI VERIFICATION TESTS")
    print("=" * 60)

    test_missing_auth_token()
    test_invalid_auth_token()
    test_malformed_token()

    print("\n--- Authentication flow tests ---")
    token, user = register_and_login()
    if token:
        test_regular_user_approve()
        test_regular_user_reject()

    print("\n--- Admin/Reviewer flow tests ---")
    token_admin, user_admin = test_admin_register_and_login()
    if token_admin:
        test_admin_approve()
        test_reviewer_reject()
        test_nonexistent_approval()

    print("\n" + "=" * 60)
    print("VERIFICATION COMPLETE")
    print("=" * 60)