"""Build immutable, bounded evidence records for ingestion sources."""

import hashlib
from datetime import UTC, datetime

from app.contracts.canonical import canonical_json
from app.contracts.ids import new_evidence_record
from app.contracts.models import EvidenceRecord, EvidenceStatus, SourceKind


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


def evidence_record(
    *, source_kind: SourceKind, url: str, revision_sha: str, subject_id: str, field: str,
    value: object, retrieved_at: str, parser: str, parser_version: str, status: EvidenceStatus,
    content: bytes | None = None, bytes_read: int | None = None, already_truncated: bool = False,
) -> EvidenceRecord:
    raw = value if isinstance(value, str) else canonical_json(value) if value is not None else None
    truncated = already_truncated
    if raw is not None and len(raw.encode()) > 4096:
        raw = raw.encode()[:4096].decode(errors="ignore")
        truncated = True
    record = {
        "source_kind": source_kind, "url": url, "revision_sha": revision_sha, "subject_id": subject_id, "field": field,
        "raw_value": raw, "raw_truncated": truncated, "normalized_value": None,
        "content_sha256": hashlib.sha256(content).hexdigest() if content is not None else None,
        "retrieved_at": retrieved_at, "parser": parser, "parser_version": parser_version,
        "status": EvidenceStatus.TRUNCATED if truncated and status == EvidenceStatus.OK else status,
        "bytes_read": bytes_read,
        "synthetic": False,
    }
    return new_evidence_record(**record)
