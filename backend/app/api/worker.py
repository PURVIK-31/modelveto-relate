"""Single graph worker thread owning the Relate connection (ARCHITECTURE §4, MEMORY M-004).

Relate connections are thread-bound and a store has one writer, so every graph operation from every request is
submitted to one dedicated thread that opened the store.

Concurrency between services (MEMORY M-025): Relate 1.5.0 locks a store exclusively; a second process cannot open
it even read-only (`storage locked`) and on Windows cannot even copy it while held. With `working_copy=True` (the
default for the REST API and the MCP server) the worker copies the source store into a private file under
`<repo>/.tmp/work/` and opens only that copy, so the API, the MCP server and CLI runs can all serve the same
canonical `data/modelveto.rl` at once and the canonical file is never opened for writing by a service. Every service
operation is read-only or runs in a rolled-back transaction, so per-copy state never diverges in meaning; optional
`manifests` (illustrative application wiring) are applied to the private copy only.
"""

from __future__ import annotations

import asyncio
import os
import shutil
import tempfile
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, TypeVar

from app.graph.store import GraphStore

T = TypeVar("T")

__all__ = ["GraphWorker", "StoreBusyError"]


WORK_DIR = Path(__file__).resolve().parents[3] / ".tmp" / "work"


STALE_AFTER_S = 24 * 3600


def _sweep_stale(base: Path) -> None:
    """Remove working copies left by killed services (no shutdown hook ran) once they are a day old."""
    import time

    for d in base.glob("mv-*"):
        try:
            if d.is_dir() and time.time() - d.stat().st_mtime > STALE_AFTER_S:
                shutil.rmtree(d, ignore_errors=True)
        except OSError:
            continue


class StoreBusyError(RuntimeError):
    pass


class GraphWorker:
    def __init__(self, store_path: str, *, read_only: bool = False, working_copy: bool = False,
                 manifests: tuple[str, ...] = (), work_dir: Path | None = None) -> None:
        self._local = threading.local()
        self.source = str(Path(store_path).resolve())
        self._tmp: str | None = None
        if working_copy:
            base = Path(work_dir or WORK_DIR)
            base.mkdir(parents=True, exist_ok=True)
            _sweep_stale(base)
            self._tmp = tempfile.mkdtemp(prefix=f"mv-{os.getpid()}-", dir=base)
            path = str(Path(self._tmp) / Path(store_path).name)
            try:
                shutil.copyfile(self.source, path)
            except PermissionError as exc:
                shutil.rmtree(self._tmp, ignore_errors=True)
                raise StoreBusyError(f"source store is held by another process (rebuild running?): {exc}") from None
        else:
            path = self.source
        self.path, self._read_only = path, read_only and not manifests
        self._manifests = manifests
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="modelveto-graph",
                                        initializer=self._open)
        self._pool.submit(lambda: None).result()  # open eagerly so startup fails fast on a bad store
        for m in manifests:
            self.call_sync(_apply_manifest, m)

    def _open(self) -> None:
        self._local.store = GraphStore(self.path, read_only=self._read_only)

    def _run(self, fn: Callable[..., T], *args: Any, **kwargs: Any) -> T:
        return fn(self._local.store, *args, **kwargs)

    async def call(self, fn: Callable[..., T], *args: Any, **kwargs: Any) -> T:
        return await asyncio.get_running_loop().run_in_executor(self._pool, lambda: self._run(fn, *args, **kwargs))

    def call_sync(self, fn: Callable[..., T], *args: Any, **kwargs: Any) -> T:
        return self._pool.submit(self._run, fn, *args, **kwargs).result()

    def close(self) -> None:
        def _close() -> None:
            store = getattr(self._local, "store", None)
            if store is not None:
                store.close()

        self._pool.submit(_close).result()
        self._pool.shutdown(wait=True)
        if self._tmp:
            shutil.rmtree(self._tmp, ignore_errors=True)


def _apply_manifest(store: GraphStore, path: str) -> None:
    from app.policy.manifest import apply_manifest, parse_manifest

    p = Path(path)
    if p.is_symlink() or not p.is_file():
        raise ValueError(f"manifest not found: {path}")
    apply_manifest(store, parse_manifest(p.read_bytes()))
