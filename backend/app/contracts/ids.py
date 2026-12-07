"""Deterministic ids for claims, gaps and decisions (GRAPH_SCHEMA §2). Shared by ingestion, graph and certificates."""

from __future__ import annotations

from app.contracts.canonical import evidence_id, stable_id
from app.contracts.models import EvidenceRecord

__all__ = ["ancestry_claim_id", "foundation_claim_id", "gap_id", "license_claim_id", "new_evidence_record"]


def license_claim_id(subject_id: str, asserted_by: str, value_raw: str, evidence_ids: list[str]) -> str:
    return stable_id("lc", subject_id, asserted_by, value_raw, sorted(evidence_ids))


def ancestry_claim_id(child_id: str, parent_repo_id: str, relation: str, evidence_ids: list[str]) -> str:
    return stable_id("ac", child_id, parent_repo_id, relation, sorted(evidence_ids))


def foundation_claim_id(subject_id: str, asserted_by: str, assertion: str, binding: str, basis: str,
                        evidence_ids: list[str]) -> str:
    return stable_id("fc", subject_id, asserted_by, assertion, binding, basis, sorted(evidence_ids))


def gap_id(subject_id: str, kind: str, detail_key: str) -> str:
    return stable_id("gap", subject_id, kind, detail_key)


def new_evidence_record(**fields: object) -> EvidenceRecord:
    """Build an EvidenceRecord with its content-addressed id.

    The id hashes the FULL validated record (defaults filled in, null fields dropped, `id` excluded), so it does
    not depend on which optional fields the caller happened to pass. Always construct evidence through this.
    """
    placeholder = EvidenceRecord(id="ev:" + "0" * 64, **fields)  # type: ignore[arg-type]
    return placeholder.model_copy(update={"id": evidence_id(placeholder.model_dump(mode="json"))})
