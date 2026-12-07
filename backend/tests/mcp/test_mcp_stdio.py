"""MV-014 with a REAL MCP client over stdio (mcp 2.3.0) against a SYNTHETIC tmp store.
Expected: the seven tools (D-004 five + export_certificate + audit_repository); audit_model on the laundered
synthetic GGUF → BLOCK with a 2-hop path; simulate_replacement → BLOCK→PASS with rollback restored; unknown repo →
tool error (not a verdict). Workflow audit_project → find_replacements → simulate_replacement → export_certificate →
verify_certificate → BLOCK, PASS candidate ranked first, BLOCK→PASS, VERIFIED. audit_repository outside the workspace
→ tool error. The REST API and the MCP server serve the SAME store file concurrently (private working copies)."""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters, stdio_client

from app.fixtures.synthetic import build_synthetic_dataset, rev_id
from app.graph.store import GraphStore
from app.graph.writer import GraphWriter

BACKEND = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    p = tmp_path_factory.mktemp("mcp") / "s.rl"
    with GraphStore(p) as s:
        GraphWriter(s).load_dataset(build_synthetic_dataset())
    return p


async def _session(store: Path, fn, **extra_env):
    env = {**os.environ, "MODELVETO_STORE": str(store), "MODELVETO_CERT_DIR": str(store.parent / "certs"),
           "DO_NOT_TRACK": "1", **extra_env}
    params = StdioServerParameters(command=sys.executable, args=["-m", "app.mcp"], env=env, cwd=str(BACKEND))
    devnull = open(os.devnull, "w")  # noqa: ASYNC230,SIM115 - opening /dev/null does not block
    try:
        async with stdio_client(params, errlog=devnull) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            return await fn(session)
    finally:
        devnull.close()


def _data(result):
    assert not result.is_error, result.content
    return result.structured_content if result.structured_content is not None else json.loads(result.content[0].text)


def test_stdio_tools_end_to_end(store):
    async def flow(s):
        tools = sorted(t.name for t in (await s.list_tools()).tools)
        audit = _data(await s.call_tool("audit_model", {"repo_id": rev_id("helpful-chat-0.9b-GGUF")}))
        sim = _data(await s.call_tool("simulate_replacement", {
            "application_id": "app:synthetic-support-bot", "slot": "chat",
            "candidate_revision_id": rev_id("open-chat-0.5b-GGUF")}))
        bad = await s.call_tool("audit_model", {"repo_id": "synthetic-org/does-not-exist"})
        return tools, audit, sim, bad

    tools, audit, sim, bad = asyncio.run(_session(store, flow))
    assert tools == ["audit_model", "audit_project", "audit_repository", "export_certificate", "find_replacements",
                     "simulate_replacement", "verify_certificate"]
    assert audit["verdict"] == "BLOCK" and audit["approved"] is False and audit["synthetic"] is True
    block = next(r for r in audit["reasons"] if r["code"] == "LICENSE_NOT_ALLOWED")
    assert len(block["path"]) == 3
    assert (sim["original"]["verdict"], sim["candidate"]["verdict"]) == ("BLOCK", "PASS")
    assert sim["rollback"]["restored"] is True
    assert bad.is_error


def test_mcp_firewall_workflow_and_repository_confinement(store, tmp_path):
    proj = tmp_path / "proj"
    proj.mkdir()
    (proj / "app.py").write_text("import os\nAutoModel.from_pretrained(os.environ['MODEL'])\n", encoding="utf-8")
    outside = tmp_path.parent / "not-in-workspace"

    async def flow(s):
        app = {"application_id": "app:synthetic-support-bot"}
        project = _data(await s.call_tool("audit_project", app))
        cands = _data(await s.call_tool("find_replacements", {**app, "slot": "chat"}))
        best = (cands["result"] if isinstance(cands, dict) else cands)[0]
        sim = _data(await s.call_tool("simulate_replacement", {**app, "slot": "chat",
                                                               "candidate_revision_id": best["revision_id"]}))
        cand_slot = next(x for x in sim["candidate"]["slots"] if x["slot_id"] == sim["slot_id"])
        exported = _data(await s.call_tool("export_certificate", {"decision_id": cand_slot["result"]["decision_id"]}))
        verified = _data(await s.call_tool("verify_certificate", {"bundle_path": exported["bundle_path"]}))
        repo_ok = _data(await s.call_tool("audit_repository", {"repository_path": str(proj)}))
        repo_bad = await s.call_tool("audit_repository", {"repository_path": str(outside)})
        return project, best, sim, exported, verified, repo_ok, repo_bad

    project, best, sim, exported, verified, repo_ok, repo_bad = asyncio.run(
        _session(store, flow, MODELVETO_WORKSPACE=str(tmp_path)))
    assert (project["verdict"], project["approved"]) == ("BLOCK", False)
    assert (best["rank"], best["verdict"]) == (1, "PASS")
    assert (sim["original"]["verdict"], sim["candidate"]["verdict"], sim["rollback"]["restored"]) == (
        "BLOCK", "PASS", True)
    assert exported["verdict"] == "PASS" and not Path(exported["bundle_path"]).is_absolute()
    assert (verified["status"], verified["recomputed_verdict"]) == ("VERIFIED", "PASS")
    assert verified["modes"] == ["integrity", "recomputation"]
    assert (repo_ok["verdict"], [f["issue"] for f in repo_ok["findings"]]) == ("UNKNOWN", ["dynamic_reference"])
    assert repo_bad.is_error


def test_rest_api_and_mcp_share_one_store_concurrently(store):
    from fastapi.testclient import TestClient

    from app.api.main import create_app

    async def flow(s):
        with TestClient(create_app(str(store), str(store.parent / "certs2"))) as c:  # API holds its own copy
            api = c.post("/api/audit/model", json={"repo_id": rev_id("helpful-chat-0.9b-GGUF")}).json()
            health = c.get("/api/health").json()
            mcp = _data(await s.call_tool("audit_model", {"repo_id": rev_id("helpful-chat-0.9b-GGUF")}))
        return api, health, mcp

    api, health, mcp = asyncio.run(_session(store, flow))
    assert health["working_copy"] is True
    assert api["verdict"] == mcp["verdict"] == "BLOCK" and api["decision_id"] == mcp["decision_id"]
