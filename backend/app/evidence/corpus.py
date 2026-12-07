"""Build a REAL-evidence Relate store from Codex's captured corpus (MV-007), fully offline.

Runs Codex's own ingestion functions (`crawl`, `capture_model`, `inspect_artifact`) in offline mode against the local
raw cache, so no network request is made and no ingestion logic is duplicated; then re-canonicalizes evidence ids
(MEMORY M-013), reconciles claims/gaps (`reconcile.derive`) and loads a `real`-corpus store.

  uv run python -m app.evidence.corpus --store ../.tmp/real/modelveto-real.rl \
      --snapshot ../data/evidence/feasibility-2026-12-06.json=../.tmp/codex-cache/feasibility \
      --snapshot ../data/evidence/feasibility-targeted-2026-12-06.json=../.tmp/codex-cache/verify

Earlier snapshots win per subject; later snapshots only add revisions/artifacts not already covered.
`--records <evidence.json>` adds extra canonical evidence records (e.g. reviewed publisher-origin documents) for
revisions already in the corpus.

Redistributable snapshot (the canonical store never depends on another worktree's gitignored cache):
  ... --export-snapshot ../data/evidence/canonical/modelveto-evidence-<date>.json   (from raw caches, once)
  uv run python -m app.evidence.corpus --store ../data/modelveto.rl --force \
      --evidence-snapshot ../data/evidence/canonical/modelveto-evidence-<date>.json   (offline rebuild, no cache)
License-file TEXT is withheld from the snapshot (URL and content hash kept, `parser` suffixed `+text-withheld`):
ModelVeto never interprets license text and does not redistribute license documents.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field
from pathlib import Path

from app.contracts.ids import new_evidence_record
from app.contracts.models import EvidenceRecord
from app.evidence.reconcile import ReconcileContext, canonicalize, derive, revision_metadata
from app.graph.invariants import check_invariants
from app.graph.records import (
    ArtifactRecord,
    GraphDataset,
    ParentResolution,
    RepositoryRecord,
    RevisionRecord,
    artifact_id,
)
from app.graph.store import GraphStore
from app.graph.writer import GraphWriter
from app.ingestion.crawl import crawl
from app.ingestion.evidence_capture import capture_model
from app.ingestion.feasibility import inspect_artifact
from app.ingestion.hub_client import HubClient

__all__ = ["CorpusBuild", "add_records", "build_corpus", "export_snapshot", "finalize", "load_evidence_snapshot",
           "load_snapshot"]
SNAPSHOT_FORMAT = "mv-evidence-snapshot/1"
WITHHELD = "+text-withheld"

_HEADER_STATUSES = {"ok", "range_not_supported", "byte_cap_exceeded", "timeout", "parse_error", "http_error",
                    "redirect_refused"}
_FETCH_STATUS = {"gated": "gated", "redirect_refused": "error", "model_limit": "not_fetched",
                 "depth_limit": "not_fetched", "private_or_unknown_visibility": "private"}


@dataclass
class CorpusBuild:
    repositories: dict[str, RepositoryRecord] = field(default_factory=dict)  # casefold repo -> record
    revisions: dict[str, RevisionRecord] = field(default_factory=dict)
    artifacts: dict[str, ArtifactRecord] = field(default_factory=dict)
    evidence: dict[str, EvidenceRecord] = field(default_factory=dict)
    crawl_status: dict[str, str] = field(default_factory=dict)  # casefold repo -> status (unresolved repos)
    stats: dict[str, int] = field(default_factory=dict)


def _hub_metadata_records(model, rid: str) -> list[EvidenceRecord]:
    """Slot-relevant fields from the same cached Hub API response Codex captured (content hash = response body)."""
    try:
        data = model.source.json()
    except ValueError:
        return []
    picks = {
        "pipeline_tag": data.get("pipeline_tag"),
        "gguf.total": (data.get("gguf") or {}).get("total") if isinstance(data.get("gguf"), dict) else None,
        "gguf.architecture": (data.get("gguf") or {}).get("architecture") if isinstance(data.get("gguf"), dict)
        else None,
        "safetensors.total": (data.get("safetensors") or {}).get("total")
        if isinstance(data.get("safetensors"), dict) else None,
        "config.model_type": (data.get("config") or {}).get("model_type") if isinstance(data.get("config"), dict)
        else None,
    }
    import hashlib

    body_hash = hashlib.sha256(model.source.body or b"").hexdigest()
    out = []
    for fld, value in sorted(picks.items()):
        if isinstance(value, bool) or not isinstance(value, (str, int)):
            continue
        out.append(new_evidence_record(
            source_kind="hub_api", url=model.source.url, revision_sha=model.sha, subject_id=rid, field=fld,
            raw_value=str(value)[:4096], content_sha256=body_hash, retrieved_at=model.source.retrieved_at,
            parser="python-json", parser_version="1", status="ok", bytes_read=len(model.source.body or b""),
        ))
    return out


def load_snapshot(build: CorpusBuild, snapshot_path: Path, cache: Path) -> None:
    snap = json.loads(Path(snapshot_path).read_bytes())
    if snap.get("sample") != "real":
        raise ValueError(f"{snapshot_path} is not a real-sample snapshot")
    pins = {m["id"]: m["sha"] for m in snap["models"]}
    for repo, status in (snap.get("gaps") or {}).items():
        build.crawl_status.setdefault(repo.casefold(), status)
    misses = 0
    with HubClient(cache / "hub", offline=True) as client:
        models, gaps, _ = crawl(client, list(pins), pins=pins, max_models=300, max_depth=0)
        for repo, status in gaps.items():
            build.crawl_status.setdefault(repo.casefold(), status)
        for key, model in sorted(models.items()):
            rid = f"hf:{model.repo}@{model.sha}"
            if rid in build.revisions:
                continue  # an earlier snapshot already covers this revision
            records, statuses = capture_model(client, model)
            misses += sum(s == "cache_miss" for s in statuses.values())
            build.repositories[key] = RepositoryRecord(
                id=f"hf:{model.repo}", repo_id=model.repo, fetch_status="ok", last_seen_sha=model.sha,
                gated=bool(model.gated) and model.gated != "False",
            )
            build.revisions[rid] = RevisionRecord(
                id=rid, repo_id=model.repo, revision_sha=model.sha, pinned_basis="head_at_fetch",
                retrieved_at=model.source.retrieved_at,
            )
            for rec in [*(canonicalize(r) for r in records), *_hub_metadata_records(model, rid)]:
                build.evidence[rec.id] = rec
        for art in snap.get("artifacts", []):
            model = models.get(art["id"].casefold())
            path = art.get("path")
            if model is None or not path:
                continue
            aid = artifact_id(model.repo, model.sha, path)
            if aid in build.artifacts or f"hf:{model.repo}@{model.sha}" not in build.revisions:
                continue
            captured, records, _ = inspect_artifact(model, path, cache / "gguf", True)
            status = (captured.get("result") or {}).get("status")
            if status == "cache_miss":
                misses += 1
                continue
            build.artifacts[aid] = ArtifactRecord(
                id=aid, revision_id=f"hf:{model.repo}@{model.sha}", path=path, format="gguf",
                header_status=status if status in _HEADER_STATUSES else "parse_error")
            for rec in records:
                c = canonicalize(rec)
                build.evidence[c.id] = c
    build.stats[f"cache_misses:{Path(snapshot_path).name}"] = misses


def add_records(build: CorpusBuild, records: list[EvidenceRecord], source: str) -> None:
    """Add canonical evidence records whose subject revision/artifact is already in the corpus (else refuse)."""
    subjects = set(build.revisions) | set(build.artifacts)
    for rec in records:
        c = canonicalize(rec)
        if c.id != rec.id:
            raise ValueError(f"{source}: record {rec.id} is not canonical")
        if c.synthetic:
            raise ValueError(f"{source}: synthetic record {rec.id} cannot enter the real corpus")
        if c.subject_id not in subjects:
            raise ValueError(f"{source}: record {rec.id} names {c.subject_id}, which is not in the corpus")
        build.evidence[c.id] = c
    build.stats[f"records:{Path(source).name}"] = len(records)


def add_pack(build: CorpusBuild, path: Path) -> list[str]:
    """Merge a Codex public evidence pack (`modelveto-public-evidence/1`, MV-021): add only revisions of repositories
    the corpus does not already hold (so no repository gets two pinned revisions), with their artifacts and evidence."""
    doc = json.loads(Path(path).read_bytes())
    if not isinstance(doc, dict) or doc.get("format") != "modelveto-public-evidence/1":
        raise ValueError(f"{path} is not a modelveto-public-evidence/1 pack")
    ds = GraphDataset.model_validate(doc["source"])
    if ds.corpus != "real" or any(e.synthetic for e in ds.evidence):
        raise ValueError(f"{path} must contain real evidence only")
    added: list[str] = []
    new_revs = {r.id for r in ds.revisions if r.repo_id.casefold() not in build.repositories}
    for repo in ds.repositories:
        key = repo.repo_id.casefold()
        if key not in build.repositories and any(r.repo_id.casefold() == key for r in ds.revisions
                                                 if r.id in new_revs):
            build.repositories[key] = repo
            build.crawl_status.pop(key, None)
    for r in ds.revisions:
        if r.id in new_revs:
            build.revisions[r.id] = r
            added.append(r.id)
    new_arts = {a.id for a in ds.artifacts if a.revision_id in new_revs}
    for a in ds.artifacts:
        if a.id in new_arts:
            build.artifacts[a.id] = a
    # Artifacts inspected for a revision the corpus already holds at the IDENTICAL commit (same repo, same sha) are
    # added with their own header evidence; the revision's existing evidence is never replaced or duplicated.
    same_revs = {r.id for r in ds.revisions if r.id in build.revisions}
    extra_arts = {a.id for a in ds.artifacts if a.revision_id in same_revs and a.id not in build.artifacts}
    for a in ds.artifacts:
        if a.id in extra_arts:
            build.artifacts[a.id] = a
    for e in ds.evidence:
        if e.subject_id in new_revs or e.subject_id in new_arts or e.subject_id in extra_arts:
            if canonicalize(e).id != e.id:
                raise ValueError(f"{path}: evidence {e.id} does not match its content")
            build.evidence[e.id] = e
    build.stats[f"pack:{Path(path).name}"] = len(added)
    build.stats[f"pack-artifacts-on-existing:{Path(path).name}"] = len(extra_arts)
    return added


def _withhold_text(rec: EvidenceRecord) -> EvidenceRecord:
    if rec.source_kind.value != "license_file" or rec.raw_value is None:
        return rec
    data = rec.model_dump(mode="json")
    data.update(raw_value=None, raw_truncated=False, parser=rec.parser + WITHHELD)
    data.pop("id")
    return new_evidence_record(**data)


def export_snapshot(build: CorpusBuild, path: Path, sources: list[str]) -> dict:
    """Write the compact, redistributable evidence snapshot the canonical store is rebuilt from."""
    doc = {
        "format": SNAPSHOT_FORMAT, "corpus": "real", "sources": sources,
        "note": ("Pinned public Hugging Face metadata captured by Codex (MV-004/005/006) plus reviewed publisher "
                 "documents; license-file text withheld (URL + hash kept). Evidence is untrusted data."),
        "repositories": [r.model_dump(mode="json", exclude_none=True) for _, r in sorted(build.repositories.items())],
        "revisions": [r.model_dump(mode="json", exclude_none=True) for _, r in sorted(build.revisions.items())],
        "artifacts": [a.model_dump(mode="json", exclude_none=True) for _, a in sorted(build.artifacts.items())],
        "crawl_status": dict(sorted(build.crawl_status.items())),
        "evidence": sorted((_withhold_text(e).model_dump(mode="json", exclude_none=True)
                            for e in build.evidence.values()), key=lambda e: e["id"]),
    }
    data = json.dumps(doc, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode() + b"\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return {"path": str(path), "bytes": len(data), "evidence": len(doc["evidence"]),
            "revisions": len(doc["revisions"])}


def load_evidence_snapshot(path: Path) -> CorpusBuild:
    doc = json.loads(Path(path).read_bytes())
    if doc.get("format") != SNAPSHOT_FORMAT or doc.get("corpus") != "real":
        raise ValueError(f"{path} is not a {SNAPSHOT_FORMAT} real-corpus snapshot")
    build = CorpusBuild()
    for r in doc["repositories"]:
        rec = RepositoryRecord.model_validate(r)
        build.repositories[rec.repo_id.casefold()] = rec
    build.revisions = {r["id"]: RevisionRecord.model_validate(r) for r in doc["revisions"]}
    build.artifacts = {a["id"]: ArtifactRecord.model_validate(a) for a in doc["artifacts"]}
    build.crawl_status = dict(doc.get("crawl_status") or {})
    for e in doc["evidence"]:
        rec = EvidenceRecord.model_validate(e)
        if canonicalize(rec).id != rec.id:
            raise ValueError(f"{path}: evidence {rec.id} does not match its content")
        build.evidence[rec.id] = rec
    build.stats["snapshot_evidence"] = len(build.evidence)
    return build


def build_corpus(snapshots: list[tuple[Path, Path]], extra: list[Path] | None = None
                 ) -> tuple[GraphDataset, CorpusBuild, list[str]]:
    build = CorpusBuild()
    for snap, cache in snapshots:
        load_snapshot(build, snap, cache)
    for path in extra or []:
        add_records(build, [EvidenceRecord.model_validate(r) for r in json.loads(Path(path).read_bytes())], str(path))
    ds, notes = finalize(build)
    return ds, build, notes


def finalize(build: CorpusBuild) -> tuple[GraphDataset, list[str]]:
    """Reconcile a loaded corpus into a GraphDataset (claims, resolutions, gaps derived from evidence)."""
    revisions = {rid: r.repo_id for rid, r in build.revisions.items()}
    ctx = ReconcileContext(
        revisions=revisions,
        artifacts={a.id: a.revision_id for a in build.artifacts.values()},
        resolved={r.repo_id.casefold(): rid for rid, r in build.revisions.items()},
        canonical_repo={k: r.repo_id for k, r in build.repositories.items()},
        repo_status=build.crawl_status,
    )
    derived = derive(build.evidence.values(), ctx)
    notes: list[str] = []
    by_subject: dict[str, list[EvidenceRecord]] = {}
    for rec in build.evidence.values():
        by_subject.setdefault(rec.subject_id, []).append(rec)
    revs = []
    gaps = list(derived.gaps)
    for rid, rev in sorted(build.revisions.items()):
        props, conflicts = revision_metadata(by_subject.get(rid, []))
        revs.append(rev.model_copy(update=props))
        for note in conflicts:
            from app.contracts.ids import gap_id

            gaps.append({"id": gap_id(rid, "missing_slot_metadata", "param_count"), "subject_id": rid,
                         "kind": "missing_slot_metadata", "detail": note})
            notes.append(f"{rid}: {note}")
    repos = dict(build.repositories)
    for c in derived.ancestry_claims:
        key = c.parent_repo_id.casefold()
        if key not in repos:
            status = build.crawl_status.get(key, "not_fetched")
            repos[key] = RepositoryRecord(id=f"hf:{c.parent_repo_id}", repo_id=c.parent_repo_id,
                                          fetch_status=_FETCH_STATUS.get(status, "error"), gated=status == "gated")
    subjects = set(build.revisions) | set(build.artifacts)
    ds = GraphDataset(
        corpus="real", repositories=sorted(repos.values(), key=lambda r: r.id), revisions=revs,
        artifacts=sorted(build.artifacts.values(), key=lambda a: a.id),
        evidence=sorted((e for e in build.evidence.values() if e.subject_id in subjects), key=lambda e: e.id),
        license_claims=derived.license_claims, ancestry_claims=derived.ancestry_claims,
        foundation_claims=derived.foundation_claims,
        parent_resolutions=[ParentResolution(claim_id=r.claim_id, parent_revision_id=r.parent_revision_id)
                            for r in derived.resolutions], gaps=gaps,
    )
    return ds, notes


def main() -> None:  # pragma: no cover - exercised by the documented command
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--store", required=True)
    ap.add_argument("--snapshot", action="append", default=[], help="<snapshot.json>=<cache dir> (raw-cache mode)")
    ap.add_argument("--records", action="append", default=[], help="extra canonical evidence records (JSON list)")
    ap.add_argument("--evidence-snapshot", help="rebuild offline from a committed mv-evidence-snapshot/1 file")
    ap.add_argument("--pack", action="append", default=[], help="merge a Codex public evidence pack (new repos only)")
    ap.add_argument("--export-snapshot", help="write the redistributable evidence snapshot")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    store_path = Path(a.store).resolve()
    if store_path == (Path(__file__).resolve().parents[3] / "data" / "modelveto.rl").resolve() and not a.force:
        raise SystemExit("refusing to write data/modelveto.rl without --force (coordinator only)")
    if store_path.exists():
        if not a.force:
            raise SystemExit(f"{store_path} exists; pass --force to rebuild this scratch store")
        store_path.unlink()
    if bool(a.evidence_snapshot) == bool(a.snapshot):
        raise SystemExit("give either --evidence-snapshot (offline rebuild) or one or more --snapshot pairs")
    exported = None
    if a.evidence_snapshot and a.export_snapshot and Path(a.export_snapshot).resolve() ==             Path(a.evidence_snapshot).resolve():
        raise SystemExit("--export-snapshot must not overwrite the input snapshot")
    if a.evidence_snapshot:
        build = load_evidence_snapshot(Path(a.evidence_snapshot))
        for path in a.pack:
            add_pack(build, Path(path))
        for path in a.records:
            add_records(build, [EvidenceRecord.model_validate(r) for r in json.loads(Path(path).read_bytes())], path)
        ds, notes = finalize(build)
        if a.export_snapshot:
            prior = json.loads(Path(a.evidence_snapshot).read_bytes()).get("sources", [])
            exported = export_snapshot(build, Path(a.export_snapshot),
                                       [*prior, *(Path(p).name for p in a.pack + a.records)])
    else:
        pairs = []
        for spec in a.snapshot:
            snap, _, cache = spec.partition("=")
            pairs.append((Path(snap), Path(cache)))
        build = CorpusBuild()
        for snap, cache in pairs:
            load_snapshot(build, snap, cache)
        for path in a.pack:
            add_pack(build, Path(path))
        for path in a.records:
            add_records(build, [EvidenceRecord.model_validate(r) for r in json.loads(Path(path).read_bytes())], path)
        ds, notes = finalize(build)
        if a.export_snapshot:
            exported = export_snapshot(build, Path(a.export_snapshot),
                                       [Path(s.partition("=")[0]).name for s in a.snapshot]
                                       + [Path(p).name for p in a.pack + a.records])
    with GraphStore(store_path) as store:
        counts = GraphWriter(store).load_dataset(ds)
        cycles = GraphWriter(store).record_cycle_gaps()
        violations = check_invariants(store)
    print(json.dumps({"store": str(store_path), "corpus": "real", "counts": counts, "cycle_members": len(cycles),
                      "invariant_violations": [v.__dict__ for v in violations][:10], "stats": build.stats,
                      "notes": notes[:10], "exported_snapshot": exported}, indent=2))
    if violations:
        raise SystemExit(1)


if __name__ == "__main__":  # pragma: no cover
    main()
