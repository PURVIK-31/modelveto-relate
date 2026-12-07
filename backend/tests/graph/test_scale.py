"""MV-008 at scale: ≥300 SYNTHETIC revisions, loader closure == Cypher closure, invariants hold, bounded output."""

from __future__ import annotations

from app.fixtures.scale import build_scale_dataset
from app.graph.invariants import check_invariants
from app.graph.queries import ancestry, load_evaluation_input
from app.graph.store import GraphStore
from app.graph.writer import GraphWriter
from app.policy.engine import evaluate
from app.policy.profile import load_policy


def test_scale_closure_consistency(tmp_path):
    ds = build_scale_dataset(320)
    assert len(ds.revisions) == 320
    policy = load_policy("policy:strict-permissive@1")
    with GraphStore(tmp_path / "scale.rl") as s:
        GraphWriter(s).load_dataset(ds)
        assert check_invariants(s) == []
        for rev in ds.revisions[-5:]:
            inp = load_evaluation_input(s, rev.id, max_depth=12, max_nodes=500)
            via_cypher = {a for a, _ in ancestry(s, rev.id, 12)} | {rev.id}
            assert {r.id for r in inp.revisions} == via_cypher
            res = evaluate(inp, policy)
            assert res.verdict.value in ("PASS", "BLOCK", "UNKNOWN")
        small = load_evaluation_input(s, ds.revisions[-1].id, max_depth=12, max_nodes=10)
        assert len(small.revisions) == 10 and small.frontier_ids
        assert evaluate(small, policy).lineage.truncated is True
