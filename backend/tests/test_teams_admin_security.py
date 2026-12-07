from __future__ import annotations

from tests.conftest import signup_and_login


def test_team_management_task_assignment_and_report_review(client):
    mgr = signup_and_login(
        client, email="mgr_team@example.com", role="team_manager", org="Team Alpha Org"
    )
    res = signup_and_login(
        client, email="res_team@example.com", role="researcher", org="Team Alpha Org"
    )
    mgr_headers = {"Authorization": f"Bearer {mgr['access_token']}"}
    res_headers = {"Authorization": f"Bearer {res['access_token']}"}

    # Manager creates a team and adds researcher
    team_resp = client.post(
        "/api/teams",
        headers=mgr_headers,
        json={"name": "Security Analytics Team", "description": "Evaluates AI governance"},
    )
    assert team_resp.status_code == 201
    team_id = team_resp.json()["id"]

    add_resp = client.post(
        f"/api/teams/{team_id}/members",
        headers=mgr_headers,
        json={"user_id": res["user"]["id"], "role_in_team": "researcher"},
    )
    assert add_resp.status_code == 200
    assert len(add_resp.json()["members"]) == 2

    # Manager assigns task to researcher
    assign_resp = client.post(
        f"/api/teams/{team_id}/assign-task",
        headers=mgr_headers,
        json={
            "assignee_id": res["user"]["id"],
            "title": "Assess RAG Citations",
            "query": "Verify citation fidelity across uploaded policies",
            "mode": "document",
        },
    )
    assert assign_resp.status_code == 201

    # Researcher receives notification & creates report
    notes_resp = client.get("/api/notifications", headers=res_headers)
    assert notes_resp.status_code == 200
    assert any(n["category"] == "task_assigned" for n in notes_resp.json())

    rep_resp = client.post(
        "/api/reports",
        headers=res_headers,
        json={
            "title": "Citation Fidelity Review",
            "team_id": team_id,
            "executive_summary": "All sources verified against policy sections.",
            "conclusion": "Ready for manager sign-off.",
        },
    )
    assert rep_resp.status_code == 201
    report_id = rep_resp.json()["id"]

    # Researcher cannot approve own report
    forbid = client.post(
        f"/api/reports/{report_id}/review",
        headers=res_headers,
        json={"decision": "approved"},
    )
    assert forbid.status_code == 403

    # Manager approves report
    approve = client.post(
        f"/api/reports/{report_id}/review",
        headers=mgr_headers,
        json={"decision": "approved", "quality_score": 94.5},
    )
    assert approve.status_code == 200
    assert approve.json()["status"] == "approved"


def test_admin_system_health_config_and_audit_logs(client):
    admin_login = client.post(
        "/api/auth/login",
        json={"email": "admin@researchiq.org", "password": "AdminStrongPassword123!"},
    )
    assert admin_login.status_code == 200
    headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

    health = client.get("/api/admin/system-health", headers=headers)
    assert health.status_code == 200
    assert health.json()["database"]["status"] == "healthy"
    assert health.json()["vector_store"]["status"] == "healthy"

    cfg_update = client.put(
        "/api/admin/config",
        headers=headers,
        json={"llm_provider": "gemini", "llm_model": "gemini-2.5-flash", "chunk_size": 800},
    )
    assert cfg_update.status_code == 200
    assert cfg_update.json()["ai"]["llm_provider"] == "gemini"
    assert cfg_update.json()["rag"]["chunk_size"] == 800

    audits = client.get("/api/admin/audit-logs", headers=headers)
    assert audits.status_code == 200
    assert len(audits.json()) >= 1

    plat = client.get("/api/analytics/platform?days=30", headers=headers)
    assert plat.status_code == 200
    assert plat.json()["kpis"]["total_users"] >= 1
