from __future__ import annotations

from tests.conftest import signup_and_login


def test_langgraph_multi_agent_workflow_and_report_export(client):
    auth = signup_and_login(
        client, email="workflow_analyst@example.com", role="research_analyst", org="Workflow Org"
    )
    headers = {"Authorization": f"Bearer {auth['access_token']}"}

    # Upload evidence document first
    csv_data = (
        b"quarter,revenue_m,growth_pct,notes\n"
        b"Q1,12.4,14.2,Enterprise AI expansion drove growth\n"
        b"Q2,15.8,27.4,ChromaDB RAG deployment reduced search latency by 42%\n"
    )
    up = client.post(
        "/api/documents/upload",
        headers=headers,
        data={"title": "Quarterly Metrics CSV", "access_scope": "organization"},
        files={"file": ("metrics.csv", csv_data, "text/csv")},
    )
    assert up.status_code == 201

    # Run synchronous Deep Research workflow through LangGraph
    res = client.post(
        "/api/research/query?wait=true",
        headers=headers,
        json={
            "query": "What drove Q2 revenue growth and latency improvements?",
            "mode": "deep",
            "category": "financial_analysis",
            "generate_report": True,
        },
    )
    assert res.status_code == 201, res.text
    task = res.json()
    assert task["status"] == "completed"
    assert len(task["agent_executions"]) >= 6
    assert any(e["agent_name"] == "Supervisor Agent" for e in task["agent_executions"])
    assert any(e["agent_name"] == "Document Retrieval Agent" for e in task["agent_executions"])
    assert any(e["agent_name"] == "Fact-Checking Agent" for e in task["agent_executions"])
    assert len(task["citations_json"]) >= 1

    # Check report was auto-created and exportable as PDF & DOCX
    reports = client.get("/api/reports", headers=headers)
    assert reports.status_code == 200
    assert len(reports.json()) >= 1
    report_id = reports.json()[0]["id"]

    pdf_resp = client.get(f"/api/reports/{report_id}/export?format=pdf", headers=headers)
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF")

    docx_resp = client.get(f"/api/reports/{report_id}/export?format=docx", headers=headers)
    assert docx_resp.status_code == 200
    assert docx_resp.content.startswith(b"PK\x03\x04")

    # Verify analytics reflects real DB events
    overview = client.get("/api/analytics/overview?days=30", headers=headers)
    assert overview.status_code == 200
    assert overview.json()["research_tasks_completed"] >= 1
    assert overview.json()["documents_uploaded"] >= 1
