"""Before/after model-coverage comparison under identical policies and application requirements (no network).

Measures both stores with the production evaluator (`coverage.measure`), diffs verdicts of every revision present in
BOTH stores (false-approval regression check: a BLOCK that stops being BLOCK, or a PASS without accepted foundation
evidence, is flagged), and runs the same illustrative application scenarios on both (`simulation.scenarios`; a
scenario whose original revision is absent from a store is reported as such, not as a failure).

  uv run python -m app.evidence.compare --old ../.tmp/old.rl --new ../data/modelveto.rl \
      --manifests ../data/manifests --policy strict-permissive --policy publisher-documented-origin --out cmp.json
Sample: every revision in each store (no sampling); the stores are a TARGETED corpus, not all of Hugging Face.
"""

from __future__ import annotations

import argparse
import json
import shutil
import tempfile
from collections import Counter
from pathlib import Path

from app.evidence.coverage import measure
from app.graph.store import GraphStore
from app.policy.manifest import parse_manifest
from app.policy.profile import load_policy
from app.simulation.scenarios import NO_COMPLIANT, run_scenarios

__all__ = ["compare"]


def _measure(path: Path, policies) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "m.rl"
        shutil.copyfile(path, copy)
        with GraphStore(copy) as s:
            return measure(s, policies)


def _present(path: Path, manifests: list[Path]) -> list[Path]:
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "p.rl"
        shutil.copyfile(path, copy)
        with GraphStore(copy) as s:
            out = []
            for mp in manifests:
                m = parse_manifest(mp.read_bytes())
                ids = [f"hf:{sl.model.repo_id}@{sl.model.revision}" for sl in m.slots]
                if all(s.single("MATCH (v:ModelRevision {id: $id}) RETURN v.id AS id", {"id": i}) for i in ids):
                    out.append(mp)
            return out


def _scenario_summary(results: list[dict], all_apps: list[str]) -> dict:
    by_policy: dict[str, dict] = {}
    for r in results:
        d = by_policy.setdefault(r["policy"], {"with_approved_replacement": [], "no_compliant": [], "find_ms": [],
                                               "simulate_ms": [], "families": set()})
        if r["outcome"] == NO_COMPLIANT:
            d["no_compliant"].append(r["application"])
        else:
            d["with_approved_replacement"].append(r["application"])
            op, cp = r["original"].get("parameter_count"), r["candidate"].get("parameter_count")
            d.setdefault("chosen", {})[r["application"]] = {
                "candidate": r["candidate"]["revision"], "candidate_params": cp, "original_params": op,
                # post-hoc metric (defined after the first comparison run): same size class = ≥ 50% of the original
                "same_size_class": bool(op and cp and cp >= op / 2)}
            d["simulate_ms"].append(r["simulate_ms"])
            d["families"].update(x.removeprefix("hf:").split("@")[0] for x in r["candidate"]["foundation_roots"])
        d["find_ms"].append(r["find_ms"])
    for d in by_policy.values():
        d["families"] = sorted(d["families"])
        for k in ("find_ms", "simulate_ms"):
            v = d.pop(k)
            d[f"mean_{k}"] = round(sum(v) / len(v), 1) if v else None
    return {"applications": all_apps, "by_policy": by_policy}


def compare(old: Path, new: Path, manifests: list[Path], policy_refs: list[str]) -> dict:
    policies = [load_policy(p) for p in policy_refs]
    mo, mn = _measure(old, policies), _measure(new, policies)
    out: dict = {"sample": "every revision of each store (targeted corpus; not representative of all Hugging Face)",
                 "old": {"revisions": mo["revisions"], "gguf_revisions": mo["gguf_revisions"]},
                 "new": {"revisions": mn["revisions"], "gguf_revisions": mn["gguf_revisions"]}, "policies": {}}
    for p in policies:
        po, pn = mo["policies"][p.id], mn["policies"][p.id]
        common = sorted(set(po["verdict_by_revision"]) & set(pn["verdict_by_revision"]))
        trans = Counter(f"{po['verdict_by_revision'][r]}->{pn['verdict_by_revision'][r]}" for r in common)
        changed = {r: [po["verdict_by_revision"][r], pn["verdict_by_revision"][r]] for r in common
                   if po["verdict_by_revision"][r] != pn["verdict_by_revision"][r]}
        new_pass_roots = {x["id"]: x["roots"] for x in pn["pass_revisions"]}
        flags = [r for r, (a, b) in changed.items() if a == "BLOCK"]           # a proven violation disappeared
        flags += [r for r, root in new_pass_roots.items() if not root]         # PASS without an accepted root
        out["policies"][p.id] = {
            "policy_sha256": p.sha256,
            "old": {k: po[k] for k in ("verdicts", "unknown_reason_codes", "pass_root_families", "pass_by_param_budget",
                                       "pass_gguf", "mean_audit_ms")},
            "new": {k: pn[k] for k in ("verdicts", "unknown_reason_codes", "pass_root_families", "pass_by_param_budget",
                                       "pass_gguf", "mean_audit_ms")},
            "pass_families_old": len(po["pass_root_families"]), "pass_families_new": len(pn["pass_root_families"]),
            "common_revisions": len(common), "transitions_on_common": dict(sorted(trans.items())),
            "changed_on_common": changed, "false_approval_flags": sorted(set(flags)),
            "new_pass_revisions": sorted(new_pass_roots),
        }
    apps = [parse_manifest(m.read_bytes()).application.id for m in manifests]
    old_present = _present(old, manifests)
    out["scenarios"] = {
        "old": _scenario_summary(run_scenarios(old, old_present, policies), apps) | {
            "original_absent_from_store": sorted(set(apps) - {parse_manifest(m.read_bytes()).application.id
                                                              for m in old_present})},
        "new": _scenario_summary(run_scenarios(new, manifests, policies), apps),
    }
    return out


def main() -> None:  # pragma: no cover - exercised by the documented command
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--old", required=True)
    ap.add_argument("--new", required=True)
    ap.add_argument("--manifests", required=True)
    ap.add_argument("--policy", action="append", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    res = compare(Path(a.old), Path(a.new), sorted(Path(a.manifests).glob("*.yaml")), a.policy)
    Path(a.out).write_text(json.dumps(res, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    for pid, p in res["policies"].items():
        print(pid, "old", p["old"]["verdicts"], "new", p["new"]["verdicts"], "families", p["pass_families_old"], "->",
              p["pass_families_new"], "transitions", p["transitions_on_common"], "flags", p["false_approval_flags"])
    for side in ("old", "new"):
        for pid, d in res["scenarios"][side]["by_policy"].items():
            print(side, pid, "approved:", d["with_approved_replacement"], "none:", d["no_compliant"],
                  "find", d["mean_find_ms"], "sim", d["mean_simulate_ms"])
    print("old store lacks originals for:", res["scenarios"]["old"]["original_absent_from_store"])


if __name__ == "__main__":  # pragma: no cover
    main()
