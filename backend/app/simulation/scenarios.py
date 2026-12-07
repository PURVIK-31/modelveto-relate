"""Real replacement scenarios over the canonical store (model-coverage evaluation; no network).

For every illustrative application manifest (synthetic wiring over REAL evidence) and every requested policy:
 1. audit the original dependency;            2. record the actual policy conflict (non-INFO reasons);
 3. find eligible alternatives (ranked);      4. evaluate the top-ranked PASS candidate's complete declared ancestry;
 5. check the slot's declared requirements;   6–8. simulate the swap in a native Relate transaction and roll back;
 9. confirm the original logical graph was restored (before == after ≠ during);
10. export the certificate;                   11. verify it independently offline;   12. replay it natively.
The candidate is never hardcoded: it is rank 1 of `find_candidates` when that candidate is PASS. When no candidate is
PASS the scenario records "No compliant replacement found under this policy." with the closest candidates' failed
constraints. Steps 10–12 run only with `--certs` (a directory), for the policies named by `--cert-policy`.

  uv run python -m app.simulation.scenarios --store ../data/modelveto.rl --manifests ../data/manifests \
      --policy strict-permissive --policy publisher-documented-origin --json out.json [--certs DIR --cert-policy ...]
"""

from __future__ import annotations

import argparse
import json
import shutil
import tempfile
import time
from pathlib import Path

from app.certificates.export import export_simulation
from app.certificates.replay import replay_bundle
from app.certificates.verify import verify_bundle
from app.graph.snapshot import logical_snapshot
from app.graph.store import GraphStore
from app.policy.manifest import apply_manifest, parse_manifest
from app.policy.profile import Policy, load_policy
from app.policy.service import audit_revision, audit_slot
from app.simulation.replace import constraint_categories, find_candidates, simulate_replacement

__all__ = ["NO_COMPLIANT", "run_scenarios"]

NO_COMPLIANT = "No compliant replacement found under this policy."
CREATED_AT = "2026-12-06T00:00:00Z"  # explicit export argument: certificates stay byte-reproducible


def _reasons(res) -> list[dict]:
    return [{"code": r.code.value, "severity": r.severity.value, "subject": r.subject_id} for r in res.reasons
            if r.severity.value != "INFO"]


def _roots(res) -> list[str]:
    return sorted({r.subject_id for r in res.reasons if r.code.value == "FOUNDATION_ROOT_EVIDENCED"})


