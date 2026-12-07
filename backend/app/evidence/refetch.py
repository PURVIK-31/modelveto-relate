"""Independent live re-validation of captured evidence (NETWORK; bounded; HF hosts only).

For each revision: re-fetch the pinned Hub API record and pinned README with this module's own HTTP + front-matter
parsing (not the ingestion parser), and compare (a) the commit SHA, (b) the README bytes' sha256 against the stored
evidence `content_sha256`, (c) license/base_model declarations against stored claims. Optionally re-read GGUF headers
live through the guarded Node bridge and compare `general.license` / base models. Each check is reported, never
silently fixed. This is the building block for certificate `--refetch` (P1).

  uv run python -m app.evidence.refetch --store ../.tmp/real/modelveto-real.rl --revision <hf:repo@sha> [--gguf]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from urllib.parse import urlsplit

import httpx
import yaml

from app.graph.store import GraphStore

__all__ = ["refetch_revision"]

_ALLOWED_HOSTS = re.compile(r"^(huggingface\.co|([a-z0-9-]+\.)*hf\.co|([a-z0-9-]+\.)*huggingface\.co)$")
_FRONT = re.compile(r"\A---[ \t]*\r?\n(.*?)^---[ \t]*\r?$", re.MULTILINE | re.DOTALL)
MAX_BYTES = 2_000_000
TIMEOUT = httpx.Timeout(20.0)


def _get(client: httpx.Client, url: str) -> tuple[int, bytes]:
    for _ in range(5):
        host = urlsplit(url).hostname or ""
        if urlsplit(url).scheme != "https" or not _ALLOWED_HOSTS.match(host):
            raise ValueError(f"refusing non-HF URL {url}")
        with client.stream("GET", url) as r:
            if r.status_code in (301, 302, 303, 307, 308):
                url = str(httpx.URL(url).join(r.headers["location"]))
                continue
            body = b""
            for chunk in r.iter_bytes():
                body += chunk
                if len(body) > MAX_BYTES:
                    raise ValueError("byte cap exceeded")
            return r.status_code, body
    raise ValueError("too many redirects")


def _as_list(v: object) -> list[str]:
    return sorted({x for x in (v if isinstance(v, list) else [v]) if isinstance(x, str)})


def refetch_revision(store: GraphStore, revision_id: str, *, gguf: bool = False) -> list[dict]:
    repo, sha = revision_id.removeprefix("hf:").split("@")
    stored = store.run(
        "MATCH (v:ModelRevision {id: $id})-[:HAS_EVIDENCE]->(e:SourceEvidence) RETURN properties(e) AS p",
        {"id": revision_id})
    claims = store.run(
        "MATCH (v:ModelRevision {id: $id})-[:HAS_CLAIM]->(c) RETURN labels(c) AS l, properties(c) AS p",
        {"id": revision_id})
    card_lic = sorted({c["p"]["value_raw"] for c in claims if "LicenseClaim" in c["l"]
                       and c["p"]["asserted_by"] == "model_card"})
    card_par = sorted({c["p"]["parent_repo_id"].casefold() for c in claims if "AncestryClaim" in c["l"]
                       and c["p"]["asserted_by"] == "model_card"})
    readme_ev = [e["p"] for e in stored if e["p"]["source_kind"] == "model_card" and e["p"].get("content_sha256")]
    checks: list[dict] = []

    def check(name: str, ok: bool, live: object, recorded: object) -> None:
        checks.append({"revision": revision_id, "check": name, "ok": bool(ok), "live": live, "recorded": recorded})

    with httpx.Client(timeout=TIMEOUT, follow_redirects=False, headers={"User-Agent": "modelveto-refetch/0.1"}) as c:
        status, body = _get(c, f"https://huggingface.co/api/models/{repo}/revision/{sha}")
        api = json.loads(body) if status == 200 else {}
        check("hub_api.sha", api.get("sha") == sha, api.get("sha"), sha)
        status, body = _get(c, f"https://huggingface.co/{repo}/resolve/{sha}/README.md")
        digest = hashlib.sha256(body).hexdigest() if status == 200 else None
        recorded = sorted({e["content_sha256"] for e in readme_ev})
        check("readme.sha256", digest is not None and recorded == [digest], digest, recorded)
        m = _FRONT.match(body.decode("utf-8-sig", "replace")) if status == 200 else None
        front = yaml.safe_load(m.group(1)) if m else {}
        front = front if isinstance(front, dict) else {}
        check("readme.license", _as_list(front.get("license")) == card_lic, _as_list(front.get("license")), card_lic)
        live_par = [p.casefold() for p in _as_list(front.get("base_model"))]
        check("readme.base_model", live_par == card_par, live_par, card_par)
        for e in sorted((e["p"] for e in stored if e["p"]["source_kind"] == "license_file"
                         and e["p"].get("content_sha256")), key=lambda p: p["url"]):
            st, b = _get(c, e["url"])
            check(f"license_file.sha256:{e['url'].rsplit('/', 1)[-1]}",
                  st == 200 and hashlib.sha256(b).hexdigest() == e["content_sha256"],
                  hashlib.sha256(b).hexdigest() if st == 200 else f"HTTP {st}", e["content_sha256"])
    if gguf:
        from app.ingestion.gguf_bridge import read_gguf_header

        for a in store.run("MATCH (:ModelRevision {id: $id})-[:HAS_ARTIFACT]->(a:Artifact) RETURN a.id AS id, "
                           "a.path AS path", {"id": revision_id}):
            rec = {r["field"]: r.get("raw_value") for r in (x["p"] for x in store.run(
                "MATCH (:Artifact {id: $id})-[:HAS_EVIDENCE]->(e) RETURN properties(e) AS p", {"id": a["id"]}))}
            live = read_gguf_header(f"https://huggingface.co/{repo}/resolve/{sha}/{a['path']}")
            check("gguf.status", live.status.value == "ok", live.status.value, "ok")
            check("gguf.general.license", live.general.get("general.license") == rec.get("general.license"),
                  live.general.get("general.license"), rec.get("general.license"))
            lb = sorted(b.repo_url or "" for b in live.base_models)
            rb = sorted(v for k, v in rec.items() if k.endswith(".repo_url") and v)
            check("gguf.base_models", lb == rb, lb, rb)
    return checks


def main() -> None:  # pragma: no cover - network
    ap = argparse.ArgumentParser()
    ap.add_argument("--store", required=True)
    ap.add_argument("--revision", action="append", required=True)
    ap.add_argument("--gguf", action="store_true")
    a = ap.parse_args()
    out = []
    with GraphStore(a.store, read_only=True) as s:
        for rid in a.revision:
            out += refetch_revision(s, rid, gguf=a.gguf)
    for ch in out:
        print(("OK  " if ch["ok"] else "DIFF") + f" {ch['revision'].removeprefix('hf:')[:70]:<70} {ch['check']:<34} "
              f"live={json.dumps(ch['live'])[:70]} recorded={json.dumps(ch['recorded'])[:70]}")
    print(json.dumps({"checks": len(out), "ok": sum(c["ok"] for c in out)}))


if __name__ == "__main__":  # pragma: no cover
    main()
