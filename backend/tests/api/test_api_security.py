"""Public-deployment hardening of the REST API (MV-019 follow-up). SYNTHETIC tmp store.

Expected (written before running):
- request body over 256 KiB (declared or streamed) → 413 payload_too_large envelope
- public mode: /api/health shows only the store file name; export returns a bundle path relative to the cert dir
- preload manifests outside <repo>/data/manifests → refused at startup
- verify with a path outside the certificate directory (absolute or ../) → 422 invalid_input; likewise an empty
  path, the directory itself, or a name that is not an existing bundle directory (identical on Windows and Linux)
- working copy: simulate (rolled back) + audits leave the SOURCE store file byte-identical; the source is never
  locked by the service (a second process can open it while the API runs)
- no endpoint accepts Cypher; unknown JSON fields are rejected (extra=forbid)
"""

from __future__ import annotations

import hashlib
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from app.api.main import create_app, preload_manifests
from app.fixtures.synthetic import build_synthetic_dataset, rev_id
from app.graph.store import GraphStore
from app.graph.writer import GraphWriter


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    p = tmp_path_factory.mktemp("sec") / "s.rl"
    with GraphStore(p) as s:
        GraphWriter(s).load_dataset(build_synthetic_dataset())
    return p


def test_body_cap(store):
    with TestClient(create_app(str(store), str(store.parent / "c"))) as c:
        big = {"repo_id": "x", "slot_requirements": {"pad": "a" * 300_000}}
        r = c.post("/api/audit/model", json=big)
        assert r.status_code == 413 and r.json()["error"]["code"] == "payload_too_large"
        r = c.post("/api/audit/model", content=b"{" + b" " * 300_000 + b"}",
                   headers={"content-type": "application/json", "content-length": "abc"})
        assert r.status_code == 413


def test_public_mode_hides_local_paths(store):
    certs = store.parent / "pub-certs"
    with TestClient(create_app(str(store), str(certs), public=True, cors_origins=["https://ui.example"])) as c:
        h = c.get("/api/health").json()
        assert (h["store"], h["public_mode"]) == ("s.rl", True)
        audit = c.post("/api/audit/model", json={"repo_id": rev_id("helpful-chat-0.9b-GGUF")}).json()
        exp = c.post("/api/certificates/export", json={"decision_id": audit["decision_id"]}).json()
        assert not exp["bundle_path"].startswith(("/", "\\")) and ":" not in exp["bundle_path"]
        v = c.post("/api/certificates/verify", json={"bundle_path": exp["bundle_path"]}).json()
        assert v["status"] == "VERIFIED"


@pytest.mark.parametrize("bad", ["../outside", "/etc", "C:/Windows", "", ".", "no-such-bundle"])
def test_verify_is_confined_to_certificate_directory(store, bad):
    with TestClient(create_app(str(store), str(store.parent / "c"))) as c:
        r = c.post("/api/certificates/verify", json={"bundle_path": bad})
        assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_input"


def test_preload_manifests_confined(tmp_path):
    outside = tmp_path / "m.yaml"
    outside.write_text("application: {}", encoding="utf-8")
    with pytest.raises(RuntimeError):
        preload_manifests(str(outside))
    with pytest.raises(RuntimeError):
        preload_manifests("data/manifests/../policies/strict-permissive.yaml")
    assert preload_manifests("data/manifests/demo-local-assistant.yaml")


def test_unknown_fields_rejected_and_no_cypher_surface(store):
    with TestClient(create_app(str(store), str(store.parent / "c"))) as c:
        r = c.post("/api/audit/model", json={"repo_id": "x", "cypher": "MATCH (n) DETACH DELETE n"})
        assert r.status_code == 422
        assert not any("cypher" in p or "query" in p for p in c.get("/openapi.json").json()["paths"])


def test_working_copy_leaves_source_untouched_and_unlocked(store):
    before = hashlib.sha256(store.read_bytes()).hexdigest()
    with TestClient(create_app(str(store), str(store.parent / "c"))) as c:
        sim = c.post("/api/replacements/simulate", json={
            "application_id": "app:synthetic-support-bot", "slot": "chat",
            "candidate_revision_id": rev_id("open-chat-0.5b-GGUF")}).json()
        assert sim["rollback"]["restored"] is True
        probe = subprocess.run([sys.executable, "-c", (
            "import sys; from app.graph.store import GraphStore; s = GraphStore(sys.argv[1], read_only=True); "
            "print(s.single('MATCH (v:ModelRevision) RETURN count(v) AS n')['n']); s.close()"), str(store)],
            check=False, capture_output=True, text=True, timeout=60)
        assert probe.stdout.strip() == "14", probe.stderr[-300:]
    assert hashlib.sha256(store.read_bytes()).hexdigest() == before
