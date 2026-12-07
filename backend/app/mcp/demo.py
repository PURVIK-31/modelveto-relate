"""Drive the real ModelVeto MCP server over stdio through the agent-firewall workflow (demo + acceptance check).

  cd backend && uv run python -m app.mcp.demo [--policy policy:publisher-documented-origin@1]

Starts `python -m app.mcp` as a subprocess (a real MCP client session, mcp 2.3.0) on the canonical store with the
illustrative demo wiring applied to the server's private working copy, then calls:
  audit_repository(examples/local-assistant) → audit_project → find_replacements → simulate_replacement(best) →
  export_certificate → verify_certificate
and prints one line per step plus a JSON summary. Exit 0 only if every step succeeded.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters, stdio_client

ROOT = Path(__file__).resolve().parents[3]


def _data(res):
    if res.is_error:
        raise RuntimeError(res.content[0].text if res.content else "tool error")
    d = res.structured_content if res.structured_content is not None else json.loads(res.content[0].text)
    return d["result"] if isinstance(d, dict) and set(d) == {"result"} else d


async def run(policy: str, store: str) -> dict:
    env = {**os.environ, "MODELVETO_STORE": store, "DO_NOT_TRACK": "1",
           "MODELVETO_MANIFESTS": "data/manifests/demo-local-assistant.yaml",
           "MODELVETO_WORKSPACE": str(ROOT / "examples"),
           "MODELVETO_CERT_DIR": str(ROOT / ".tmp" / "mcp-demo-certs")}
    params = StdioServerParameters(command=sys.executable, args=["-m", "app.mcp"], env=env,
                                   cwd=str(ROOT / "backend"))
    out: dict = {}
    with open(os.devnull, "w") as devnull:  # noqa: ASYNC230
        async with stdio_client(params, errlog=devnull) as (r, w), ClientSession(r, w) as s:
            await s.initialize()
            app = {"application_id": "app:demo-local-assistant", "policy_id": policy}
            repo = _data(await s.call_tool("audit_repository", {
                "repository_path": str(ROOT / "examples" / "local-assistant"), "policy_id": policy}))
            print(f"1 audit_repository     {repo['verdict']:<8} manifest={repo['manifest_source']} "
                  f"references={len(repo['scan']['references'])} findings={len(repo['findings'])}")
            project = _data(await s.call_tool("audit_project", app))
            reason = next((x for x in project["slots"][0]["result"]["reasons"] if x["severity"] == "BLOCK"), {})
            print(f"2 audit_project        {project['verdict']:<8} {reason.get('code', '')} at "
                  f"{reason.get('subject_id', '')}")
            cands = _data(await s.call_tool("find_replacements", {**app, "slot": "chat"}))
            print("3 find_replacements    " + "; ".join(f"#{c['rank']} {c['verdict']} {c['revision_id']}"
                                                         for c in cands[:3]))
            best = cands[0]
            sim = _data(await s.call_tool("simulate_replacement", {**app, "slot": "chat",
                                                                    "candidate_revision_id": best["revision_id"]}))
            rb = sim["rollback"]
            print(f"4 simulate_replacement {sim['original']['verdict']} -> {sim['candidate']['verdict']}  "
                  f"restored={rb['restored']} before={rb['before_sha256'][:12]} after={rb['after_sha256'][:12]} "
                  f"during={rb['during_sha256'][:12]}")
            dec = next(x["result"]["decision_id"] for x in sim["candidate"]["slots"] if x["slot_id"] == sim["slot_id"])
            exp = _data(await s.call_tool("export_certificate", {"decision_id": dec}))
            print(f"5 export_certificate   {exp['verdict']:<8} {exp['bundle_path']}")
            ver = _data(await s.call_tool("verify_certificate", {"bundle_path": exp["bundle_path"]}))
            print(f"6 verify_certificate   {ver['status']:<8} recomputed={ver['recomputed_verdict']} "
                  f"modes={'+'.join(ver['modes'])}")
            out = {"policy": policy, "repository": repo["verdict"], "project": project["verdict"],
                   "best_candidate": best["revision_id"], "best_candidate_verdict": best["verdict"],
                   "simulation": [sim["original"]["verdict"], sim["candidate"]["verdict"]],
                   "rollback_restored": rb["restored"], "certificate": exp["bundle_path"],
                   "verification": ver["status"], "recomputed": ver["recomputed_verdict"]}
    return out


def main() -> None:  # pragma: no cover - demo driver
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--policy", default="policy:publisher-documented-origin@1")
    ap.add_argument("--store", default=str(ROOT / "data" / "modelveto.rl"))
    a = ap.parse_args()
    summary = asyncio.run(run(a.policy, a.store))
    print(json.dumps(summary, indent=2))
    sys.exit(0 if summary.get("verification") == "VERIFIED" and summary.get("rollback_restored") else 1)


if __name__ == "__main__":  # pragma: no cover
    main()
