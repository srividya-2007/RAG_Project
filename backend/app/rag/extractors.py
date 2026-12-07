from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass
from typing import List, Optional

from docx import Document as DocxDocument
from pypdf import PdfReader


@dataclass
class ExtractedSegment:
    text: str
    page_number: Optional[int] = None
    section_title: Optional[str] = None


def clean_text(text: str) -> str:
    """Normalize control characters and excessive whitespace while preserving paragraph breaks."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_document_segments(file_type: str, content: bytes) -> tuple[List[ExtractedSegment], int]:
    """
    Extract structured text segments from PDF, DOCX, TXT, or CSV bytes.
    Returns (segments, page_or_section_count).
    """
    ft = file_type.lower().lstrip(".")

    if ft == "pdf":
        reader = PdfReader(io.BytesIO(content))
        segments: List[ExtractedSegment] = []
        for idx, page in enumerate(reader.pages, start=1):
            raw = page.extract_text() or ""
            cleaned = clean_text(raw)
            if cleaned:
                segments.append(
                    ExtractedSegment(
                        text=cleaned,
                        page_number=idx,
                        section_title=f"Page {idx}",
                    )
                )
        return segments, max(len(reader.pages), 1)

    if ft == "docx":
        doc = DocxDocument(io.BytesIO(content))
        segments = []
        current_section = "Introduction"
        buffer: List[str] = []

        for para in doc.paragraphs:
            txt = clean_text(para.text)
            if not txt:
                continue
            style_name = (para.style.name if para.style else "") or ""
            if style_name.lower().startswith("heading"):
                if buffer:
                    segments.append(
                        ExtractedSegment(
                            text="\n".join(buffer),
                            page_number=None,
                            section_title=current_section,
                        )
                    )
                    buffer = []
                current_section = txt[:200]
            else:
                buffer.append(txt)

        if buffer:
            segments.append(
                ExtractedSegment(
                    text="\n".join(buffer),
                    page_number=None,
                    section_title=current_section,
                )
            )

        for t_idx, table in enumerate(doc.tables, start=1):
            rows_txt = []
            for row in table.rows:
                cells = [clean_text(c.text) for c in row.cells]
                if any(cells):
                    rows_txt.append(" | ".join(cells))
            if rows_txt:
                segments.append(
                    ExtractedSegment(
                        text="\n".join(rows_txt),
                        page_number=None,
                        section_title=f"Table {t_idx}",
                    )
                )

        return segments, max(len(segments), 1)

    if ft == "csv":
        try:
            decoded = content.decode("utf-8")
        except UnicodeDecodeError:
            decoded = content.decode("latin-1")
        reader = csv.reader(io.StringIO(decoded))
        rows = list(reader)
        if not rows:
            return [], 1
        headers = rows[0]
        data_rows = rows[1:]
        segments = []
        batch_size = 20
        for start in range(0, max(len(data_rows), 1), batch_size):
            batch = data_rows[start : start + batch_size]
            if not batch and start == 0:
                text_block = "Columns: " + ", ".join(headers)
            else:
                lines = []
                for row_num, row in enumerate(batch, start=start + 1):
                    pairs = [
                        f"{headers[i] if i < len(headers) else f'col_{i}'}: {val}"
                        for i, val in enumerate(row)
                    ]
                    lines.append(f"Row {row_num}: " + "; ".join(pairs))
                text_block = "\n".join(lines)
            segments.append(
                ExtractedSegment(
                    text=clean_text(text_block),
                    page_number=None,
                    section_title=f"Rows {start + 1}-{start + len(batch)}",
                )
            )
        return segments, max(len(segments), 1)

    # TXT fallback
    try:
        decoded = content.decode("utf-8")
    except UnicodeDecodeError:
        decoded = content.decode("latin-1")
    cleaned = clean_text(decoded)
    if not cleaned:
        return [], 1
    paragraphs = [p.strip() for p in cleaned.split("\n\n") if p.strip()]
    segments = []
    block: List[str] = []
    sec_num = 1
    for para in paragraphs:
        block.append(para)
        if sum(len(x) for x in block) >= 1200:
            segments.append(
                ExtractedSegment(
                    text="\n\n".join(block),
                    page_number=None,
                    section_title=f"Section {sec_num}",
                )
            )
            block = []
            sec_num += 1
    if block:
        segments.append(
            ExtractedSegment(
                text="\n\n".join(block),
                page_number=None,
                section_title=f"Section {sec_num}",
            )
        )
    return segments, max(len(segments), 1)
