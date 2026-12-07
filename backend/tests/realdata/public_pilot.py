"""Controlled real-evidence pilot over MCP stdio and a pinned card-only control."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters, stdio_client

from app.certificates.export import export_audit
from app.contracts.canonical import sha256_hex
from app.contracts.models import EvidenceStatus, SourceKind
from app.graph.store import GraphStore
from app.ingestion.hub_client import HubClient
from app.ingestion.public_corpus import PUBLIC_CORPUS, ROOT, read_public_dataset, rebuild
from app.policy.licenses import normalize_license
from app.policy.manifest import apply_manifest, parse_manifest
from app.policy.profile import load_policy

CASES = {
    "onellm": ("DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it-Q8_0-GGUF@a943905f9d0fe4bb21beaca5702b9e75cd9e16ba", "BLOCK"),
    "distill_llama": ("unsloth/DeepSeek-R1-Distill-Llama-8B-GGUF@615f8936e16dfde29dcc00be71145d4d5ce8ed53", "UNKNOWN"),
    "distill_qwen": ("unsloth/DeepSeek-R1-Distill-Qwen-1.5B-GGUF@3cb4d15544a2a5e07439592b9a0965b6445fbd34", "UNKNOWN"),
    "gemma": ("lemuralabs/Gemma-2B-Uncensored-GGUF@6fa789156dcfa02b12afa823dbce86c740a7558f", "BLOCK"),
    "internvl": ("OpenGVLab/InternVL2_5-1B@9d423ea1ae9f893897ee3f7493141073f5afcf22", "UNKNOWN"),
    "smollm2": ("bartowski/SmolLM2-135M-Instruct-GGUF@09816acd5d99df7be770d85ea30822623dab342c", "UNKNOWN"),
}
APP = "app:demo-local-assistant"
SLOT = "slot:demo-local-assistant/chat"


async def run_mcp(store: Path, certs: Path) -> dict:
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "app.mcp"], cwd=str(ROOT / "backend"),
        env={**os.environ, "DO_NOT_TRACK": "1", "MODELVETO_STORE": str(store), "MODELVETO_CERT_DIR": str(certs)},
    )
    calls = []
    # Pass an ordinary file handle for Windows stdio subprocess stderr.
    with (store.parent / "mcp-stderr.log").open("w", encoding="utf-8") as errlog:
        async with (
            asyncio.timeout(45),
            stdio_client(params, errlog=errlog) as (read, write),
            ClientSession(read, write) as session,
        ):
            return await _exercise(session, calls)


async def _exercise(session: ClientSession, calls: list[dict]) -> dict:
    await session.initialize()
    tools = sorted(tool.name for tool in (await session.list_tools()).tools)

    async def call(tool: str, args: dict):
        result = await session.call_tool(tool, args)
        if result.is_error:
            raise RuntimeError(f"{tool}: {result.content}")
        data = result.structured_content
        if data is None:
            texts = [json.loads(item.text) for item in result.content]
            data = texts if len(texts) != 1 else texts[0]
        calls.append({"tool": tool, "arguments": args, "result": data})

    for subject, _ in CASES.values():
        await call("audit_model", {"repo_id": "hf:" + subject})
    project = {"application_id": APP}
    await call("audit_project", project)
    await call("find_replacements", {**project, "slot": "chat", "limit": 10})
    await call("simulate_replacement", {
        **project, "slot": "chat", "candidate_revision_id": "hf:" + CASES["smollm2"][0],
    })
    await call("audit_project", project)
    await call("verify_certificate", {"bundle_path": "onellm"})
    return {"tools": tools, "calls": calls}


def write_scanner_inputs(cache: Path, destination: Path) -> None:
    """Copy only the exact pinned metadata files needed by the local scanner."""
    with HubClient(cache / "hub", offline=True) as client:
        for name, (subject, _) in CASES.items():
            repo, sha = subject.rsplit("@", 1)
            target = destination / name
            target.mkdir(parents=True)
            for path in ("README.md", "LICENSE", "LICENSE.txt", "config.json", "adapter_config.json"):
                captured = client.file(repo, sha, path)
                if captured.body is not None:
                    (target / path).write_bytes(captured.body)
                elif path == "README.md":
                    raise ValueError(f"Pinned card for {subject} is absent from the scanner cache")


def run(directory: Path, scanner_cache: Path | None = None) -> dict:
    directory = directory.resolve()
    directory.mkdir(parents=True)
    if scanner_cache is not None:
        write_scanner_inputs(scanner_cache, directory / "scanner-inputs")
    store_path = directory / "pilot.rl"
    certs = directory / "certs"
    rebuild(store_path)
    policy_path = ROOT / "data/policies/strict-permissive.yaml"
    policy = load_policy(policy_path)
    with GraphStore(store_path) as store:
        apply_manifest(store, parse_manifest((ROOT / "data/manifests/demo-local-assistant.yaml").read_bytes()))
        export_audit(store, policy, certs / "onellm", created_at="2026-12-06T00:00:00Z", slot_id=SLOT)
    card_labels = {
        row.subject_id: row.raw_value for row in read_public_dataset().evidence
        if row.source_kind == SourceKind.MODEL_CARD and row.field == "cardData.license"
        and row.status == EvidenceStatus.OK
    }
    mcp = asyncio.run(run_mcp(store_path, certs))
    rows = []
    for (case, (subject, expected)), audited in zip(
        CASES.items(), mcp["calls"][:len(CASES)], strict=True,
    ):
        card = card_labels.get("hf:" + subject)
        normalized = normalize_license(card, policy.license_normalization)
        baseline = "UNKNOWN" if not normalized.key else (
            "PASS" if normalized.key in {"apache-2.0", "mit", "bsd-3-clause"} else "BLOCK"
        )
        rows.append({
            "case": case, "subject": subject, "expected": expected, "card_label": card,
            "card_only": baseline, "mcp_audit": audited["result"]["verdict"],
        })
    pilot = {
        "corpus_sha256": sha256_hex(PUBLIC_CORPUS.read_bytes()),
        "policy_sha256": sha256_hex(policy_path.read_bytes()),
        "shared_case_control": rows, "mcp_workflow": mcp,
        "scope": "scripted_mcp_control; no independent model-agent trials",
    }
    (directory / "receipt.json").write_bytes((json.dumps(pilot, indent=2, sort_keys=True) + "\n").encode())
    return pilot


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", required=True, type=Path)
    parser.add_argument("--scanner-cache", type=Path, help="Optional pinned raw cache for scanner input copies")
    args = parser.parse_args()
    receipt = run(args.dir, args.scanner_cache)
    print(json.dumps(receipt["shared_case_control"], indent=2))
