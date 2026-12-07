"""Relate adapter: connection ownership, constraints, parameterized query templates. Owner: Claude Code.
Tasks: MV-003, MV-008. Contract: docs/GRAPH_SCHEMA.md. NOT IMPLEMENTED YET.

Rules: one writer connection per store; connections are thread-bound (relate.threadsafety == 1); all Cypher is
engine-authored and parameterized; never execute Cypher from users, evidence or certificates."""
