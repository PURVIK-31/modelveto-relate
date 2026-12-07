"""Narrow Python model-reference scanner (MV-024, SPEC P1). Static AST only: repository code is never imported,
executed or evaluated.

Supported call shapes (anything else is not reported; this is a narrow scanner, not a completeness guarantee):
  <X>.from_pretrained(<id> | pretrained_model_name_or_path=<id> | repo_id=<id>, revision=..., gguf_file=...,
                      filename=...)                     transformers Auto*/pipelines, llama_cpp.Llama, diffusers, …
  hf_hub_download(repo_id=<id>, filename=..., revision=...)   ·   snapshot_download(repo_id=<id>, revision=...)
  pipeline(<task>, model=<id>, revision=...)            ·   SentenceTransformer(<id>, revision=...)
Each argument resolves to: a string literal (`literal`); a module-level `NAME = "<literal>"` assigned exactly once in
the same file (`constant`); or `dynamic` (f-string, concatenation, call, attribute, env var, function parameter,
reassigned name, …), recorded with the reason. Literal ids that are not Hugging Face `org/name` ids are `local_path`
or `invalid`. Unresolved references are never dropped: the audit treats them as UNKNOWN (not approved).

Bounds: ≤ 5,000 `.py` files, ≤ 1 MiB per file, symlinks and VCS/virtualenv/vendor directories skipped.
"""

from __future__ import annotations

import ast
import os
import re
from collections import Counter
from pathlib import Path

from app.contracts.models import ModelReference, RepositoryScanResult

__all__ = ["MAX_FILES", "MAX_FILE_BYTES", "scan_repository", "scan_source"]

MAX_FILES = 5_000
MAX_FILE_BYTES = 1024 * 1024
_SKIP_DIRS = {".git", ".hg", ".svn", ".venv", "venv", "env", "node_modules", "site-packages", "__pycache__",
              ".tox", ".mypy_cache", ".pytest_cache", "dist", "build", ".tmp"}
_HF_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,95}/[A-Za-z0-9][A-Za-z0-9_.-]{0,95}$")
_SHA = re.compile(r"^[0-9a-f]{40}$")
_ID_KW = ("pretrained_model_name_or_path", "repo_id", "model_id", "model")


def _callee(node: ast.Call) -> str | None:
    f = node.func
    if isinstance(f, ast.Attribute) and f.attr == "from_pretrained":
        base = f.value
        name = base.id if isinstance(base, ast.Name) else base.attr if isinstance(base, ast.Attribute) else "?"
        return f"{name}.from_pretrained"
    name = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else None
    return name if name in ("hf_hub_download", "snapshot_download", "pipeline", "SentenceTransformer") else None


def _constants(tree: ast.Module) -> dict[str, str]:
    """Names bound exactly once in the file, by a module-level `NAME = "<str literal>"`, → value."""
    counts: Counter = Counter()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            counts[node.id] += 1
        elif isinstance(node, ast.arg):
            counts[node.arg] += 1
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                counts[(alias.asname or alias.name).split(".")[0]] += 1
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            counts[node.name] += 1
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            for n in node.names:
                counts[n] += 2  # rebinding from another scope: never a constant
    out: dict[str, str] = {}
    for node in tree.body:
        target = node.targets[0] if isinstance(node, ast.Assign) and len(node.targets) == 1 else             node.target if isinstance(node, ast.AnnAssign) else None
        value = getattr(node, "value", None)
        if isinstance(target, ast.Name) and isinstance(value, ast.Constant) and isinstance(value.value, str):
            out[target.id] = value.value
    return {k: v for k, v in out.items() if counts[k] == 1}


