from __future__ import annotations

import re
import uuid
from typing import Any, List, Optional

from rank_bm25 import BM25Okapi
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Document, DocumentChunkMetadata, TeamMember, User
from app.rag.embeddings import embedding_service
from app.rag.vector_store import vector_store
from app.schemas.document import DocumentSearchHit


def _tokenize(text: str) -> List[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def get_accessible_document_ids(
    db: Session,
    user: User,
    requested_doc_ids: Optional[List[uuid.UUID]] = None,
    file_type: Optional[str] = None,
) -> List[Document]:
    """Enforce strict organization, team, and owner isolation for document access."""
    user_team_ids = [
        row[0]
        for row in db.execute(
            select(TeamMember.team_id).where(TeamMember.user_id == user.id)
        ).all()
    ]

    stmt = select(Document).where(
        Document.organization_id == user.organization_id,
        Document.status == "indexed",
    )
    if "administrator" not in user.role_names:
        access_conds = [
            Document.uploaded_by == user.id,
            Document.access_scope == "organization",
        ]
        if user_team_ids:
            access_conds.append(Document.team_id.in_(user_team_ids))
        stmt = stmt.where(or_(*access_conds))

    if requested_doc_ids:
        stmt = stmt.where(Document.id.in_(requested_doc_ids))
    if file_type:
        stmt = stmt.where(Document.file_type == file_type.lower().lstrip("."))

    return list(db.execute(stmt).scalars().all())


def hybrid_retrieve(
    db: Session,
    *,
    user: User,
    query: str,
    top_k: int = 6,
    document_ids: Optional[List[uuid.UUID]] = None,
    file_type: Optional[str] = None,
    use_hybrid: bool = True,
) -> tuple[List[DocumentSearchHit], dict[str, Any]]:
    """
    Execute hybrid retrieval (ChromaDB semantic similarity + BM25 lexical scoring + RRF fusion)
    strictly scoped to documents accessible by the current user and organization.
    """
    accessible_docs = get_accessible_document_ids(
        db, user, requested_doc_ids=document_ids, file_type=file_type
    )
    if not accessible_docs:
        return [], {
            "accessible_documents": 0,
            "vector_candidates": 0,
            "lexical_candidates": 0,
            "mean_relevance": 0.0,
            "max_relevance": 0.0,
            "sufficient_evidence": False,
        }

    doc_map = {doc.id: doc for doc in accessible_docs}
    doc_id_strs = [str(doc.id) for doc in accessible_docs]

    # 1. Semantic retrieval via ChromaDB
    query_vec = embedding_service.embed_query(query)
    vector_hits = vector_store.query(
        query_embedding=query_vec,
        organization_id=str(user.organization_id),
        n_results=max(top_k * 3, 15),
        document_ids=doc_id_strs,
        file_type=file_type,
    )
    vector_rank: dict[str, int] = {}
    vector_scores: dict[str, float] = {}
    for rank_idx, vh in enumerate(vector_hits, start=1):
        cid = vh["chroma_id"]
        vector_rank[cid] = rank_idx
        vector_scores[cid] = vh["vector_score"]

    # 2. Load candidate chunks for accessible documents (enables BM25 + exact metadata)
    chunks = list(
        db.execute(
            select(DocumentChunkMetadata).where(
                DocumentChunkMetadata.document_id.in_(list(doc_map.keys()))
            )
        )
        .scalars()
        .all()
    )
    chunk_by_chroma_id = {c.chroma_id: c for c in chunks}

    lexical_scores: dict[str, float] = {}
    lexical_rank: dict[str, int] = {}
    if use_hybrid and chunks:
        tokenized_corpus = [_tokenize(c.full_content) for c in chunks]
        q_tokens = _tokenize(query)
        if q_tokens and any(tokenized_corpus):
            bm25 = BM25Okapi(tokenized_corpus)
            raw_scores = bm25.get_scores(q_tokens)
            max_bm25 = max(raw_scores) if len(raw_scores) > 0 else 0.0
            scored_pairs = []
            for ch, sc in zip(chunks, raw_scores):
                norm_sc = (float(sc) / max_bm25) if max_bm25 > 0 else 0.0
                lexical_scores[ch.chroma_id] = round(norm_sc, 4)
                if norm_sc > 0:
                    scored_pairs.append((ch.chroma_id, norm_sc))
            scored_pairs.sort(key=lambda x: x[1], reverse=True)
            for rank_idx, (cid, _) in enumerate(scored_pairs[: max(top_k * 3, 15)], start=1):
                lexical_rank[cid] = rank_idx

    # 3. Reciprocal Rank Fusion + blended relevance reranking
    candidate_ids = set(vector_rank.keys()) | set(lexical_rank.keys())
    fused: list[tuple[str, float]] = []
    for cid in candidate_ids:
        if cid not in chunk_by_chroma_id:
            continue
        rrf = 0.0
        if cid in vector_rank:
            rrf += 1.0 / (60.0 + vector_rank[cid])
        if cid in lexical_rank:
            rrf += 1.0 / (60.0 + lexical_rank[cid])
        v_sc = vector_scores.get(cid, 0.0)
        l_sc = lexical_scores.get(cid, 0.0)
        blended = round(min(1.0, (0.65 * v_sc + 0.35 * l_sc) + (rrf * 2.0)), 4)
        fused.append((cid, blended))

    fused.sort(key=lambda item: item[1], reverse=True)
    top_items = fused[:top_k]

    hits: List[DocumentSearchHit] = []
    touched_doc_ids: set[uuid.UUID] = set()
    for cid, score in top_items:
        ch = chunk_by_chroma_id[cid]
        doc = doc_map[ch.document_id]
        touched_doc_ids.add(doc.id)
        hits.append(
            DocumentSearchHit(
                chunk_id=ch.id,
                document_id=doc.id,
                document_title=doc.title,
                filename=doc.original_filename,
                page_number=ch.page_number,
                section_title=ch.section_title,
                excerpt=ch.full_content,
                relevance_score=score,
                vector_score=vector_scores.get(cid, 0.0),
                lexical_score=lexical_scores.get(cid, 0.0),
            )
        )

    # Increment genuine document access count
    for doc_id in touched_doc_ids:
        doc_map[doc_id].access_count += 1
    if touched_doc_ids:
        db.commit()

    max_rel = max((h.relevance_score for h in hits), default=0.0)
    mean_rel = round(sum(h.relevance_score for h in hits) / len(hits), 4) if hits else 0.0
    sufficient = bool(hits and max_rel >= 0.25)

    metrics = {
        "accessible_documents": len(accessible_docs),
        "vector_candidates": len(vector_hits),
        "lexical_candidates": len(lexical_rank),
        "returned_hits": len(hits),
        "mean_relevance": mean_rel,
        "max_relevance": round(max_rel, 4),
        "sufficient_evidence": sufficient,
    }
    return hits, metrics


def answer_from_rag_hits(
    *, query: str, hits: List[DocumentSearchHit], sufficient: bool
) -> tuple[str, str]:
    """
    Generate a grounded answer from retrieved chunks.
    Never hallucinates or invents citations; clearly states insufficient evidence when appropriate.
    """
    settings = get_settings()
    if not hits or not sufficient:
        return (
            "The available documents do not contain enough relevant information to reliably answer this question.",
            "insufficient_evidence",
        )

    evidence_blocks = []
    for idx, h in enumerate(hits, start=1):
        loc = f"Page {h.page_number}" if h.page_number else (h.section_title or "Section")
        evidence_blocks.append(
            f"[{idx}] Document: {h.filename} ({loc}, score={h.relevance_score:.2f})\n{h.excerpt}"
        )
    context_str = "\n\n".join(evidence_blocks)

    if settings.is_llm_configured():
        from app.agents.llm_factory import get_chat_model

        llm = get_chat_model()
        prompt = (
            "You are a factual document intelligence assistant. Answer the user's question using ONLY "
            "the provided evidence passages. Cite sources inline as [1], [2], etc. If the passages do not "
            "contain enough information, explicitly state that the available documents do not contain enough information.\n\n"
            f"Question: {query}\n\nEvidence:\n{context_str}"
        )
        msg = llm.invoke(prompt)
        content = msg.content if isinstance(msg.content, str) else str(msg.content)
        return content, "llm_grounded"

    # Development extractive mode (does not fabricate LLM synthesis)
    passages = "\n".join(
        f"- [{idx}] {h.filename} ({f'p.{h.page_number}' if h.page_number else h.section_title or 'excerpt'}, "
        f"score {h.relevance_score:.2f}): {h.excerpt[:380].strip()}"
        for idx, h in enumerate(hits[:4], start=1)
    )
    return (
        "LLM API key is not configured (Development Extractive Mode). "
        "Showing verbatim retrieved passages from ChromaDB without synthetic generation:\n\n"
        f"{passages}",
        "development_extractive",
    )
