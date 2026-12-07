"""Relate connection owner (single writer, thread-bound). GRAPH_SCHEMA §7, MEMORY M-001/M-002/M-004.

All Cypher passed to `GraphStore.run` must be engine-authored templates with `$parameters`; callers never
interpolate user, evidence or certificate content into query text.
"""

from __future__ import annotations

import os
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Self

import relate

from app.graph.schema import constraint_statements
from app.version import SCHEMA_VERSION

__all__ = ["GraphStore", "StoreError"]

STORE_META_ID = "store-meta"


class StoreError(RuntimeError):
    pass


class GraphStore:
    """Owns one Relate connection. Use only on the thread that opened it."""

    def __init__(self, path: str | os.PathLike[str], *, read_only: bool = False,
                 statement_timeout_s: float | None = 30.0) -> None:
        self.path = str(path)
        self.read_only = read_only
        self._thread = threading.get_ident()
        if not read_only:
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = relate.connect(self.path, read_only=read_only)
        if statement_timeout_s:
            self._conn.statement_timeout = statement_timeout_s
        self._in_tx = False

    # ------------------------------------------------------------------ lifecycle
    def close(self) -> None:
        if self._conn is not None:
            self._check_thread()
            if self._in_tx:
                self._conn.rollback()
                self._in_tx = False
            self._conn.close()
            self._conn = None

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def _check_thread(self) -> None:
        if threading.get_ident() != self._thread:
            raise StoreError("GraphStore used from a thread other than the one that opened it")
        if self._conn is None:
            raise StoreError("GraphStore is closed")

    # ------------------------------------------------------------------ queries
    def run(self, query: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        self._check_thread()
        cur = self._conn.execute(query, params or {})
        return [dict(row) for row in cur.fetchall()]

    def single(self, query: str, params: dict[str, Any] | None = None) -> dict[str, Any] | None:
        rows = self.run(query, params)
        if len(rows) > 1:
            raise StoreError("expected at most one row")
        return rows[0] if rows else None

    # ------------------------------------------------------------------ schema
    def ensure_schema(self, corpus: str) -> None:
        """Create constraints and the StoreMeta node. `corpus` is 'synthetic' or 'real' (invariant I10)."""
        if corpus not in ("synthetic", "real"):
            raise ValueError("corpus must be 'synthetic' or 'real'")
        for stmt in constraint_statements():
            self.run(stmt)
        meta = self.single("MATCH (m:StoreMeta {id: $id}) RETURN m.corpus AS corpus", {"id": STORE_META_ID})
        if meta is None:
            self.run(
                "CREATE (:StoreMeta {id: $id, corpus: $corpus, schema_version: $sv})",
                {"id": STORE_META_ID, "corpus": corpus, "sv": SCHEMA_VERSION},
            )
        elif meta["corpus"] != corpus:
            raise StoreError(f"store corpus is {meta['corpus']!r}; refusing to mix in {corpus!r} data")

    def corpus(self) -> str | None:
        row = self.single("MATCH (m:StoreMeta {id: $id}) RETURN m.corpus AS corpus", {"id": STORE_META_ID})
        return row["corpus"] if row else None

    # ------------------------------------------------------------------ transactions
    @contextmanager
    def write_transaction(self) -> Iterator[GraphStore]:
        """Commit on success, roll back on any exception."""
        self._begin()
        try:
            yield self
        except BaseException:
            self._end(commit=False)
            raise
        self._end(commit=True)

    @contextmanager
    def rollback_only_transaction(self) -> Iterator[GraphStore]:
        """Native Relate transaction that is ALWAYS rolled back (MV-011 simulation; MEMORY M-002)."""
        self._begin()
        try:
            yield self
        finally:
            self._end(commit=False)

    @property
    def in_transaction(self) -> bool:
        return self._in_tx

    def _begin(self) -> None:
        self._check_thread()
        if self.read_only:
            raise StoreError("read-only store")
        if self._in_tx:
            raise StoreError("nested transactions are not supported")
        self._conn.autocommit = False
        self._in_tx = True

    def _end(self, *, commit: bool) -> None:
        try:
            if commit:
                self._conn.commit()
            else:
                self._conn.rollback()
        finally:
            self._in_tx = False
            self._conn.autocommit = True