def _one(store: GraphStore, manifest_path: Path, policy: Policy, certs: Path | None, replay_dir: Path) -> dict:
    m = parse_manifest(manifest_path.read_bytes())
    app = m.application.id
    slot_name = m.slots[0].name
    slot_id = f"slot:{app.removeprefix('app:')}/{slot_name}"
    base = logical_snapshot(store)
    out: dict = {"application": app, "slot": slot_id, "policy": policy.id, "synthetic_wiring": m.application.synthetic,
                 "requirements": m.slots[0].requirements.model_dump(exclude_none=True)}
    original = audit_slot(store, slot_id, policy)
    orig_row = store.single("MATCH (v:ModelRevision {id: $id}) RETURN v.param_count AS p",
                            {"id": original.subject.revision_id})
    out["original"] = {"revision": original.subject.revision_id, "verdict": original.verdict.value,
                       "parameter_count": orig_row["p"] if orig_row else None,
                       "conflict": _reasons(original), "failed_constraints": constraint_categories(original.reasons)}
    t0 = time.perf_counter()
    cands = find_candidates(store, slot_id, policy, limit=20)
    out["find_ms"] = round(1000 * (time.perf_counter() - t0), 1)
    approved = [c for c in cands if c.verdict.value == "PASS"]
    out["candidates"] = {"returned": len(cands), "approved": len(approved),
                         "requires_review": sum(c.verdict.value == "UNKNOWN" for c in cands),
                         "rejected": sum(c.verdict.value == "BLOCK" for c in cands),
                         "approved_ids": [c.revision_id for c in approved]}
    if not approved:
        out["outcome"] = NO_COMPLIANT
        out["closest"] = [{"revision": c.revision_id, "verdict": c.verdict.value,
                           "failed_constraints": c.failed_constraints} for c in cands[:3]]
        assert logical_snapshot(store) == base
        return out
    best = cands[0]
    standalone = audit_revision(store, best.revision_id, policy)  # step 4: complete declared ancestry
    out["candidate"] = {"revision": best.revision_id, "rank": best.rank, "artifact": best.artifact_id,
                        "parameter_count": best.parameter_count, "architecture": best.architecture,
                        "standalone_verdict": standalone.verdict.value, "lineage_nodes": len(standalone.lineage.nodes),
                        "foundation_roots": _roots(standalone), "requirement_checks": {
                            k: v.value for k, v in best.requirement_checks.items()}}
    t0 = time.perf_counter()
    sim = simulate_replacement(store, app, slot_id, best.revision_id, policy)
    out["simulate_ms"] = round(1000 * (time.perf_counter() - t0), 1)
    slot_after = next(s.result for s in sim.candidate.slots if s.slot_id == slot_id)
    out["simulation"] = {"original_verdict": sim.original.verdict.value, "candidate_verdict": slot_after.verdict.value,
                         "rollback": sim.rollback.model_dump(mode="json")}
    out["outcome"] = f"{out['original']['verdict']} -> {slot_after.verdict.value}"
    if certs is not None:
        bundle = certs / f"{app.removeprefix('app:')}--{policy.name}"
        if bundle.exists():
            shutil.rmtree(bundle)
        info = export_simulation(store, policy, bundle, sim, created_at=CREATED_AT)
        ver = verify_bundle(bundle)
        rep = replay_bundle(bundle, replay_dir / f"{bundle.name}.rl")
        out["certificate"] = {"bundle": bundle.name, "bundle_sha256": info["bundle_sha256"],
                              "verification": ver.status.value, "recomputed_verdict": ver.recomputed_verdict,
                              "problems": [str(p) for p in ver.problems],
                              "native_replay_ok": rep["ok"], "replay_checks": len(rep["checks"])}
    assert logical_snapshot(store) == base, "scenario left the store changed"
    out["store_unchanged"] = True
    return out


def run_scenarios(store_path: Path, manifests: list[Path], policies: list[Policy], *, certs: Path | None = None,
                  cert_policies: set[str] | None = None) -> list[dict]:
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "scenarios.rl"
        shutil.copyfile(store_path, work)  # never write the given store
        with GraphStore(work) as store:
            for mp in manifests:
                apply_manifest(store, parse_manifest(mp.read_bytes()))
            for mp in manifests:
                for pol in policies:
                    want = certs if certs is not None and (cert_policies is None or pol.id in cert_policies) else None
                    results.append(_one(store, mp, pol, want, Path(tmp)))
    return results


def main() -> None:  # pragma: no cover - exercised by the documented command
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--store", required=True)
    ap.add_argument("--manifests", required=True, help="directory of illustrative manifests")
    ap.add_argument("--policy", action="append", required=True)
    ap.add_argument("--json")
    ap.add_argument("--certs", help="export + verify + replay certificates into this directory")
    ap.add_argument("--cert-policy", action="append", help="policy ids to certify (default: all)")
    a = ap.parse_args()
    manifests = sorted(Path(a.manifests).glob("*.yaml"))
    certs = Path(a.certs).resolve() if a.certs else None
    if certs:
        certs.mkdir(parents=True, exist_ok=True)
    res = run_scenarios(Path(a.store), manifests, [load_policy(p) for p in a.policy], certs=certs,
                        cert_policies=set(a.cert_policy) if a.cert_policy else None)
    text = json.dumps(res, indent=1, sort_keys=True)
    if a.json:
        Path(a.json).write_text(text + "\n", encoding="utf-8")
    for r in res:
        cand = r.get("candidate", {}).get("revision", "-")
        cert = r.get("certificate", {})
        print(f"{r['application']:<26} {r['policy']:<38} {r['outcome']:<52} {cand[3:70]:<68} "
              f"{cert.get('verification', '')} {'replay-ok' if cert.get('native_replay_ok') else ''}")


if __name__ == "__main__":  # pragma: no cover
    main()
