"""Canonical logical snapshot of the whole graph (D-021). Used to prove rollback restored the original state."""

from __future__ import annotations

from app.contracts.canonical import canonical_json, sha256_hex
from app.graph.store import GraphStore

__all__ = ["logical_snapshot"]


def logical_snapshot(store: GraphStore) -> str:
    """sha256 over sorted canonical lines for every node (labels + properties) and relationship
    (source id, type, target id, properties). Element ids are excluded: they are storage details."""
    lines = [
        canonical_json({"n": sorted(r["labels"]), "p": r["p"]})
        for r in store.run("MATCH (n) RETURN labels(n) AS labels, properties(n) AS p")
    ]
    lines += [
        canonical_json({"s": r["s"], "t": r["t"], "d": r["d"], "p": r["p"]})
        for r in store.run("MATCH (a)-[r]->(b) RETURN a.id AS s, type(r) AS t, b.id AS d, properties(r) AS p")
    ]
    return sha256_hex("\n".join(sorted(lines)))


def main() -> None:  # pragma: no cover - documented reproducibility check
    """`python -m app.graph.snapshot <store.rl>` prints the logical snapshot hash (read-only open)."""
    import sys

    with GraphStore(sys.argv[1], read_only=True) as store:
        print(logical_snapshot(store))


if __name__ == "__main__":  # pragma: no cover
    main()
