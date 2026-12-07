from __future__ import annotations

from tests.conftest import signup_and_login


def test_rbac_enforced_across_roles(client):
    researcher = signup_and_login(client, email="rbac_res@example.com", role="researcher")
    manager = signup_and_login(client, email="rbac_mgr@example.com", role="team_manager")
    admin_login_resp = client.post(
        "/api/auth/login",
        json={"email": "admin@researchiq.org", "password": "AdminStrongPassword123!"},
    )
    assert admin_login_resp.status_code == 200, admin_login_resp.text
    admin_login = admin_login_resp.json()

    # Researcher cannot access admin or security or team analytics endpoints
    assert (
        client.get(
            "/api/admin/users",
            headers={"Authorization": f"Bearer {researcher['access_token']}"},
        ).status_code
        == 403
    )
    assert (
        client.get(
            "/api/security/dashboard",
            headers={"Authorization": f"Bearer {researcher['access_token']}"},
        ).status_code
        == 403
    )
    assert (
        client.get(
            "/api/analytics/team",
            headers={"Authorization": f"Bearer {researcher['access_token']}"},
        ).status_code
        == 403
    )

    # Team manager CAN access team analytics, CANNOT access admin users
    assert (
        client.get(
            "/api/analytics/team",
            headers={"Authorization": f"Bearer {manager['access_token']}"},
        ).status_code
        == 200
    )
    assert (
        client.get(
            "/api/admin/users",
            headers={"Authorization": f"Bearer {manager['access_token']}"},
        ).status_code
        == 403
    )

    # Admin CAN access admin users, security dashboard, and system health
    assert (
        client.get(
            "/api/admin/users",
            headers={"Authorization": f"Bearer {admin_login['access_token']}"},
        ).status_code
        == 200
    )
    sec_dash = client.get(
        "/api/security/dashboard",
        headers={"Authorization": f"Bearer {admin_login['access_token']}"},
    )
    assert sec_dash.status_code == 200
    assert sec_dash.json()["summary"]["total_login_attempts"] >= 1
