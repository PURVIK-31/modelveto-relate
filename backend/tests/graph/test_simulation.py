"""MV-010 manifest + MV-011 transactional replacement on SYNTHETIC fixture data (tmp_path stores only).

Expected candidates for slot synthetic-support-bot/chat (task text-generation, max 1B params, gguf only),
derived by hand from app/fixtures/synthetic.py before running:
  excluded: base-permissive-7b (7B > 1B), safetensors-only revisions, embedding model, the current model.
  ranked:   PASS open-base-0.5b, open-chat-0.5b-GGUF; UNKNOWN conflicted-chat, merge-ghost, mystery-base,
            tuned-on-gated (one open reason each, then id); BLOCK merge-chat, restricted-base.
"""

from __future__ import annotations

import pytest

from app.contracts.models import Verdict
from app.fixtures.synthetic import build_synthetic_dataset, rev_id
from app.graph.invariants import check_invariants
from app.graph.queries import slot_target
from app.graph.snapshot import logical_snapshot
from app.graph.store import GraphStore
from app.graph.writer import GraphWriter
from app.policy.manifest import ManifestError, apply_manifest, parse_manifest
from app.policy.profile import load_policy
from app.policy.service import audit_project
from app.simulation import replace as replace_mod
from app.simulation.replace import SimulationError, find_candidates, simulate_replacement

POLICY = load_policy("policy:strict-permissive@1")
CHAT = "slot:synthetic-support-bot/chat"
APP = "app:synthetic-support-bot"


@pytest.fixture
def store(tmp_path):
    with GraphStore(tmp_path / "sim.rl") as s:
        GraphWriter(s).load_dataset(build_synthetic_dataset())
        yield s


def test_candidates_are_filtered_and_ranked_deterministically(store):
    # D-036 ranking: PASS first, then fewer failed-constraint categories, then the footprint closest to the replaced
    # model (helpful-chat-0.9b-GGUF, 900M), then fewer open reasons, then id. Near misses are evaluated and explained
    # (base-permissive-7b used to be silently pre-filtered; now it is BLOCK for the parameter limit).
    cands = find_candidates(store, CHAT, POLICY, limit=20)
    got = [(c.rank, c.revision_id, c.verdict.value, c.status, c.failed_constraints) for c in cands]
    assert got == [
        (1, rev_id("open-base-0.5b"), "PASS", "approved", []),
        (2, rev_id("open-chat-0.5b-GGUF"), "PASS", "approved", []),
        (3, rev_id("merge-ghost-0.7b"), "UNKNOWN", "requires_review", ["incomplete_ancestry"]),        # 200M away
        (4, rev_id("tuned-on-gated-0.6b"), "UNKNOWN", "requires_review", ["incomplete_ancestry"]),     # 300M away
        (5, rev_id("conflicted-chat-0.5b-GGUF"), "UNKNOWN", "requires_review", ["unresolved_license_evidence"]),
        (6, rev_id("mystery-base-0.4b"), "UNKNOWN", "requires_review", ["missing_foundation_evidence"]),
        (7, rev_id("restricted-base-0.9b"), "BLOCK", "rejected", ["licensing_policy"]),                # 0 away
        (8, rev_id("merge-chat-0.8b"), "BLOCK", "rejected", ["licensing_policy"]),
        (9, rev_id("base-permissive-7b"), "BLOCK", "rejected", ["parameter_limit"]),
    ]
    assert cands[1].requirement_checks == {"license-allowlist": "PASS", "ancestry-complete": "PASS",
                                           "traversal-bounds": "PASS", "slot-fit": "PASS"}
    assert "functional equivalence is not tested" in cands[0].compatibility_note
    assert cands[8].parameter_count == 7_000_000_000 and cands[8].requirement_checks["slot-fit"] == "BLOCK"
    assert all(c.artifact_id and c.artifact_id.endswith(".gguf") for c in cands)  # structural format fit kept
    assert all((c.status == "approved") == (c.verdict.value == "PASS") for c in cands)  # UNKNOWN never approved
    assert [c.revision_id for c in find_candidates(store, CHAT, POLICY, limit=2)] == [r for _, r, *_ in got[:2]]


def test_simulation_swaps_reevaluates_and_restores(store, tmp_path):
    before = logical_snapshot(store)
    sim = simulate_replacement(store, APP, CHAT, rev_id("open-chat-0.5b-GGUF"), POLICY)
    assert sim.original.verdict is Verdict.BLOCK and sim.original.approved is False
    assert sim.candidate.verdict is Verdict.PASS and sim.candidate.approved is True
    chat = {s.slot_id: s.result for s in sim.candidate.slots}[CHAT]
    assert chat.subject.revision_id == rev_id("open-chat-0.5b-GGUF")
    assert chat.subject.artifact_ids == [
        (f"art:synthetic-org/open-chat-0.5b-GGUF@{rev_id('open-chat-0.5b-GGUF').split('@')[1]}"
        "/open-chat-0.5b-GGUF-q4_k_m.gguf")]
    rb = sim.rollback
    assert rb.intermediate_differed is True and rb.restored is True
    assert rb.before_sha256 == rb.after_sha256 == before != rb.during_sha256
    assert sim.persisted_changes is False
    assert slot_target(store, CHAT)[1] == rev_id("helpful-chat-0.9b-GGUF")
    assert check_invariants(store) == []


