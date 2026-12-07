from __future__ import annotations

import hashlib
import uuid
from pathlib import Path
from typing import List, Optional

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Document, DocumentChunkMetadata, SystemConfig, User
from app.rag.chunker import chunk_segments
from app.rag.embeddings import embedding_service
from app.rag.extractors import extract_document_segments
from app.rag.vector_store import vector_store
from app.security.audit import record_audit_log
from app.security.sanitization import sanitize_text, validate_uploaded_file
from app.services.notification_service import create_notification


def _get_chunk_config(db: Session) -> tuple[int, int]:
    row = db.execute(select(SystemConfig).where(SystemConfig.key == "rag_settings")).scalar_one_or_none()
    if row and isinstance(row.value_json, dict):
        return (
            int(row.value_json.get("chunk_size", 750)),
            int(row.value_json.get("chunk_overlap", 120)),
        )
    return 750, 120


async def ingest_uploaded_document(
    db: Session,
    *,
    user: User,
    file: UploadFile,
    title: Optional[str] = None,
    access_scope: str = "private",
    team_id: Optional[uuid.UUID] = None,
    ip_address: Optional[str] = None,
) -> Document:
    settings = get_settings()
    raw_bytes = await file.read()
    file_type, safe_original_name = validate_uploaded_file(
        file.filename or "upload.txt", raw_bytes, settings.max_upload_size_bytes
    )

    if access_scope not in {"private", "team", "organization"}:
        access_scope = "private"

    upload_dir = Path(settings.upload_dir) / str(user.organization_id)
    upload_dir.mkdir(parents=True, exist_ok=True)
    doc_id = uuid.uuid4()
    stored_filename = f"{doc_id}.{file_type}"
    target_path = upload_dir / stored_filename
    target_path.write_bytes(raw_bytes)

    sha256_hash = hashlib.sha256(raw_bytes).hexdigest()
    doc_title = sanitize_text(title or Path(safe_original_name).stem, allow_newlines=False)

    doc = Document(
        id=doc_id,
        organization_id=user.organization_id,
        uploaded_by=user.id,
        team_id=team_id,
        title=doc_title[:255],
        original_filename=safe_original_name[:255],
        stored_filename=stored_filename,
        file_type=file_type,
        file_size_bytes=len(raw_bytes),
        sha256_hash=sha256_hash,
        status="processing",
        access_scope=access_scope,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    try:
        segments, page_count = extract_document_segments(file_type, raw_bytes)
        chunk_size, chunk_overlap = _get_chunk_config(db)
        chunks = chunk_segments(segments, chunk_size=chunk_size, chunk_overlap=chunk_overlap)

        if not chunks:
            raise ValueError("No readable text content could be extracted from the uploaded file.")

        texts = [c.content for c in chunks]
        embeddings = embedding_service.embed_texts(texts)

        chroma_ids: List[str] = []
        metadatas: List[dict] = []
        for c in chunks:
            cid = f"{doc.id}_{c.chunk_index}"
            chroma_ids.append(cid)
            meta = {
                "organization_id": str(user.organization_id),
                "uploaded_by": str(user.id),
                "document_id": str(doc.id),
                "filename": doc.original_filename,
                "file_type": doc.file_type,
                "access_scope": doc.access_scope,
                "chunk_index": c.chunk_index,
                "page_number": c.page_number or 0,
                "section_title": c.section_title or "",
            }
            metadatas.append(meta)
            db.add(
                DocumentChunkMetadata(
                    document_id=doc.id,
                    organization_id=user.organization_id,
                    chunk_index=c.chunk_index,
                    chroma_id=cid,
                    page_number=c.page_number,
                    section_title=c.section_title,
                    content_preview=c.content[:390],
                    full_content=c.content,
                    token_count=c.token_count,
                    metadata_json=meta,
                )
            )

        vector_store.upsert_chunks(
            ids=chroma_ids,
            embeddings=embeddings,
            documents=texts,
            metadatas=metadatas,
        )

        # Deterministic extractive document summary (upgraded with LLM if configured)
        lead_text = " ".join(c.content for c in chunks[:2])[:550].strip()
        doc.summary = lead_text + ("..." if len(lead_text) >= 550 else "")
        doc.page_count = page_count
        doc.chunk_count = len(chunks)
        doc.status = "indexed"
        db.commit()
        db.refresh(doc)

        create_notification(
            db,
            user_id=user.id,
            organization_id=user.organization_id,
            category="document_processed",
            title="Document Indexed",
            message=f"'{doc.title}' ({doc.chunk_count} chunks) is indexed in ChromaDB and ready for RAG.",
            severity="success",
            link="/documents",
        )
        record_audit_log(
            db,
            action="document_uploaded",
            resource_type="document",
            resource_id=str(doc.id),
            user_id=user.id,
            organization_id=user.organization_id,
            details={"filename": doc.original_filename, "chunks": doc.chunk_count},
            ip_address=ip_address,
            status_code=201,
        )
        return doc
    except Exception as exc:
        doc.status = "failed"
        doc.error_message = str(exc)
        db.commit()
        create_notification(
            db,
            user_id=user.id,
            organization_id=user.organization_id,
            category="document_failed",
            title="Document Processing Failed",
            message=f"Failed to index '{doc.original_filename}': {exc}",
            severity="error",
            link="/documents",
        )
        raise HTTPException(
            status_code=422,
            detail=f"Document processing failed: {exc}",
        ) from exc


def delete_document_by_id(
    db: Session, *, user: User, document_id: uuid.UUID, ip_address: Optional[str] = None
) -> None:
    doc = db.execute(
        select(Document).where(
            Document.id == document_id,
            Document.organization_id == user.organization_id,
        )
    ).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")

    if doc.uploaded_by != user.id and "administrator" not in user.role_names:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only delete documents you uploaded.",
        )

    settings = get_settings()
    stored_path = Path(settings.upload_dir) / str(doc.organization_id) / doc.stored_filename
    if stored_path.exists():
        stored_path.unlink(missing_ok=True)

    vector_store.delete_document_chunks(str(doc.id))
    db.delete(doc)
    db.commit()

    record_audit_log(
        db,
        action="document_deleted",
        resource_type="document",
        resource_id=str(document_id),
        user_id=user.id,
        organization_id=user.organization_id,
        ip_address=ip_address,
    )
