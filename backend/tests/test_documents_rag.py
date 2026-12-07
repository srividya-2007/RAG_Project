from __future__ import annotations

from tests.conftest import signup_and_login


def test_document_upload_validation_and_hybrid_rag(client):
    res_auth = signup_and_login(
        client, email="rag_user@example.com", role="researcher", org="Org Alpha"
    )
    other_org_auth = signup_and_login(
        client, email="other_org@example.com", role="researcher", org="Org Beta"
    )
    headers = {"Authorization": f"Bearer {res_auth['access_token']}"}
    other_headers = {"Authorization": f"Bearer {other_org_auth['access_token']}"}

    # Reject unsupported file extension
    bad_ext = client.post(
        "/api/documents/upload",
        headers=headers,
        files={"file": ("malware.exe", b"MZ\x90\x00", "application/octet-stream")},
    )
    assert bad_ext.status_code == 400

    # Reject fake PDF header
    fake_pdf = client.post(
        "/api/documents/upload",
        headers=headers,
        files={"file": ("fake.pdf", b"not-a-pdf-header", "application/pdf")},
    )
    assert fake_pdf.status_code == 400

    # Valid TXT upload & ChromaDB indexing
    doc_bytes = (
        b"ResearchIQ Architecture Overview.\n\n"
        b"ChromaDB stores dense 384-dimensional vector embeddings alongside organization_id metadata "
        b"to enforce strict multi-tenant data isolation. Hybrid retrieval fuses semantic cosine similarity "
        b"with BM25 lexical ranking via Reciprocal Rank Fusion."
    )
    up = client.post(
        "/api/documents/upload",
        headers=headers,
        data={"title": "Architecture Spec", "access_scope": "private"},
        files={"file": ("architecture.txt", doc_bytes, "text/plain")},
    )
    assert up.status_code == 201, up.text
    doc_data = up.json()
    assert doc_data["status"] == "indexed"
    assert doc_data["chunk_count"] >= 1

    # Hybrid semantic + lexical RAG search returns real citations
    search = client.post(
        "/api/documents/search",
        headers=headers,
        json={
            "query": "How does ChromaDB enforce multi-tenant isolation?",
            "top_k": 3,
            "use_hybrid": True,
            "answer_question": True,
        },
    )
    assert search.status_code == 200, search.text
    body = search.json()
    assert body["sufficient_evidence"] is True
    assert len(body["hits"]) >= 1
    assert body["hits"][0]["filename"] == "architecture.txt"
    assert body["hits"][0]["relevance_score"] > 0

    # Organization isolation: Org Beta must NOT retrieve Org Alpha's document
    isolated = client.post(
        "/api/documents/search",
        headers=other_headers,
        json={"query": "ChromaDB multi-tenant isolation", "top_k": 3, "answer_question": True},
    )
    assert isolated.status_code == 200
    assert len(isolated.json()["hits"]) == 0
    assert isolated.json()["sufficient_evidence"] is False
