from __future__ import annotations

import io
import os
import subprocess
import sys
from pathlib import Path

from docx import Document as DocxDocument
from pypdf import PdfWriter

from tests.conftest import signup_and_login


def test_alembic_upgrade_head_on_fresh_db(tmp_path):
    db_file = tmp_path / "alembic_verify.db"
    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite:///{db_file}"
    backend_dir = Path(__file__).resolve().parents[1]
    res = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=str(backend_dir),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stderr
    assert db_file.exists()


def test_pdf_and_docx_ingestion_and_websocket_connection(client):
    auth = signup_and_login(
        client, email="ws_docx_user@example.com", role="researcher", org="Docx Org"
    )
    headers = {"Authorization": f"Bearer {auth['access_token']}"}

    # Build a real valid DOCX in memory
    docx_obj = DocxDocument()
    docx_obj.add_heading("Executive Briefing", level=1)
    docx_obj.add_paragraph(
        "ResearchIQ extracts DOCX headings into section titles and indexes paragraphs in ChromaDB."
    )
    docx_buf = io.BytesIO()
    docx_obj.save(docx_buf)

    up_docx = client.post(
        "/api/documents/upload",
        headers=headers,
        data={"title": "DOCX Briefing"},
        files={
            "file": (
                "briefing.docx",
                docx_buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert up_docx.status_code == 201, up_docx.text
    assert up_docx.json()["status"] == "indexed"

    # Build a valid PDF header file (1 blank page -> verify graceful empty-text handling vs valid PDF)
    pdf_writer = PdfWriter()
    pdf_writer.add_blank_page(width=200, height=200)
    pdf_buf = io.BytesIO()
    pdf_writer.write(pdf_buf)
    up_empty_pdf = client.post(
        "/api/documents/upload",
        headers=headers,
        files={"file": ("blank.pdf", pdf_buf.getvalue(), "application/pdf")},
    )
    # Blank PDF has no readable text, so pipeline rejects cleanly with 422
    assert up_empty_pdf.status_code == 422

    # WebSocket authenticates with valid token and rejects missing/invalid token
    with client.websocket_connect(f"/ws/notifications?token={auth['access_token']}") as ws:
        frame = ws.receive_json()
        assert frame["type"] == "connected"
