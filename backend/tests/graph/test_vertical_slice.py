"""Vertical slice through a real persistent Relate store (MV-003, MV-008, MV-009). SYNTHETIC fixture data only.

Expected outcomes are those documented in app/fixtures/synthetic.py (written before the engine ran).
Every test uses a tmp_path store, never data/modelveto.rl.
"""

from __future__ import annotations

import pytest

from app.contracts.models import Verdict
from app.fixtures.synthetic import build_synthetic_dataset, rev_id
from app.graph.invariants import check_invariants
from app.graph.queries import QUERIES, ancestry, impact, load_evaluation_input
from app.graph.store import GraphStore, StoreError
from app.graph.writer import GraphWriter, WriteError
from app.policy.engine import evaluate
from app.policy.profile import load_policy
from app.policy.service import audit_project, audit_revision

POLICY = load_policy("policy:strict-permissive@1")


@pytest.fixture(scope="module")
def store_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("slice") / "synthetic.rl"
    with GraphStore(path) as store:
        GraphWriter(store).load_dataset(build_synthetic_dataset())
    return path


@pytest.fixture
def ro(store_path):
    with GraphStore(store_path, read_only=True) as s:
        yield s


def non_info(res):
    return sorted({r.code.value for r in res.reasons if r.severity.value != "INFO"})


def test_store_persists_and_satisfies_invariants(store_path):
    with GraphStore(store_path, read_only=True) as s:
        counts = s.single("MATCH (v:ModelRevision) WITH count(v) AS revs MATCH (e:SourceEvidence) "
                          "RETURN revs, count(e) AS ev")
        assert counts == {"revs": 14, "ev": 37}
        assert s.corpus() == "synthetic"
        assert check_invariants(s) == []


def test_revision_specific_identity(ro):
    v1, v2 = rev_id("open-chat-0.5b", "v1"), rev_id("open-chat-0.5b", "v2")
    assert v1 != v2 and v1.split("@")[0] == v2.split("@")[0]
    assert audit_revision(ro, v1, POLICY).verdict is Verdict.PASS
    res = audit_revision(ro, v2, POLICY)
    assert res.verdict is Verdict.BLOCK and non_info(res) == ["LICENSE_NOT_ALLOWED"]


@pytest.mark.parametrize(("name", "verdict", "codes"), [
    ("helpful-chat-0.9b-GGUF", "BLOCK", ["LICENSE_NOT_ALLOWED"]),
    ("open-chat-0.5b-GGUF", "PASS", []),
    ("merge-chat-0.8b", "BLOCK", ["LICENSE_NOT_ALLOWED"]),
    ("merge-ghost-0.7b", "UNKNOWN", ["UNRESOLVED_PARENT"]),
    ("tuned-on-gated-0.6b", "UNKNOWN", ["INACCESSIBLE_PARENT"]),
    ("conflicted-chat-0.5b-GGUF", "UNKNOWN", ["CONTRADICTORY_LICENSE_EVIDENCE"]),
    ("mystery-base-0.4b", "UNKNOWN", ["UNDECLARED_ROOT"]),
    ("base-permissive-7b", "PASS", []),
    ("open-embed-0.1b", "PASS", []),
])
def test_model_audits(ro, name, verdict, codes):
    res = audit_revision(ro, rev_id(name), POLICY)
    assert (res.verdict.value, non_info(res)) == (verdict, codes)
    assert res.approved is (verdict == "PASS")
    assert res.synthetic is True


def test_two_hop_block_cites_exact_path_and_evidence(ro):
    res = audit_revision(ro, rev_id("helpful-chat-0.9b-GGUF"), POLICY)
    r = next(r for r in res.reasons if r.code.value == "LICENSE_NOT_ALLOWED")
    assert r.subject_id == rev_id("restricted-base-0.9b")
    assert r.path == [rev_id("helpful-chat-0.9b-GGUF"), rev_id("helpful-chat-0.9b"), rev_id("restricted-base-0.9b")]
    assert len(r.evidence_ids) == 1 and r.evidence_ids[0] in res.evidence_ids
    flagged = [e for e in res.lineage.edges if e.props.get("violation_path")]
    assert {(e.source, e.target) for e in flagged} == {
        (rev_id("helpful-chat-0.9b"), rev_id("restricted-base-0.9b")),
        (rev_id("helpful-chat-0.9b-GGUF"), rev_id("helpful-chat-0.9b")),
    }


