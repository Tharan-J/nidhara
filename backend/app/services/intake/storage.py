"""Secure document storage abstraction (local filesystem in dev, S3-compatible ready)."""

from abc import ABC, abstractmethod
import hashlib
from pathlib import Path
import re
import uuid

from app.core.config import get_settings
from app.core.exceptions import DocumentStorageError

ALLOWED_DOCUMENT_MIME_TYPES = {
    "image/jpeg",
    "image/png",
    "image/tiff",
    "image/webp",
    "application/pdf",
    "application/zip",
}

ALLOWED_EXTENSIONS_BY_MIME: dict[str, set[str]] = {
    "image/jpeg": {".jpg", ".jpeg"},
    "image/png": {".png"},
    "image/tiff": {".tiff", ".tif"},
    "image/webp": {".webp"},
    "application/pdf": {".pdf"},
    "application/zip": {".zip"},
}

_SAFE_SEGMENT_RE = re.compile(r"[^a-zA-Z0-9._-]+")


class DocumentStorageBackend(ABC):
    """Abstract binary storage backend keeping raw files outside PostgreSQL."""

    @abstractmethod
    def save(
        self,
        *,
        business_id: str,
        document_id: str,
        filename: str,
        mime_type: str,
        content: bytes,
    ) -> tuple[str, str]:
        """Persist bytes and return (storage_uri, sha256_hex)."""

    @abstractmethod
    def read(self, storage_uri: str) -> bytes:
        """Read bytes from storage_uri."""

    @abstractmethod
    def delete(self, storage_uri: str) -> None:
        """Delete a stored object (used for failure cleanup)."""


class LocalDocumentStorage(DocumentStorageBackend):
    """Filesystem-backed document storage with path-traversal protection."""

    def __init__(self, base_dir: str | Path | None = None, *, max_bytes: int | None = None) -> None:
        settings = get_settings()
        self.base_dir = Path(base_dir or settings.intake_storage_dir).resolve()
        self.max_bytes = max_bytes if max_bytes is not None else settings.intake_max_upload_bytes

    def validate_upload(self, *, filename: str, mime_type: str, content: bytes) -> None:
        if mime_type not in ALLOWED_DOCUMENT_MIME_TYPES:
            raise DocumentStorageError(
                f"Unsupported mime_type '{mime_type}'. Allowed: {sorted(ALLOWED_DOCUMENT_MIME_TYPES)}"
            )
        if not content:
            raise DocumentStorageError("Uploaded document is empty.")
        if len(content) > self.max_bytes:
            raise DocumentStorageError(
                f"Document size {len(content)} exceeds limit of {self.max_bytes} bytes."
            )
        if not filename or not filename.strip():
            raise DocumentStorageError("Filename is required.")
        ext = Path(filename).suffix.lower()
        allowed_exts = ALLOWED_EXTENSIONS_BY_MIME.get(mime_type, set())
        if ext not in allowed_exts:
            raise DocumentStorageError(
                f"File extension '{ext}' does not match mime_type '{mime_type}'."
            )
        # Magic-byte signature check
        if mime_type == "application/pdf" and not content.startswith(b"%PDF-"):
            raise DocumentStorageError("Invalid PDF file signature.")
        if mime_type == "image/png" and not content.startswith(b"\x89PNG\r\n\x1a\n"):
            raise DocumentStorageError("Invalid PNG file signature.")
        if mime_type == "image/jpeg" and not content.startswith(b"\xff\xd8\xff"):
            raise DocumentStorageError("Invalid JPEG file signature.")
        if mime_type == "image/tiff" and not (
            content.startswith(b"II*\x00") or content.startswith(b"MM\x00*")
        ):
            raise DocumentStorageError("Invalid TIFF file signature.")
        if mime_type == "image/webp" and not (content.startswith(b"RIFF") and content[8:12] == b"WEBP"):
            raise DocumentStorageError("Invalid WEBP file signature.")
        if mime_type == "application/zip" and not content.startswith(b"PK\x03\x04"):
            raise DocumentStorageError("Invalid ZIP file signature.")

    def save(
        self,
        *,
        business_id: str,
        document_id: str,
        filename: str,
        mime_type: str,
        content: bytes,
    ) -> tuple[str, str]:
        self.validate_upload(filename=filename, mime_type=mime_type, content=content)
        safe_biz = _SAFE_SEGMENT_RE.sub("_", business_id)
        safe_name = _SAFE_SEGMENT_RE.sub("_", Path(filename).name)
        target_dir = (self.base_dir / safe_biz).resolve()
        if not str(target_dir).startswith(str(self.base_dir)):
            raise DocumentStorageError("Invalid storage path.")
        target_dir.mkdir(parents=True, exist_ok=True)
        unique_name = f"{document_id}_{uuid.uuid4().hex[:6]}_{safe_name}"
        target_path = (target_dir / unique_name).resolve()
        if not str(target_path).startswith(str(target_dir)):
            raise DocumentStorageError("Path traversal detected.")
        target_path.write_bytes(content)
        sha256_hex = hashlib.sha256(content).hexdigest()
        return str(target_path), sha256_hex

    def read(self, storage_uri: str) -> bytes:
        path = Path(storage_uri).resolve()
        if not str(path).startswith(str(self.base_dir)):
            raise DocumentStorageError("Access outside configured storage directory is forbidden.")
        if not path.is_file():
            raise DocumentStorageError(f"Stored document not found: {storage_uri}")
        return path.read_bytes()

    def delete(self, storage_uri: str) -> None:
        path = Path(storage_uri).resolve()
        if not str(path).startswith(str(self.base_dir)):
            raise DocumentStorageError("Access outside configured storage directory is forbidden.")
        if path.is_file():
            path.unlink()
