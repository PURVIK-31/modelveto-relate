"""MV-007 reconciliation. Expected outcomes written from the module's rules before running.

Records are shaped like Codex's ingestion output (README front-matter fields without prefix, Hub `cardData.*`,
GGUF `general.*`); repository names are fictional, values are illustrative test inputs, not findings.
"""

from __future__ import annotations

import random

from app.contracts.canonical import canonical_json, sha256_hex
from app.contracts.ids import new_evidence_record
from app.evidence.reconcile import ReconcileContext, canonicalize, derive

SHA_A, SHA_B, SHA_C = "a" * 40, "b" * 40, "c" * 40
CHILD, PARENT = f"hf:test-org/child-GGUF@{SHA_A}", f"hf:test-org/Parent-Model@{SHA_B}"
ART = f"art:test-org/child-GGUF@{SHA_A}/child.Q4_K_M.gguf"


def ev(subject, kind, field, raw, status="ok", sha=SHA_A):
    return new_evidence_record(source_kind=kind, url=f"https://huggingface.co/x/resolve/{sha}/README.md",
                               revision_sha=sha, subject_id=subject, field=field, raw_value=raw,
                               content_sha256=sha256_hex(raw or ""), retrieved_at="2026-12-06T00:00:00Z",
                               parser="test", parser_version="1", status=status)


def ctx(**kw):
    base = {"revisions": {CHILD: "test-org/child-GGUF", PARENT: "test-org/Parent-Model"}, "artifacts": {ART: CHILD},
                "resolved": {"test-org/parent-model": PARENT}, "canonical_repo": {"test-org/parent-model": "test-org/Parent-Model"}}
    base.update(kw)
    return ReconcileContext(**base)


def test_card_and_header_licenses_are_separate_preserved_claims():
    recs = [ev(CHILD, "model_card", "license", "llama3.1"), ev(ART, "gguf_header", "general.license", "mit"),
            ev(CHILD, "model_card", "base_model", "test-org/parent-model"),
            ev(PARENT, "model_card", "license", "mit", sha=SHA_B)]
    d = derive(recs, ctx())
    got = sorted((c.subject_id, c.asserted_by.value, c.value_raw) for c in d.license_claims)
    assert got == sorted([(CHILD, "model_card", "llama3.1"), (ART, "gguf_header", "mit"),
                          (PARENT, "model_card", "mit")])


def test_ancestry_claims_resolution_case_and_relations():
    recs = [ev(CHILD, "model_card", "base_model", '["test-org/parent-model","test-org/ghost"]'),
            ev(CHILD, "model_card", "base_model_relation", "merge"),
            ev(ART, "gguf_header", "general.base_model.0.repo_url", "https://huggingface.co/test-org/Parent-Model"),
            ev(CHILD, "model_card", "license", "mit")]
    d = derive(recs, ctx(repo_status={"test-org/ghost": "gated"}))
    claims = sorted((c.parent_repo_id, c.relation.value, c.asserted_by.value, c.ordinal) for c in d.ancestry_claims)
    assert claims == [("test-org/Parent-Model", "merge", "model_card", None),
                      ("test-org/Parent-Model", "unknown", "gguf_header", 0),
                      ("test-org/ghost", "merge", "model_card", None)]
    assert all(c.parent_basis.value == "declared_repo_only" for c in d.ancestry_claims)
    assert sorted(r.parent_revision_id for r in d.resolutions) == [PARENT, PARENT]
    gap = next(g for g in d.gaps if g.kind.value == "unresolved_parent")
    assert gap.subject_id == CHILD and "gated" in gap.detail


def test_unreadable_card_is_unavailable_not_undeclared():
    recs = [ev(CHILD, "model_card", "license", None, status="unavailable"),
            ev(CHILD, "model_card", "base_model", None, status="unavailable")]
    kinds = {(g.subject_id, g.kind.value) for g in derive(recs, ctx()).gaps}
    assert (CHILD, "unavailable_source") in kinds
    assert (CHILD, "missing_parent_declaration") not in kinds
    assert (CHILD, "missing_license") in kinds


def test_absent_declarations_become_explicit_gaps_and_license_text_is_not_a_claim():
    recs = [ev(PARENT, "model_card", "base_model", None, status="missing", sha=SHA_B),
            ev(PARENT, "license_file", "license_file.text", "LLAMA 3.2 COMMUNITY LICENSE ...", sha=SHA_B)]
    d = derive(recs, ctx(revisions={PARENT: "test-org/Parent-Model"}, artifacts={}))
    assert d.license_claims == []
    assert {g.kind.value for g in d.gaps} == {"missing_parent_declaration", "missing_license"}


def test_canonicalize_rebuilds_codex_style_ids_idempotently():
    rec = ev(CHILD, "model_card", "license", "mit")
    legacy = rec.model_dump(mode="json") | {"id": "ev:" + sha256_hex(canonical_json({"legacy": True}))}
    fixed = canonicalize(legacy)
    assert fixed.id == rec.id and canonicalize(fixed).id == fixed.id


def test_derive_is_order_independent():
    recs = [ev(CHILD, "model_card", "license", "apache-2.0"), ev(ART, "gguf_header", "general.license", "mit"),
            ev(CHILD, "hub_api", "cardData.base_model", "test-org/parent-model")]
    a = derive(recs, ctx())
    b = derive(random.Random(3).sample(recs, len(recs)), ctx())
    assert (a.license_claims, a.ancestry_claims, a.gaps) == (b.license_claims, b.ancestry_claims, b.gaps)