def test_multi_parent_lineage_contains_both_parents(ro):
    res = audit_revision(ro, rev_id("merge-chat-0.8b"), POLICY)
    parents = sorted(e.target for e in res.lineage.edges
                     if e.type == "DERIVED_FROM" and e.source == rev_id("merge-chat-0.8b"))
    assert parents == sorted([rev_id("open-chat-0.5b"), rev_id("helpful-chat-0.9b")])


def test_project_audits_aggregate(ro):
    support = audit_project(ro, "app:synthetic-support-bot", POLICY)
    assert support.verdict is Verdict.BLOCK and support.approved is False and support.synthetic is True
    assert {s.slot_id: s.result.verdict.value for s in support.slots} == {
        "slot:synthetic-support-bot/chat": "BLOCK", "slot:synthetic-support-bot/embed": "PASS"}
    research = audit_project(ro, "app:synthetic-research-tool", POLICY)
    assert {s.slot_id: s.result.verdict.value for s in research.slots} == {
        "slot:synthetic-research-tool/drafts": "UNKNOWN", "slot:synthetic-research-tool/embed": "PASS",
        "slot:synthetic-research-tool/merge": "BLOCK"}
    assert research.verdict is Verdict.BLOCK


def test_cypher_ancestry_and_impact(ro):
    assert ancestry(ro, rev_id("helpful-chat-0.9b-GGUF")) == [
        (rev_id("helpful-chat-0.9b"), 1), (rev_id("restricted-base-0.9b"), 2)]
    hits = {(r["application_id"], r["slot_id"]) for r in impact(ro, rev_id("restricted-base-0.9b"))}
    assert hits == {("app:synthetic-support-bot", "slot:synthetic-support-bot/chat"),
                    ("app:synthetic-research-tool", "slot:synthetic-research-tool/merge")}


def test_loader_closure_matches_cypher_closure(ro):
    for name in ("merge-chat-0.8b", "helpful-chat-0.9b-GGUF", "open-chat-0.5b-GGUF"):
        rid = rev_id(name)
        inp = load_evaluation_input(ro, rid, max_depth=12, max_nodes=500)
        assert {r.id for r in inp.revisions} == {rid} | {a for a, _ in ancestry(ro, rid)}


def test_loader_bounds_produce_traversal_limit(ro):
    rid = rev_id("helpful-chat-0.9b-GGUF")
    inp = load_evaluation_input(ro, rid, max_depth=1, max_nodes=500)
    assert inp.frontier_ids == [rev_id("helpful-chat-0.9b")]
    res = evaluate(inp, POLICY)
    assert res.verdict is Verdict.UNKNOWN and "TRAVERSAL_LIMIT" in non_info(res)


def test_audit_is_deterministic_across_reopen(store_path):
    with GraphStore(store_path, read_only=True) as s:
        a = audit_project(s, "app:synthetic-research-tool", POLICY).model_dump_json()
    with GraphStore(store_path, read_only=True) as s:
        b = audit_project(s, "app:synthetic-research-tool", POLICY).model_dump_json()
    assert a == b


def test_all_queries_are_parameterized_templates():
    for qid, text in QUERIES.items():
        assert "'" not in text.replace("'ok'", ""), qid  # no inline literals except engine constants