def test_simulation_leaves_persistent_store_unchanged(tmp_path):
    path = tmp_path / "p.rl"
    with GraphStore(path) as s:
        GraphWriter(s).load_dataset(build_synthetic_dataset())
        before = logical_snapshot(s)
        simulate_replacement(s, APP, CHAT, rev_id("merge-chat-0.8b"), POLICY)
    with GraphStore(path, read_only=True) as s:
        assert logical_snapshot(s) == before
        assert slot_target(s, CHAT)[1] == rev_id("helpful-chat-0.9b-GGUF")


def test_exception_inside_transaction_still_rolls_back(store, monkeypatch):
    before = logical_snapshot(store)
    calls = {"n": 0}
    real = replace_mod.audit_project

    def boom(*a, **k):
        calls["n"] += 1
        if calls["n"] == 2:  # second call happens inside the transaction
            raise RuntimeError("injected failure during simulation")
        return real(*a, **k)

    monkeypatch.setattr(replace_mod, "audit_project", boom)
    with pytest.raises(RuntimeError, match="injected"):
        simulate_replacement(store, APP, CHAT, rev_id("open-chat-0.5b-GGUF"), POLICY)
    assert not store.in_transaction
    assert logical_snapshot(store) == before


def test_simulation_rejects_bad_requests(store, tmp_path):
    with pytest.raises(SimulationError, match="does not belong"):
        simulate_replacement(store, "app:synthetic-research-tool", CHAT, rev_id("open-base-0.5b"), POLICY)
    with pytest.raises(SimulationError, match="already uses"):
        simulate_replacement(store, APP, CHAT, rev_id("helpful-chat-0.9b-GGUF"), POLICY)
    store.close()
    with GraphStore(tmp_path / "sim.rl", read_only=True) as ro, pytest.raises(SimulationError, match="writable"):
        simulate_replacement(ro, APP, CHAT, rev_id("open-base-0.5b"), POLICY)


# --------------------------------------------------------------------------- MV-010 manifest
MANIFEST = b"""
application: {id: app:synthetic-manifest-demo, name: Synthetic manifest demo, synthetic: true}
slots:
  - name: chat
    model: {repo_id: synthetic-org/open-chat-0.5b-GGUF, artifact: open-chat-0.5b-GGUF-q4_k_m.gguf}
    requirements: {task: text-generation, max_params: 1000000000, allowed_formats: [gguf]}
  - name: vision
    model: {repo_id: synthetic-org/open-embed-0.1b}
    requirements: {task: image-classification}
"""


def test_manifest_loads_and_is_audited(store):
    m = parse_manifest(MANIFEST)
    notes = apply_manifest(store, m)
    assert len(notes) == 2 and all("resolved to head" in n for n in notes)
    res = audit_project(store, "app:synthetic-manifest-demo", POLICY)
    assert {s.slot_id: s.result.verdict.value for s in res.slots} == {
        "slot:synthetic-manifest-demo/chat": "PASS",
        "slot:synthetic-manifest-demo/vision": "BLOCK",  # task mismatch: feature-extraction != image-classification
    }
    assert check_invariants(store) == []
    # No revision declares image-classification: there is no compliant replacement, and every near miss says why.
    vision = find_candidates(store, "slot:synthetic-manifest-demo/vision", POLICY, limit=20)
    assert vision and all(c.verdict.value == "BLOCK" and c.status == "rejected" for c in vision)
    assert all("incompatible_task" in c.failed_constraints for c in vision)


@pytest.mark.parametrize(("patch", "match"), [
    (lambda t: t.replace(b", synthetic: true", b""), "invalid manifest"),
    (lambda t: t.replace(b"open-embed-0.1b}", b"open-embed-0.1b, revision: '" + b"a" * 40 + b"'}"), "not ingested"),
    (lambda t: t.replace(b"artifact: open-chat-0.5b-GGUF-q4_k_m.gguf", b"artifact: ../../etc/passwd"), "unsafe"),
    (lambda t: t.replace(b"synthetic: true", b"synthetic: false"), "synthetic store"),
    (lambda t: t + b"extra: 1\n", "invalid manifest"),
    (lambda t: b"slots: [", "not valid"),
])
def test_manifest_validation_errors(store, patch, match):
    with pytest.raises(ManifestError, match=match):
        apply_manifest(store, parse_manifest(patch(MANIFEST)))