def _resolve(node: ast.expr | None, consts: dict[str, str]) -> tuple[str | None, str, str]:
    """(value, status, detail) for one argument expression."""
    if node is None:
        return None, "absent", ""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value, "literal", ""
    if isinstance(node, ast.Name):
        if node.id in consts:
            return consts[node.id], "constant", f"module constant {node.id}"
        return None, "dynamic", f"name {node.id} is not a single module-level string constant"
    if isinstance(node, ast.JoinedStr):
        return None, "dynamic", "f-string"
    if isinstance(node, ast.BinOp):
        return None, "dynamic", "string expression"
    if isinstance(node, ast.Call):
        fn = node.func
        name = fn.attr if isinstance(fn, ast.Attribute) else fn.id if isinstance(fn, ast.Name) else "call"
        return None, "dynamic", f"value computed by {name}()"
    if isinstance(node, ast.Subscript):
        return None, "dynamic", "subscript (e.g. os.environ[...] or config lookup)"
    return None, "dynamic", f"{type(node).__name__} expression"


def _arg(node: ast.Call, names: tuple[str, ...], pos: int | None) -> ast.expr | None:
    for kw in node.keywords:
        if kw.arg in names:
            return kw.value
    if pos is not None and len(node.args) > pos and not isinstance(node.args[pos], ast.Starred):
        return node.args[pos]
    return None


def scan_source(source: str, rel_path: str) -> list[ModelReference]:
    try:
        tree = ast.parse(source, filename=rel_path)
    except (SyntaxError, ValueError) as exc:
        return [ModelReference(file=rel_path, line=getattr(exc, "lineno", 0) or 0, call="<parse>", status="invalid",
                               detail=f"not parseable as Python: {type(exc).__name__}")]
    consts = _constants(tree)
    refs: list[ModelReference] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        call = _callee(node)
        if call is None:
            continue
        if call == "pipeline":
            id_node = _arg(node, ("model",), None)
            if id_node is None:
                continue  # pipeline(task) with the library default model: not a pinned dependency reference
        else:
            id_node = _arg(node, _ID_KW, 0)
        repo, status, detail = _resolve(id_node, consts)
        rev, rev_status, rev_detail = _resolve(_arg(node, ("revision",), None), consts)
        fname, f_status, _ = _resolve(_arg(node, ("filename", "gguf_file"), None), consts)
        if status in ("literal", "constant") and repo is not None:
            if repo.startswith((".", "/", "~")) or "\\" in repo or os.path.isabs(repo) or repo.count("/") > 1:
                status, detail = "local_path", "literal path, not a Hugging Face repository id"
            elif not _HF_ID.match(repo):
                status, detail = "invalid", "not an org/name repository id (legacy alias or local name): not resolved"
        if rev is not None and not _SHA.match(rev):
            rev_detail = f"revision {rev!r} is a branch/tag, not a commit: resolved at audit time"
        notes = "; ".join(x for x in (detail, rev_detail if rev_status != "absent" else "",
                                      "filename is dynamic" if f_status == "dynamic" else "") if x)
        refs.append(ModelReference(
            file=rel_path, line=node.lineno, call=call, repo_id=repo if status in ("literal", "constant") else None,
            revision=rev if rev is not None and _SHA.match(rev) else None,
            filename=fname if f_status in ("literal", "constant") else None, status=status, detail=notes[:500]))
    return sorted(refs, key=lambda r: (r.file, r.line, r.call))


def scan_repository(root: str | Path) -> RepositoryScanResult:
    base = Path(root).resolve()
    if not base.is_dir():
        raise ValueError(f"not a directory: {root}")
    refs: list[ModelReference] = []
    files = skipped = 0
    for dirpath, dirnames, filenames in os.walk(base, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if d not in _SKIP_DIRS and not (Path(dirpath) / d).is_symlink())
        for fn in sorted(filenames):
            if not fn.endswith(".py"):
                continue
            p = Path(dirpath) / fn
            if p.is_symlink() or not p.is_file():
                skipped += 1
                continue
            if files >= MAX_FILES:
                skipped += 1
                continue
            if p.stat().st_size > MAX_FILE_BYTES:
                skipped += 1
                continue
            files += 1
            rel = p.relative_to(base).as_posix()
            refs += scan_source(p.read_bytes().decode("utf-8", "replace"), rel)
    return RepositoryScanResult(root=base.name, files_scanned=files, files_skipped=skipped, references=refs)
