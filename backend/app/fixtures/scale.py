"""SYNTHETIC scale dataset for traversal timing (MV-008): a deterministic layered DAG with multi-parent merges.

Usage (timings, scratch store under .tmp/):  uv run python -m app.fixtures.scale --revisions 320
"""

from __future__ import annotations

import argparse
import random
import time
from pathlib import Path

from app.contracts.canonical import sha256_hex
from app.contracts.ids import ancestry_claim_id, foundation_claim_id, license_claim_id, new_evidence_record
from app.contracts.models import AncestryClaim, FoundationClaim, LicenseClaim
from app.graph.records import GraphDataset, ParentResolution, RepositoryRecord, RevisionRecord, repository_id

__all__ = ["build_scale_dataset"]

T0 = "2026-12-06T00:00:00Z"


def _ev(subject: str, repo: str, sha: str, kind: str, field: str, raw: str) -> object:
    return new_evidence_record(
        source_kind=kind, url=f"synthetic://huggingface.co/{repo}/resolve/{sha}/README.md", revision_sha=sha,
        subject_id=subject, field=field, raw_value=raw, content_sha256=sha256_hex(raw), retrieved_at=T0,
        parser="synthetic-scale", parser_version="1", status="ok", synthetic=True)


def build_scale_dataset(n: int = 320, roots: int = 20, seed: int = 20261206, restricted_every: int = 37) -> GraphDataset:
    rng = random.Random(seed)
    repos, revs, evs, lcs, acs, fcs, res = [], [], [], [], [], [], []
    ids: list[str] = []
    for i in range(n):
        repo = f"synthetic-org/scale-{i:04d}"
        sha = sha256_hex(repo)[:40]
        rid = f"{repository_id(repo)}@{sha}"
        repos.append(RepositoryRecord(id=repository_id(repo), repo_id=repo, fetch_status="ok", last_seen_sha=sha,
                                      synthetic=True))
        revs.append(RevisionRecord(id=rid, repo_id=repo, revision_sha=sha, retrieved_at=T0,
                                   pipeline_tag="text-generation", synthetic=True))
        lic = "llama3" if i % restricted_every == 5 else "apache-2.0"
        e = _ev(rid, repo, sha, "model_card", "cardData.license", lic)
        evs.append(e)
        lcs.append(LicenseClaim(id=license_claim_id(rid, "model_card", lic, [e.id]), subject_id=rid,
                                asserted_by="model_card", value_raw=lic, recognized=True, status="ok",
                                evidence_ids=[e.id]))
        if i < roots:
            basis = "synthetic scale foundation"
            e = _ev(rid, repo, sha, "org_attestation", "foundation_root", basis)
            evs.append(e)
            fcs.append(FoundationClaim(
                id=foundation_claim_id(rid, "org_attestation", "attested_root", "org_asserted", basis, [e.id]),
                subject_id=rid, asserted_by="org_attestation", assertion="attested_root", binding="org_asserted",
                basis=basis, evidence_ids=[e.id]))
        else:
            k = 2 if rng.random() < 0.3 else 1
            window = ids[max(0, i - 40):i]
            parents = sorted(set(rng.sample(window, min(k, len(window)))))
            prepos = [p.removeprefix("hf:").split("@")[0] for p in parents]
            raw = prepos[0] if len(prepos) == 1 else "[" + ", ".join(prepos) + "]"
            e = _ev(rid, repo, sha, "model_card", "cardData.base_model", raw)
            evs.append(e)
            rel = "merge" if len(parents) > 1 else "finetune"
            for p, prepo in zip(parents, prepos, strict=True):
                cid = ancestry_claim_id(rid, prepo, rel, [e.id])
                acs.append(AncestryClaim(id=cid, child_id=rid, parent_repo_id=prepo, relation=rel,
                                         asserted_by="model_card", parent_basis="pinned_by_source",
                                         evidence_ids=[e.id]))
                res.append(ParentResolution(claim_id=cid, parent_revision_id=p))
        ids.append(rid)
    return GraphDataset(corpus="synthetic", repositories=repos, revisions=revs, evidence=evs, license_claims=lcs,
                        ancestry_claims=acs, foundation_claims=fcs, parent_resolutions=res)


def main() -> None:  # pragma: no cover - manual benchmark
    from app.graph.queries import ancestry, impact, load_evaluation_input
    from app.graph.store import GraphStore
    from app.graph.writer import GraphWriter
    from app.policy.engine import evaluate
    from app.policy.profile import load_policy

    ap = argparse.ArgumentParser()
    ap.add_argument("--revisions", type=int, default=320)
    ap.add_argument("--store", default=str(Path(__file__).resolve().parents[3] / ".tmp" / "scale.rl"))
    a = ap.parse_args()
    path = Path(a.store)
    if path.exists():
        path.unlink()
    ds = build_scale_dataset(a.revisions)
    policy = load_policy("policy:strict-permissive@1")
    with GraphStore(path) as s:
        t = time.perf_counter()
        GraphWriter(s).load_dataset(ds)
        print(f"load {a.revisions} revisions / {len(ds.evidence)} evidence: {time.perf_counter() - t:.2f}s")
        last = ds.revisions[-1].id
        for label, fn in [
            ("Q_ANCESTRY_V1 (depth 12)", lambda: ancestry(s, last, 12)),
            ("Q_IMPACT_V1 (root 0)", lambda: impact(s, ds.revisions[0].id, 12)),
            ("load_evaluation_input", lambda: load_evaluation_input(s, last, max_depth=12, max_nodes=500)),
        ]:
            t = time.perf_counter()
            out = fn()
            size = len(out.revisions) if hasattr(out, "revisions") else len(out)
            print(f"{label}: {time.perf_counter() - t:.3f}s ({size} rows)")
        inp = load_evaluation_input(s, last, max_depth=12, max_nodes=500)
        t = time.perf_counter()
        r = evaluate(inp, policy)
        print(f"evaluate: {time.perf_counter() - t:.3f}s verdict={r.verdict.value} reasons={len(r.reasons)}")


if __name__ == "__main__":  # pragma: no cover
    main()