# --------------------------------------------------------------------------- writer safety
def test_writer_rejects_bad_writes(tmp_path):
    ds = build_synthetic_dataset()
    with GraphStore(tmp_path / "w.rl") as s:
        w = GraphWriter(s)
        w.load_dataset(ds)
        forged = ds.evidence[0].model_copy(update={"raw_value": "mit"})
        with pytest.raises(WriteError, match="canonical content"):
            w.add_evidence([forged])
        res = ds.parent_resolutions[0]
        with pytest.raises(WriteError, match="declares"):
            w.resolve_parents([res.model_copy(update={"parent_revision_id": rev_id("open-embed-0.1b")})])
        with pytest.raises(StoreError, match="refusing to mix"):
            s.ensure_schema("real")
        before = s.single("MATCH (n) RETURN count(n) AS n")
        with pytest.raises(WriteError):
            w.load_dataset(ds.model_copy(update={"slots": [ds.slots[0].model_copy(
                update={"uses_revision_id": "hf:synthetic-org/nope@" + "0" * 40})]}))
        assert s.single("MATCH (n) RETURN count(n) AS n") == before  # failed load rolled back atomically
        assert check_invariants(s) == []


def test_cycle_in_store_is_recorded_and_unknown(tmp_path):
    from app.contracts.canonical import sha256_hex
    from app.contracts.ids import ancestry_claim_id, license_claim_id, new_evidence_record
    from app.contracts.models import AncestryClaim, LicenseClaim
    from app.graph.records import (
        GraphDataset,
        ParentResolution,
        RepositoryRecord,
        RevisionRecord,
        repository_id,
        revision_id,
    )

    repos, revs, evs, lcs, acs, res = [], [], [], [], [], []
    names = ["cyc-a", "cyc-b"]
    for n in names:
        repo = f"synthetic-org/{n}"
        sha = sha256_hex(n)[:40]
        rid = revision_id(repo, sha)
        repos.append(RepositoryRecord(id=repository_id(repo), repo_id=repo, fetch_status="ok", synthetic=True))
        revs.append(RevisionRecord(id=rid, repo_id=repo, revision_sha=sha, retrieved_at="2026-12-06T00:00:00Z",
                                   synthetic=True))

    def ev(subject, fld, raw):
        body = {"source_kind": "model_card", "url": "synthetic://x", "subject_id": subject, "field": fld,
                "raw_value": raw, "retrieved_at": "2026-12-06T00:00:00Z", "parser": "t", "parser_version": "1",
                "status": "ok", "synthetic": True}
        rec = new_evidence_record(**body)
        evs.append(rec)
        return rec.id

    for i, r in enumerate(revs):
        other = revs[1 - i]
        e = ev(r.id, "cardData.license", "apache-2.0")
        lcs.append(LicenseClaim(id=license_claim_id(r.id, "model_card", "apache-2.0", [e]), subject_id=r.id,
                                asserted_by="model_card", value_raw="apache-2.0", recognized=True, status="ok",
                                evidence_ids=[e]))
        e2 = ev(r.id, "cardData.base_model", other.repo_id)
        cid = ancestry_claim_id(r.id, other.repo_id, "finetune", [e2])
        acs.append(AncestryClaim(id=cid, child_id=r.id, parent_repo_id=other.repo_id, relation="finetune",
                                 asserted_by="model_card", parent_basis="pinned_by_source", evidence_ids=[e2]))
        res.append(ParentResolution(claim_id=cid, parent_revision_id=other.id))
    ds = GraphDataset(corpus="synthetic", repositories=repos, revisions=revs, evidence=evs, license_claims=lcs,
                      ancestry_claims=acs, parent_resolutions=res)
    with GraphStore(tmp_path / "cyc.rl") as s:
        w = GraphWriter(s)
        w.load_dataset(ds)
        assert [x.invariant for x in check_invariants(s)] == ["I9", "I9"]  # cycle not yet recorded
        assert sorted(w.record_cycle_gaps()) == sorted(r.id for r in revs)
        assert check_invariants(s) == []
        out = audit_revision(s, revs[0].id, POLICY)
    assert out.verdict is Verdict.UNKNOWN and non_info(out) == ["CYCLE_DETECTED"]
    assert next(r for r in out.reasons if r.code.value == "CYCLE_DETECTED").gap_ids
