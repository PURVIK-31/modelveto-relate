"""Select a targeted public Hub corpus and follow declared repository parents."""

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from .hub_client import REPO_ID, SHA, Capture, HubClient


def declared_parents(value: object) -> list[str]:
    entries = value if isinstance(value, list) else [value]
    return list(dict.fromkeys(item for item in entries if isinstance(item, str) and REPO_ID.fullmatch(item)))


@dataclass(frozen=True)
class Model:
    repo: str
    sha: str
    tags: list[str]
    card: dict
    siblings: list[str]
    gated: bool | str
    pipeline_tag: str | None
    source: Capture


def get_model(client: HubClient, repo: str, sha: str | None = None) -> tuple[Model | None, str]:
    source = client.model(repo, sha)
    if client.offline and sha and source.status == "cache_miss":
        # Earlier caches may only have the head lookup. Verify its embedded SHA below.
        source = client.model(repo)
    if source.status != "ok":
        return None, source.status
    try:
        data = source.json()
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        return None, "invalid_model_json"
    if not isinstance(data, dict):
        return None, "invalid_model_json"
    revision = data.get("sha")
    if not isinstance(revision, str) or not SHA.fullmatch(revision) or sha and revision != sha:
        return None, "revision_unavailable"
    if data.get("private") is not False:
        return None, "private_or_unknown_visibility"
    returned_repo = data.get("id")
    if not isinstance(returned_repo, str) or returned_repo.casefold() != repo.casefold():
        return None, "repository_mismatch"
    client.remember_revision(repo, revision, source)
    tags = data.get("tags")
    card = data.get("cardData")
    siblings = data.get("siblings")
    gated = data.get("gated", "unknown")
    return Model(
        returned_repo, revision, [tag for tag in tags if isinstance(tag, str)] if isinstance(tags, list) else [],
        card if isinstance(card, dict) else {},
        [
            entry["rfilename"] for entry in siblings
            if isinstance(entry, dict) and isinstance(entry.get("rfilename"), str)
        ] if isinstance(siblings, list) else [],
        gated if isinstance(gated, bool | str) else "unknown",
        data["pipeline_tag"] if isinstance(data.get("pipeline_tag"), str) else None,
        source,
    ), "ok"


def discover(client: HubClient, plan: dict) -> tuple[list[str], list[dict]]:
    ids = dict.fromkeys(plan["explicit"])
    selection = []
    for stratum in plan["strata"]:
        capture = client.discovery(sort="downloads", direction=-1, **stratum["query"])
        try:
            entries = capture.json()
        except (UnicodeError, json.JSONDecodeError, RecursionError):
            entries = None
        repositories = [
            item["id"] for item in entries
            if isinstance(item, dict) and isinstance(item.get("id"), str) and REPO_ID.fullmatch(item["id"])
        ] if isinstance(entries, list) else []
        selection.append({
            "label": stratum["label"], "url": capture.url, "status": capture.status,
            "retrieved_at": capture.retrieved_at, "repos": repositories,
        })
        ids.update(dict.fromkeys(repositories))
    return list(ids), selection


def crawl(
    client: HubClient, seeds: list[str], *, max_models: int = 200, max_depth: int = 4,
    pins: dict[str, str] | None = None,
) -> tuple[dict[str, Model], dict[str, str], list[list[str]]]:
    if not 1 <= max_models <= 1000 or not 0 <= max_depth <= 12:
        raise ValueError("Corpus size or parent traversal depth is outside the supported bounds")
    frontier = {repo.casefold(): repo for repo in seeds}
    models: dict[str, Model] = {}
    gaps: dict[str, str] = {}
    seen: set[str] = set()
    pins = {repo.casefold(): sha for repo, sha in (pins or {}).items()}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for _ in range(max_depth + 1):
            available = max_models - len(seen)
            batch = list(frontier.items())[:available]
            for key, _repo in batch:
                seen.add(key)
            next_frontier = dict(list(frontier.items())[available:])
            futures = [pool.submit(get_model, client, repo, pins.get(key)) for key, repo in batch]
            for (key, repo), future in zip(batch, futures, strict=True):
                model, status = future.result()
                if model is None:
                    gaps[repo] = status
                    continue
                models[key] = model
                for parent in declared_parents(model.card.get("base_model")):
                    if parent.casefold() not in seen:
                        next_frontier.setdefault(parent.casefold(), parent)
            frontier = next_frontier
            if not frontier or len(seen) >= max_models:
                break
    gaps.update({repo: "model_limit" if len(seen) >= max_models else "depth_limit" for repo in frontier.values()})
    return models, gaps, find_cycles(models)


def find_cycles(models: dict[str, Model]) -> list[list[str]]:
    active = {}
    finished = set()
    path = []
    cycles = []

    def walk(repo: str):
        if repo in active:
            cycles.append([models[key].repo for key in path[active[repo]:] + [repo]])
        if repo in active or repo in finished or repo not in models:
            return
        active[repo] = len(path)
        path.append(repo)
        for parent in declared_parents(models[repo].card.get("base_model")):
            walk(parent.casefold())
        path.pop()
        del active[repo]
        finished.add(repo)

    for repo in models:
        walk(repo)
    return cycles
