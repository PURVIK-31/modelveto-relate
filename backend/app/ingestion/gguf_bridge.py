"""Invoke the guarded Node reader and turn its selected fields into evidence."""

import re
import subprocess
from pathlib import Path
from urllib.parse import unquote

from app.contracts.canonical import canonical_bytes
from app.contracts.models import EvidenceRecord, EvidenceStatus, GgufHeaderResult, GgufStatus, SourceKind

from .records import evidence_record, utc_now

_CLI = Path(__file__).resolve().parents[3] / "tools" / "gguf-reader" / "src" / "cli.mjs"
_SOURCE = re.compile(r"https://huggingface\.co/([^?#]+?)/resolve/([0-9a-fA-F]{40})/([^?#]+)")
_MAX_OUTPUT = 2_000_000
_PARSER = "@huggingface/gguf"
_VERSION = "0.4.6"


def _failure(url: str, status: GgufStatus, error: str) -> GgufHeaderResult:
    return GgufHeaderResult(
        url=url, status=status, parser_version=_VERSION, bytes_transferred=0, requests=0, elapsed_ms=0,
        error=error,
    )


def read_gguf_header(
    url: str, *, max_bytes: int = 16_000_000, timeout_ms: int = 20_000,
) -> GgufHeaderResult:
    """Inspect a pinned HF artifact. Unsupported sources produce a structured refusal."""
    if len(url) > 4096 or not _SOURCE.fullmatch(url):
        return _failure(url, GgufStatus.REDIRECT_REFUSED, "Expected a pinned Hugging Face GGUF resolve URL")
    if not 1 <= max_bytes <= 48_000_000 or not 1 <= timeout_ms <= 60_000:
        return _failure(url, GgufStatus.PARSE_ERROR, "Invalid byte or timeout limit")
    try:
        process = subprocess.run(
            ["node", str(_CLI), "--url", url, "--max-bytes", str(max_bytes), "--timeout-ms", str(timeout_ms)],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=105, check=False, shell=False,
        )
    except subprocess.TimeoutExpired:
        return _failure(url, GgufStatus.TIMEOUT, "GGUF reader subprocess timed out")
    except FileNotFoundError:
        return _failure(url, GgufStatus.HTTP_ERROR, "GGUF reader unavailable: Node.js was not found on PATH")
    except OSError:
        return _failure(url, GgufStatus.HTTP_ERROR, "GGUF reader unavailable: could not start Node.js")
    if process.returncode:
        return _failure(url, GgufStatus.HTTP_ERROR, "GGUF reader subprocess exited before producing a result")
    try:
        if len(process.stdout) > _MAX_OUTPUT:
            raise ValueError
        result = GgufHeaderResult.model_validate_json(process.stdout, strict=True)
        if (result.url != url or result.parser_version != _VERSION or result.requests > 32
                or "schema_" not in result.model_fields_set
                or result.status == GgufStatus.OK and (
                    result.bytes_transferred > max_bytes or result.requests == 0
                    or result.kv_count is None or result.kv_count < len(result.keys_present)
                    or result.tensor_count is None or result.tensor_count < 0
                )):
            raise ValueError
        return result
    except ValueError:
        return _failure(url, GgufStatus.PARSE_ERROR, "GGUF reader returned an invalid result")


def gguf_evidence(result: GgufHeaderResult, *, retrieved_at: str | None = None) -> list[EvidenceRecord]:
    """Represent selected metadata, absent claim keys and failed reads in the evidence contract."""
    source = _SOURCE.fullmatch(result.url)
    if not source or result.status == GgufStatus.REDIRECT_REFUSED and result.requests == 0:
        return []
    repo, revision, artifact = source.groups()
    common = {
        "source_kind": SourceKind.GGUF_HEADER, "url": result.url, "revision_sha": revision.lower(),
        "subject_id": f"art:{repo}@{revision.lower()}/{unquote(artifact)}",
        "parser": _PARSER, "parser_version": result.parser_version, "retrieved_at": retrieved_at or utc_now(),
        "bytes_read": result.bytes_transferred,
    }
    if result.status != GgufStatus.OK:
        status = EvidenceStatus.UNPARSEABLE if result.status == GgufStatus.PARSE_ERROR else EvidenceStatus.UNAVAILABLE
        return [evidence_record(**common, field="header.status", value=result.status, status=status)]
    values = dict(result.general)
    for parent in result.base_models:
        for key, value in parent.model_dump(exclude={"index"}, exclude_unset=True).items():
            values[f"general.base_model.{parent.index}.{key}"] = value
    values.update({"header.kv_count": result.kv_count, "header.tensor_count": result.tensor_count})
    if result.parameter_count is not None:
        values["header.parameter_count"] = result.parameter_count
    for key in ("general.license", "general.base_model.count"):
        if key not in values:
            values[key] = None
    present = set(result.keys_present)
    return [
        evidence_record(
            **common, field=key, value=value,
            content=canonical_bytes({key: value}) if value is not None else None,
            status=EvidenceStatus.OK if value is not None else (
                EvidenceStatus.UNPARSEABLE if key in present else EvidenceStatus.MISSING
            ),
            already_truncated=isinstance(value, str) and value.endswith("…") and len(value.encode()) >= 4093,
        )
        for key, value in sorted(values.items())
    ]
