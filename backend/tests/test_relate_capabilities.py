"""Regression tests for the Relate capabilities ModelVeto depends on (MV-002).

These use a toy graph labeled synthetic. They verify engine behavior, not ModelVeto product logic.
Expected values below were written from the graph definition before running the queries.
Every test uses its own store under pytest's tmp_path (never data/modelveto.rl).
"""

import hashlib
import json

import pytest

relate = pytest.importorskip("relate")

TOY_GRAPH = """
CREATE (a:ModelRevision {id: 'A@1', synthetic: true}),
       (b:ModelRevision {id: 'B@1', synthetic: true}),
       (p1:ModelRevision {id: 'P1@1', license: 'llama3', synthetic: true}),
       (p2:ModelRevision {id: 'P2@1', license: 'apache-2.0', synthetic: true}),
       (r:ModelRevision {id: 'R@1', license: 'gemma', synthetic: true}),
       (a)-[:DERIVED_FROM {relation: 'quantized'}]->(b),
       (b)-[:DERIVED_FROM {relation: 'merge'}]->(p1),
       (b)-[:DERIVED_FROM {relation: 'merge'}]->(p2),
       (p1)-[:DERIVED_FROM {relation: 'finetune'}]->(r),
       (app:Application {id: 'app:toy', synthetic: true})-[:HAS_SLOT]->(s:DependencySlot {id: 'slot:toy/chat'}),
       (s)-[:USES]->(a)
"""


def _logical_snapshot(conn) -> str:
    rows = conn.execute(
        "MATCH (s)-[r]->(d) RETURN s.id AS s, type(r) AS t, d.id AS d, properties(r) AS p"
    ).fetchall()
    canon = sorted(json.dumps(dict(r), sort_keys=True, separators=(",", ":")) for r in rows)
    return hashlib.sha256("\n".join(canon).encode()).hexdigest()


@pytest.fixture
def store(tmp_path):
    path = str(tmp_path / "toy.rl")
    with relate.connect(path) as conn:
        conn.execute(TOY_GRAPH)
    return path


def test_persist_and_reopen(store):
    with relate.connect(store, read_only=True) as conn:
        row = conn.execute(
            "MATCH (n) OPTIONAL MATCH (n)-[r]->() RETURN count(DISTINCT n) AS n, count(r) AS r"
        ).single()
    assert (row["n"], row["r"]) == (7, 6)


def test_multi_hop_multi_parent_ancestry(store):
    q = (
        "MATCH p = (m:ModelRevision {id: $id})-[:DERIVED_FROM*1..10]->(anc:ModelRevision) "
        "RETURN anc.id AS id, length(p) AS hops ORDER BY hops, id"
    )
    with relate.connect(store, read_only=True) as conn:
        rows = [(r["id"], r["hops"]) for r in conn.execute(q, {"id": "A@1"}).fetchall()]
    assert rows == [("B@1", 1), ("P1@1", 2), ("P2@1", 2), ("R@1", 3)]


def test_quantified_path_pattern(store):
    q = (
        "MATCH (m:ModelRevision {id: $id}) (()-[:DERIVED_FROM]->()){1,10} (anc) "
        "RETURN DISTINCT anc.id AS id ORDER BY id"
    )
    with relate.connect(store, read_only=True) as conn:
        assert [r["id"] for r in conn.execute(q, {"id": "A@1"}).fetchall()] == ["B@1", "P1@1", "P2@1", "R@1"]


def test_slot_closure_license_reach(store):
    q = (
        "MATCH (:DependencySlot {id: $slot})-[:USES]->(:ModelRevision)-[:DERIVED_FROM*0..10]->(x) "
        "WHERE x.license IS NOT NULL RETURN x.license AS lic ORDER BY lic"
    )
    with relate.connect(store, read_only=True) as conn:
        lics = [r["lic"] for r in conn.execute(q, {"slot": "slot:toy/chat"}).fetchall()]
    assert lics == ["apache-2.0", "gemma", "llama3"]


def test_uniqueness_constraint_enforced(tmp_path):
    with relate.connect(str(tmp_path / "c.rl")) as conn:
        conn.execute("CREATE CONSTRAINT mr_id IF NOT EXISTS FOR (n:ModelRevision) REQUIRE n.id IS UNIQUE")
        conn.execute("MERGE (:ModelRevision {id: 'X'})")
        conn.execute("MERGE (:ModelRevision {id: 'X'})")
        assert conn.execute("MATCH (n:ModelRevision {id: 'X'}) RETURN count(n) AS n").single()["n"] == 1
        with pytest.raises(relate.IntegrityError):
            conn.execute("CREATE (:ModelRevision {id: 'X'})")


def test_cycle_detection(tmp_path):
    with relate.connect(str(tmp_path / "cyc.rl")) as conn:
        conn.execute(
            "CREATE (a:ModelRevision {id: 'C1'})-[:DERIVED_FROM]->(b:ModelRevision {id: 'C2'})-[:DERIVED_FROM]->(a), "
            "(:ModelRevision {id: 'C3'})-[:DERIVED_FROM]->(b)"
        )
        rows = conn.execute(
            "MATCH (n:ModelRevision) WHERE EXISTS { MATCH (n)-[:DERIVED_FROM*1..10]->(n) } "
            "RETURN n.id AS id ORDER BY id"
        ).fetchall()
    assert [r["id"] for r in rows] == ["C1", "C2"]


def test_transaction_rollback_restores_logical_state(store):
    with relate.connect(store) as conn:
        before = _logical_snapshot(conn)
        conn.autocommit = False
        try:
            conn.execute(
                "MATCH (:DependencySlot {id: $slot})-[u:USES]->() DELETE u", {"slot": "slot:toy/chat"}
            )
            conn.execute(
                "MATCH (s:DependencySlot {id: $slot}), (m:ModelRevision {id: $cand}) CREATE (s)-[:USES]->(m)",
                {"slot": "slot:toy/chat", "cand": "P2@1"},
            )
            during = _logical_snapshot(conn)
            used = conn.execute("MATCH (:DependencySlot)-[:USES]->(m) RETURN m.id AS id").single()["id"]
        finally:
            conn.rollback()
            conn.autocommit = True
        after = _logical_snapshot(conn)
    assert used == "P2@1"  # in-transaction reads see the swap
    assert during != before  # intermediate state differed
    assert after == before  # rollback restored the logical graph
    with relate.connect(store, read_only=True) as conn:
        assert conn.execute("MATCH (:DependencySlot)-[:USES]->(m) RETURN m.id AS id").single()["id"] == "A@1"
