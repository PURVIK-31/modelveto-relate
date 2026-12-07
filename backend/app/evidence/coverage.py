"""Measure verified model coverage of a store under registered policies (read-only; deterministic; no network).

Every revision in the store is audited with the production evaluator (`audit_revision`), so the counts are the same
verdicts the API/CLI/MCP return. Reported per policy: PASS/BLOCK/UNKNOWN, UNKNOWN reason codes, PASS model families
(the foundation roots PASS revisions descend from), PASS revisions by parameter budget, and GGUF PASS revisions.

  uv run python -m app.evidence.coverage --store ../data/modelveto.rl \
      --policy strict-permissive --policy publisher-documented-origin [--json out.json]

Pass an explicit `--org-registry` only to measure an ILLUSTRATIVE organization policy; such results are reported in a
separate, labeled section and must never be mixed into real publisher-policy statistics.
"""

from __future__ import annotations

import argparse
import json
import shutil
import tempfile
import time
from collections import Counter
from pathlib import Path

from app.contracts.models import Severity
from app.graph.store import GraphStore
from app.policy.overlay import organization_overlay
from app.policy.profile import Policy, load_policy
from app.policy.service import audit_revision

__all__ = ["BUDGETS", "budget_of", "measure"]

BUDGETS = [(500_000_000, "<=0.5B"), (2_000_000_000, "0.5-2B"), (4_000_000_000, "2-4B"), (8_000_000_000, "4-8B")]


def budget_of(params: int | None) -> str:
    if params is None:
        return "unknown"
    for hi, label in BUDGETS:
        if params <= hi:
            return label
    return ">8B"


def _roots(result) -> list[str]:
    return sorted({r.subject_id for r in result.reasons if r.code.value == "FOUNDATION_ROOT_EVIDENCED"})


def _family(root: str) -> str:
    return root.removeprefix("hf:").split("@", 1)[0]


def measure(store: GraphStore, policies: list[Policy]) -> dict:
    revs = store.run("MATCH (v:ModelRevision) RETURN v.id AS id, v.param_count AS params, "
                     "v.architecture AS arch, v.pipeline_tag AS task ORDER BY id")
    gguf = {r["rid"] for r in store.run("MATCH (v:ModelRevision)-[:HAS_ARTIFACT]->(a:Artifact {format: 'gguf'}) "
                                        "RETURN DISTINCT v.id AS rid")}
    out: dict = {"revisions": len(revs), "gguf_revisions": len(gguf), "policies": {}}
    for policy in policies:
        verdicts: Counter[str] = Counter()
        unknown_codes: Counter[str] = Counter()
        block_codes: Counter[str] = Counter()
        families: Counter[str] = Counter()
        budgets: Counter[str] = Counter()
        passing: list[dict] = []
        by_rev: dict[str, str] = {}
        t0 = time.perf_counter()
        with organization_overlay(store, policy):  # no-op unless the policy names an organization registry
            results = [(r, audit_revision(store, r["id"], policy)) for r in revs]
        for r, res in results:
            verdicts[res.verdict.value] += 1
            by_rev[r["id"]] = res.verdict.value
            for code in {x.code.value for x in res.reasons if x.severity is Severity.UNKNOWN}:
                unknown_codes[code] += 1
            for code in {x.code.value for x in res.reasons if x.severity is Severity.BLOCK}:
                block_codes[code] += 1
            if res.verdict.value == "PASS":
                roots = _roots(res)
                for fam in {_family(x) for x in roots}:
                    families[fam] += 1
                budgets[budget_of(r["params"])] += 1
                passing.append({"id": r["id"], "roots": roots, "params": r["params"], "architecture": r["arch"],
                                "task": r["task"], "gguf": r["id"] in gguf})
        elapsed = time.perf_counter() - t0
        out["policies"][policy.id] = {
            "policy_sha256": policy.sha256,
            "verdicts": dict(sorted(verdicts.items())),
            "unknown_reason_codes": dict(sorted(unknown_codes.items())),
            "block_reason_codes": dict(sorted(block_codes.items())),
            "pass_root_families": dict(sorted(families.items())),
            "pass_by_param_budget": dict(sorted(budgets.items())),
            "pass_gguf": sum(p["gguf"] for p in passing),
            "pass_revisions": passing,
            "verdict_by_revision": dict(sorted(by_rev.items())),
            "mean_audit_ms": round(1000 * elapsed / max(1, len(revs)), 2),
        }
    return out


def main() -> None:  # pragma: no cover - exercised by the documented command
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--store", required=True)
    ap.add_argument("--policy", action="append", required=True)
    ap.add_argument("--json")
    a = ap.parse_args()
    with tempfile.TemporaryDirectory() as tmp:  # never open the given store for writing
        copy = Path(tmp) / "coverage.rl"
        shutil.copyfile(a.store, copy)
        with GraphStore(copy) as store:
            result = measure(store, [load_policy(p) for p in a.policy])
    text = json.dumps(result, indent=1, sort_keys=True)
    if a.json:
        Path(a.json).write_text(text + "\n", encoding="utf-8")
    summary = {pid: {k: v for k, v in p.items() if k not in ("pass_revisions", "verdict_by_revision")}
               for pid, p in result["policies"].items()}
    print(json.dumps({"revisions": result["revisions"], "gguf_revisions": result["gguf_revisions"],
                      "policies": summary}, indent=1))


if __name__ == "__main__":  # pragma: no cover
    main()
