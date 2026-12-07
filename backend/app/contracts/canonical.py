"""Canonical JSON and hashing (CERTIFICATE_SPEC §3). Shared by graph ids, decisions and certificates.

Canonical JSON: UTF-8, sorted keys, separators "," ":" without spaces, no NaN/Infinity and no floats at all
(hashed records use integers only). `None` values are kept unless a caller strips them explicitly.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

__all__ = ["CanonicalError", "canonical_bytes", "canonical_json", "evidence_id", "sha256_hex", "stable_id"]


class CanonicalError(ValueError):
    pass


def _check(value: Any, where: str = "$") -> None:
    if isinstance(value, bool) or value is None or isinstance(value, (int, str)):
        return
    if isinstance(value, float):
        raise CanonicalError(f"float not allowed in canonical JSON at {where}")
    if isinstance(value, dict):
        for k, v in value.items():
            if not isinstance(k, str):
                raise CanonicalError(f"non-string key at {where}")
            _check(v, f"{where}.{k}")
        return
    if isinstance(value, (list, tuple)):
        for i, v in enumerate(value):
            _check(v, f"{where}[{i}]")
        return
    raise CanonicalError(f"unsupported type {type(value).__name__} at {where}")


def canonical_json(value: Any) -> str:
    _check(value)
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def canonical_bytes(value: Any) -> bytes:
    return canonical_json(value).encode("utf-8")


def sha256_hex(data: bytes | str) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def stable_id(prefix: str, *parts: Any) -> str:
    """Deterministic id `<prefix>:<sha256(canonical JSON of parts)>` (GRAPH_SCHEMA §2)."""
    return f"{prefix}:{sha256_hex(canonical_bytes(list(parts)))}"


def evidence_id(record: dict[str, Any]) -> str:
    """`ev:` + sha256 of the canonical evidence record without `id` and without null fields."""
    body = {k: v for k, v in record.items() if k != "id" and v is not None}
    return "ev:" + sha256_hex(canonical_bytes(body))
