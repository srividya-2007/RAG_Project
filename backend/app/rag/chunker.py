from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.rag.extractors import ExtractedSegment


@dataclass
class TextChunk:
    chunk_index: int
    content: str
    page_number: Optional[int]
    section_title: Optional[str]
    token_count: int


def chunk_segments(
    segments: List[ExtractedSegment],
    chunk_size: int = 750,
    chunk_overlap: int = 120,
) -> List[TextChunk]:
    """Split extracted document segments into overlapping semantic chunks."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n\n", "\n", ". ", "; ", " ", ""],
    )
    chunks: List[TextChunk] = []
    idx = 0

    for seg in segments:
        if not seg.text.strip():
            continue
        pieces = splitter.split_text(seg.text)
        for piece in pieces:
            cleaned = piece.strip()
            if not cleaned:
                continue
            token_est = max(1, len(cleaned.split()))
            chunks.append(
                TextChunk(
                    chunk_index=idx,
                    content=cleaned,
                    page_number=seg.page_number,
                    section_title=seg.section_title,
                    token_count=token_est,
                )
            )
            idx += 1

    return chunks
