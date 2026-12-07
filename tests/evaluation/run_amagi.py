"""Measure amagi-weights 0.1.0 on a loopback projection of the frozen pinned card observations."""

import argparse
import hashlib
import json
import os
import re
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

VERSION = "0.1.0"


def run(pack_path, cases_path):
    pack = json.loads(pack_path.read_bytes())["source"]
    shared = json.loads(cases_path.read_bytes())["shared_baselines"]
    names = [row["target"].removeprefix("hf:").rsplit("@", 1)[0] for row in shared]
    docs = {
        row["id"]: {"id": row["repo_id"], "sha": row["revision_sha"], "cardData": {}, "tags": [], "siblings": []}
        for row in pack["revisions"]
    }
    parents = {"base_model", "base_model_relation", "license", "license_name", "license_link"}
    for row in pack["evidence"]:
        if row["source_kind"] != "model_card" or row["status"] != "ok" or row["subject_id"] not in docs:
            continue
        key = row["field"].removeprefix("cardData.")
        if key not in parents:
            continue
        raw = row["raw_value"]
        if key == "base_model" and raw.startswith("["):
            raw = json.loads(raw)
        docs[row["subject_id"]]["cardData"][key] = raw
    pinned = {doc["id"].casefold(): doc for doc in docs.values()}
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            match = re.fullmatch(r"/api/models/([^/]+/[^/?#]+)", self.path)
            doc = pinned.get(match.group(1).casefold()) if match else None
            requests.append({"route": self.path, "status": 200 if doc else 404, "sha": doc["sha"] if doc else None})
            if doc is None:
                self.send_error(404)
                return
            body = json.dumps(doc).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args):
            return

    env = {k: v for k, v in os.environ.items() if k.upper() not in {"HF_TOKEN", "HUGGING_FACE_HUB_TOKEN"}}
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        env["HF_ENDPOINT"] = f"http://127.0.0.1:{server.server_port}"
        env["NO_PROXY"] = "127.0.0.1,localhost"
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            done = subprocess.run(
                ["uvx", "--offline", "--from", f"amagi-weights=={VERSION}", "amagi-weights", "--depth", "12",
                 "--json", *names],
                env=env, capture_output=True, encoding="utf-8", timeout=60, check=False,
            )
        finally:
            server.shutdown()
            worker.join()
    scanner = json.loads(done.stdout)
    rows = []
    for repo, expected, result in zip(names, shared, scanner["results"], strict=True):
        valid = [n for n in result["lineage"] if n["error"] is None and not n["skipped"]]
        seen = {n["ref"] for n in valid}
        declared = {x.removeprefix("hf:").rsplit("@", 1)[0] for x in expected["card_ancestry_closure"]}
        rows.append({
            "repo": repo, "revision_sha": pinned[repo.casefold()]["sha"], "card_closure": sorted(declared),
            "scanner_closure": sorted(seen), "closure_equal": seen == declared,
            "target_label": valid[0]["label"] if valid else None,
            "commercial": result["commercial"], "cleared": result["cleared"], "notes": result["notes"],
        })
    return {
        "scanner": f"amagi-weights=={VERSION}", "depth": 12, "exit": done.returncode,
        "pack_sha256": hashlib.sha256(pack_path.read_bytes()).hexdigest(), "requests": requests, "cases": rows,
        "scope": "frozen card-metadata projection; no GGUF artifacts, publisher claims or license documents",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pack", type=Path, required=True)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.write_text(json.dumps(run(args.pack, args.cases), indent=2), encoding="utf-8")
