from __future__ import annotations

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.auth.dependencies import require_permissions
from app.database.session import get_db
from app.models import Document, TeamMember, User
from app.rag.pipeline import answer_from_rag_hits, hybrid_retrieve
from app.schemas.document import (
    DocumentChunkResponse,
    DocumentDetailResponse,
    DocumentResponse,
    DocumentSearchRequest,
    DocumentSearchResponse,
)
from app.services.document_service import delete_document_by_id, ingest_uploaded_document

router = APIRouter(prefix="/documents", tags=["Documents & RAG"])


def _to_doc_response(doc: Document) -> DocumentResponse:
    return DocumentResponse(
        id=doc.id,
        organization_id=doc.organization_id,
        uploaded_by=doc.uploaded_by,
        team_id=doc.team_id,
        title=doc.title,
        original_filename=doc.original_filename,
        file_type=doc.file_type,
        file_size_bytes=doc.file_size_bytes,
        page_count=doc.page_count,
        chunk_count=doc.chunk_count,
        access_count=doc.access_count,
        status=doc.status,
        access_scope=doc.access_scope,
        summary=doc.summary,
        error_message=doc.error_message,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
    )


@router.post("/upload", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    request: Request,
    file: UploadFile = File(...),
    title: Optional[str] = Form(default=None),
    access_scope: str = Form(default="private"),
    team_id: Optional[uuid.UUID] = Form(default=None),
    current_user: User = Depends(require_permissions("documents:upload")),
    db: Session = Depends(get_db),
) -> DocumentResponse:
    doc = await ingest_uploaded_document(
        db,
        user=current_user,
        file=file,
        title=title,
        access_scope=access_scope,
        team_id=team_id,
        ip_address=request.client.host if request.client else None,
    )
    return _to_doc_response(doc)


@router.get("", response_model=list[DocumentResponse])
def list_documents(
    file_type: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    current_user: User = Depends(require_permissions("documents:view")),
    db: Session = Depends(get_db),
) -> list[DocumentResponse]:
    user_team_ids = [
        row[0]
        for row in db.execute(
            select(TeamMember.team_id).where(TeamMember.user_id == current_user.id)
        ).all()
    ]
    stmt = select(Document).where(Document.organization_id == current_user.organization_id)
    if "administrator" not in current_user.role_names:
        conds = [
            Document.uploaded_by == current_user.id,
            Document.access_scope == "organization",
        ]
        if user_team_ids:
            conds.append(Document.team_id.in_(user_team_ids))
        stmt = stmt.where(or_(*conds))

    if file_type:
        stmt = stmt.where(Document.file_type == file_type.lower().lstrip("."))
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(Document.title.ilike(pattern), Document.original_filename.ilike(pattern))
        )

    docs = db.execute(stmt.order_by(Document.created_at.desc())).scalars().all()
    return [_to_doc_response(d) for d in docs]


@router.get("/{document_id}", response_model=DocumentDetailResponse)
def get_document(
    document_id: uuid.UUID,
    current_user: User = Depends(require_permissions("documents:view")),
    db: Session = Depends(get_db),
) -> DocumentDetailResponse:
    doc = db.execute(
        select(Document)
        .options(selectinload(Document.chunks))
        .where(
            Document.id == document_id,
            Document.organization_id == current_user.organization_id,
        )
    ).scalar_one_or_none()
    if not doc:
        from fastapi import HTTPException

        raise HTTPException(status_code=404, detail="Document not found.")

    if (
        "administrator" not in current_user.role_names
        and doc.uploaded_by != current_user.id
        and doc.access_scope == "private"
    ):
        from fastapi import HTTPException

        raise HTTPException(status_code=403, detail="Access denied to private document.")

    doc.access_count += 1
    db.commit()

    return DocumentDetailResponse(
        **_to_doc_response(doc).model_dump(),
        chunks=[
            DocumentChunkResponse(
                id=c.id,
                document_id=c.document_id,
                chunk_index=c.chunk_index,
                page_number=c.page_number,
                section_title=c.section_title,
                content_preview=c.content_preview,
                full_content=c.full_content,
                token_count=c.token_count,
            )
            for c in sorted(doc.chunks, key=lambda x: x.chunk_index)
        ],
    )


@router.delete("/{document_id}")
def remove_document(
    document_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(require_permissions("documents:view")),
    db: Session = Depends(get_db),
) -> dict:
    delete_document_by_id(
        db,
        user=current_user,
        document_id=document_id,
        ip_address=request.client.host if request.client else None,
    )
    return {"message": "Document and vector embeddings deleted."}


@router.post("/search", response_model=DocumentSearchResponse)
def search_documents(
    payload: DocumentSearchRequest,
    current_user: User = Depends(require_permissions("documents:search")),
    db: Session = Depends(get_db),
) -> DocumentSearchResponse:
    hits, metrics = hybrid_retrieve(
        db,
        user=current_user,
        query=payload.query,
        top_k=payload.top_k,
        document_ids=payload.document_ids,
        file_type=payload.file_type,
        use_hybrid=payload.use_hybrid,
    )
    grounded_answer = None
    answer_mode = "retrieval_only"
    if payload.answer_question:
        grounded_answer, answer_mode = answer_from_rag_hits(
            query=payload.query,
            hits=hits,
            sufficient=metrics["sufficient_evidence"],
        )

    return DocumentSearchResponse(
        query=payload.query,
        hits=hits,
        grounded_answer=grounded_answer,
        answer_mode=answer_mode,
        sufficient_evidence=metrics["sufficient_evidence"],
        retrieval_metrics=metrics,
    )
