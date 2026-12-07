from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Tuple

import nh3
from fastapi import HTTPException, status

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".csv"}
SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def sanitize_text(value: str, allow_newlines: bool = True) -> str:
    """Strip unsafe HTML/XSS tags and normalize text inputs."""
    if not value:
        return ""
    cleaned = nh3.clean(value, tags=set())
    if not allow_newlines:
        cleaned = " ".join(cleaned.splitlines())
    return cleaned.strip()


def sanitize_filename(filename: str) -> str:
    base = os.path.basename(filename or "document.txt")
    cleaned = SAFE_FILENAME_RE.sub("_", base).strip("._")
    return cleaned or "document.txt"


def validate_uploaded_file(
    filename: str, content: bytes, max_size_bytes: int
) -> Tuple[str, str]:
    """
    Validate extension, file size, and magic-byte / structural integrity.
    Returns (normalized_file_type, safe_original_filename).
    """
    if not filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file must have a valid filename.",
        )

    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{ext}'. Allowed formats: PDF, DOCX, TXT, CSV.",
        )

    if len(content) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    if len(content) > max_size_bytes:
        max_mb = max_size_bytes // (1024 * 1024)
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum allowed size of {max_mb} MB.",
        )

    # Signature / content inspection
    if ext == ".pdf":
        if not content.lstrip().startswith(b"%PDF-"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File extension is .pdf, but file signature is not a valid PDF header.",
            )
    elif ext == ".docx":
        # DOCX is a ZIP container (PK\x03\x04)
        if not content.startswith(b"PK\x03\x04"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File extension is .docx, but content is not a valid OOXML archive.",
            )
    elif ext in {".txt", ".csv"}:
        if b"\x00" in content[:4096]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Binary data detected inside text/CSV upload.",
            )
        try:
            content.decode("utf-8")
        except UnicodeDecodeError:
            try:
                content.decode("latin-1")
            except UnicodeDecodeError as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Text/CSV file could not be decoded as valid text.",
                ) from exc

    return ext.lstrip("."), sanitize_filename(filename)
