"""Repository audit: static scan → project manifest → policy audit (MV-024 + MV-010 integration).

- If the repository has `modelveto.yaml` at its root, that manifest governs (slot requirements included) and each
  resolved code reference must match a manifest slot (same repository; same commit when both pin one). Code
  references the manifest does not declare, or that pin a different commit, are findings.
- Otherwise a manifest is generated from the resolved references (one slot per distinct repository/commit/file),
  with no requirements (the scanner cannot infer them).
- Dynamic, local-path, invalid and not-ingested references are findings.
The manifest is evaluated inside a rolled-back native transaction (never persisted). Verdict precedence:
BLOCK (project) > UNKNOWN (project, or any finding) > PASS. BLOCK and UNKNOWN both deny automatic approval.
"""

from __future__ import annotations

import re
from pathlib import Path

from app.api.operations import DecisionRegistry, OperationError, audit_project_op
from app.contracts.models import ModelReference, ReferenceFinding, RepositoryAuditResult
from app.graph.records import artifact_id, repository_id, revision_id
from app.graph.store import GraphStore
from app.policy.manifest import MAX_MANIFEST_BYTES, Manifest, ManifestError, parse_manifest
from app.policy.profile import Policy
from app.scanner.python_refs import scan_repository
from app.version import ENGINE_VERSION

__all__ = ["audit_repository", "manifest_from_scan"]

_ISSUE = {"dynamic": "dynamic_reference", "local_path": "local_path", "invalid": "invalid_reference"}


def _ingested(store: GraphStore, ref: ModelReference) -> str | None:
    """Revision id the reference resolves to in the store (pinned commit, or head observed at ingest)."""
    if ref.revision:
        rid = revision_id(ref.repo_id, ref.revision)
        return rid if store.single("MATCH (v:ModelRevision {id: $id}) RETURN v.id AS id", {"id": rid}) else None
    row = store.single("MATCH (r:ModelRepository {id: $id}) RETURN r.repo_id AS repo, r.last_seen_sha AS sha",
                       {"id": repository_id(ref.repo_id)})
    if not row or not row["sha"]:
        return None
    rid = revision_id(row["repo"], row["sha"])
    return rid if store.single("MATCH (v:ModelRevision {id: $id}) RETURN v.id AS id", {"id": rid}) else None


def _slug(text: str, n: int) -> str:
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9-]", "-", text.lower())).strip("-")[:n] or "x"


def manifest_from_scan(store: GraphStore, refs: list[ModelReference], root_name: str
                       ) -> tuple[Manifest | None, list[ReferenceFinding], list[str]]:
    findings, notes, slots, seen = [], [], [], {}
    for ref in refs:
        if ref.repo_id is None:
            continue
        rid = _ingested(store, ref)
        if rid is None:
            findings.append(ReferenceFinding(reference=ref, issue="not_ingested", message=(
                f"{ref.repo_id}{'@' + ref.revision if ref.revision else ''} has no captured evidence in this store; "
                "it cannot be evaluated")))
            continue
        repo, sha = rid.removeprefix("hf:").rsplit("@", 1)
        art = None
        if ref.filename and not any(c in ref.filename for c in "*?[]"):
            aid = artifact_id(repo, sha, ref.filename)
            if store.single("MATCH (a:Artifact {id: $id}) RETURN a.id AS id", {"id": aid}):
                art = ref.filename
            else:
                notes.append(f"{ref.file}:{ref.line}: artifact {ref.filename} not captured; all artifacts in scope")
        key = (rid, art)
        if key in seen:
            continue
        seen[key] = True
        model = {"repo_id": repo, "revision": sha} | ({"artifact": art} if art else {})
        slots.append({"name": f"m{len(slots) + 1}-{_slug(repo.split('/')[-1], 40)}", "model": model})
        if not ref.revision:
            notes.append(f"{ref.file}:{ref.line}: {ref.repo_id} is not pinned in code; audited at the head "
                         f"observed at ingest ({sha[:12]})")
    if not slots:
        return None, findings, notes
    import yaml

    doc = {"application": {"id": f"app:scan-{_slug(root_name, 40)}", "name": f"Scanned repository {root_name}",
                           "description": "Generated from a static scan of supported model-loading calls.",
                           "synthetic": store.corpus() == "synthetic"}, "slots": slots}
    return parse_manifest(yaml.safe_dump(doc, sort_keys=False).encode()), findings, notes


def _match_manifest(manifest: Manifest, refs: list[ModelReference]) -> tuple[list[ReferenceFinding], list[str]]:
    findings, notes, used = [], [], set()
    for ref in refs:
        if ref.repo_id is None:
            continue
        slots = [s for s in manifest.slots if s.model.repo_id.casefold() == ref.repo_id.casefold()]
        if not slots:
            findings.append(ReferenceFinding(reference=ref, issue="undeclared_in_manifest", message=(
                f"{ref.repo_id} is loaded in code but not declared in modelveto.yaml")))
            continue
        same = [s for s in slots if not ref.revision or not s.model.revision or s.model.revision == ref.revision]
        if not same:
            findings.append(ReferenceFinding(reference=ref, issue="revision_differs_from_manifest", message=(
                f"code pins {ref.repo_id}@{ref.revision}, the manifest declares "
                f"{', '.join(str(s.model.revision) for s in slots)}")))
            continue
        used.update(s.name for s in same)
    for s in manifest.slots:
        if s.name not in used:
            notes.append(f"manifest slot {s.name} ({s.model.repo_id}) has no supported reference in scanned code")
    return findings, notes


def audit_repository(store: GraphStore, policy: Policy, root: str | Path, *,
                     registry: DecisionRegistry | None = None) -> RepositoryAuditResult:
    base = Path(root).resolve()
    scan = scan_repository(base)
    findings = [ReferenceFinding(reference=r, issue=_ISSUE[r.status], message=f"{r.call} at {r.file}:{r.line}: "
                                 f"{r.detail or r.status}") for r in scan.references if r.status in _ISSUE]
    mpath = base / "modelveto.yaml"
    notes: list[str] = []
    if mpath.is_file() and not mpath.is_symlink():
        with mpath.open("rb") as fh:
            data = fh.read(MAX_MANIFEST_BYTES + 1)
        try:
            manifest = parse_manifest(data)
        except ManifestError as exc:
            raise OperationError("invalid_input", f"modelveto.yaml: {exc}") from None
        extra, notes = _match_manifest(manifest, scan.references)
        source = "repository_manifest"
    else:
        manifest, extra, notes = manifest_from_scan(store, scan.references, base.name)
        source = "generated_from_scan" if manifest else "none"
    findings += extra
    project = audit_project_op(store, policy, registry or DecisionRegistry(), manifest=manifest) if manifest else None
    if project is not None and project.verdict.value == "BLOCK":
        verdict = "BLOCK"
    elif findings or (project is not None and project.verdict.value == "UNKNOWN"):
        verdict = "UNKNOWN"
    else:
        verdict = "PASS"
    if not scan.references:
        notes.append("no supported model-loading call found; the narrow scanner does not prove absence")
    return RepositoryAuditResult(scan=scan, manifest_source=source, project=project, findings=findings, notes=notes,
                                 verdict=verdict, approved=verdict == "PASS", policy_id=policy.id,
                                 engine_version=ENGINE_VERSION)
