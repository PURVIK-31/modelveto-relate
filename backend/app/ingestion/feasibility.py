"""Run and replay a bounded feasibility snapshot without the graph or policy engine."""

import argparse
import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

from app.contracts.models import GgufHeaderResult, GgufStatus

from .crawl import crawl, declared_parents, discover
from .evidence_capture import capture_model
from .gguf_bridge import gguf_evidence, read_gguf_header
from .hub_client import HubClient, pinned_url
from .records import utc_now

ROOT = Path(__file__).resolve().parents[3]


def artifact_path(files: list[str]) -> str | None:
    candidates = [
        path for path in files if "/" not in path and path.lower().endswith(".gguf")
        and not path.lower().startswith("mmproj")
        and not re.search(r"-\d{5}-of-\d{5}\.gguf$", path, re.IGNORECASE)
    ]
    if not candidates:
        return None
    return min(candidates, key=lambda path: (
        not path.lower().endswith("q4_k_m.gguf"), not path.lower().endswith("q4_0.gguf"), path.casefold(),
    ))


def inspect_artifact(model, path: str, cache: Path, offline: bool):
    url = pinned_url(model.repo, model.sha, path)
    destination = cache / (hashlib.sha256(url.encode()).hexdigest() + ".json")
    if destination.exists():
        saved = json.loads(destination.read_bytes())
        result = GgufHeaderResult.model_validate(saved["result"])
        if result.url == url:
            return saved, gguf_evidence(result, retrieved_at=saved["retrieved_at"]), True
    if offline:
        return {"result": {"url": url, "status": "cache_miss"}}, [], False
    result = read_gguf_header(url)
    captured = {"retrieved_at": utc_now(), "result": result.model_dump(mode="json", by_alias=True)}
    if result.status == GgufStatus.OK:
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(json.dumps(captured), encoding="utf-8")
    return captured, gguf_evidence(result, retrieved_at=captured["retrieved_at"]), False


def dump(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=True, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def run(plan, *, cache, offline, replay=None, max_models=200, seed_models=()):
    started = utc_now()
    with HubClient(cache / "hub", offline=offline) as client:
        if replay:
            pins = {entry["id"]: entry["sha"] for entry in replay["models"]}
            seeds = list(pins)
            selection = replay["discovery"]
            requested = {entry["id"]: entry.get("path") for entry in replay["artifacts"]}
        else:
            pins = plan["pins"]
            seeds, selection = discover(client, plan)
            seeds = list(dict.fromkeys((*seed_models, *seeds)))
            requested = {repo: plan["artifacts"].get(repo) for repo in plan["gguf"]}
        models, gaps, cycles = crawl(client, seeds, pins=pins, max_models=max_models, max_depth=0 if replay else 4)
        print(f"Hub metadata retrieved for {len(models)} models. Capturing pinned sources.", flush=True)
        artifacts = []
        evidence = []
        with ThreadPoolExecutor(max_workers=4) as pool, ThreadPoolExecutor(max_workers=1) as gguf_pool:
            pending = {}
            for repo, path in requested.items():
                model = models.get(repo.casefold())
                path = path or (artifact_path(model.siblings) if model else None)
                if model and path and path in model.siblings:
                    pending[repo] = path, gguf_pool.submit(inspect_artifact, model, path, cache / "gguf", offline)
                else:
                    artifacts.append({"id": repo, "path": path, "status": "metadata_or_artifact_missing"})
            rows = []
            for model, (records, statuses) in zip(
                models.values(), pool.map(lambda model: capture_model(client, model), models.values()), strict=True,
            ):
                evidence.extend(records)
                rows.append({
                    "id": model.repo, "sha": model.sha, "gated": model.gated, "hub_url": model.source.url,
                    "pipeline_tag": model.pipeline_tag,
                    "retrieved_at": model.source.retrieved_at,
                    "hub_claims": {key: model.card[key] for key in ("license", "base_model", "base_model_relation")
                                   if isinstance(model.card.get(key), str | list)},
                    "hub_parents": declared_parents(model.card.get("base_model")),
                    "hub_tags": [tag for tag in model.tags if tag.startswith(("license:", "base_model:"))],
                    "files": statuses,
                    "sources": {
                        item.url: {
                            "bytes_read": item.bytes_read, "sha256": item.content_sha256,
                            "retrieved_at": item.retrieved_at,
                        }
                        for item in records if item.source_kind != "hub_api"
                    },
                    "pinned_claims": {
                        item.field.removeprefix("cardData.").removeprefix("adapter_config."): item.raw_value
                        for item in records
                        if item.raw_value is not None and item.source_kind in {"model_card", "adapter_config"}
                    },
                    "evidence_status": {
                        item.field.removeprefix("cardData.").removeprefix("adapter_config."): item.status
                        for item in records if item.source_kind in {"model_card", "adapter_config"}
                    },
                })
            for repo, (path, future) in pending.items():
                captured, records, cached = future.result()
                evidence.extend(records)
                artifacts.append({"id": repo, "path": path, "cache_hit": cached, **captured})
        live_artifacts = [item["result"] for item in artifacts if "result" in item and not item["cache_hit"]]
        summary = {
            "sample": "real", "started": started, "finished": utc_now(), "seeds": seeds, "discovery": selection,
            "models": rows, "gaps": gaps, "cycles": cycles, "artifacts": artifacts,
            "metrics": {
                "hub_requests": client.requests, "hub_body_bytes": client.transferred, "hub_cache_hits": client.cache_hits,
                "gguf_requests": sum(item.get("requests", 0) for item in live_artifacts),
                "gguf_body_bytes": sum(item.get("bytes_transferred", 0) for item in live_artifacts),
            },
        }
    return summary, [item.model_dump(mode="json") for item in evidence]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=Path, default=ROOT / "data/fixtures/seeds/feasibility.yaml")
    parser.add_argument("--output", type=Path, default=ROOT / "data/cache/feasibility.json")
    parser.add_argument("--evidence-output", type=Path, help="Write canonical evidence records to this path")
    parser.add_argument("--cache", type=Path, default=ROOT / "data/cache/feasibility")
    parser.add_argument("--replay", type=Path, help="Use the listed exact revisions and artifact paths")
    parser.add_argument("--seed-snapshot", type=Path, help="Prepend repository IDs from an existing snapshot")
    parser.add_argument("--repo", action="append", help="Limit replay to selected IDs (repeatable)")
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--max-models", type=int, default=200)
    args = parser.parse_args()
    plan = yaml.safe_load(args.seeds.read_bytes())
    replay = json.loads(args.replay.read_bytes()) if args.replay else None
    if args.repo:
        if not replay:
            parser.error("--repo requires --replay")
        selected = {repo.casefold() for repo in args.repo}
        if selected - {model["id"].casefold() for model in replay["models"]}:
            parser.error("requested repository is absent from the replay manifest")
        replay = replay | {
            "models": [item for item in replay["models"] if item["id"].casefold() in selected],
            "artifacts": [item for item in replay["artifacts"] if item["id"].casefold() in selected],
        }
    seed_models = [item["id"] for item in json.loads(args.seed_snapshot.read_bytes())["models"]] if (
        args.seed_snapshot
    ) else []
    report, evidence = run(
        plan, offline=args.offline, replay=replay, cache=args.cache, max_models=args.max_models,
        seed_models=seed_models,
    )
    dump(args.output, report)
    dump(args.evidence_output or args.cache / "records.json", evidence)
    print(json.dumps(report["metrics"]), flush=True)


if __name__ == "__main__":
    main()
