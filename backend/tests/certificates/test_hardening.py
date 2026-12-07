"""Certificate hardening (MV-013 follow-up, Codex EVIDENCE_REVIEW.md). SYNTHETIC bundle; forger re-seals hashes.

Expected statuses (written before running):
- claim payload modified, id kept (e.g. `recognized` flipped)            → TAMPERED "payload differs"
- claim value modified, stale id                                         → TAMPERED "id does not match its payload"
- evidence substituted (new canonical record + re-pointed, re-id'd claim) → TAMPERED (claim not canonical derivation)
- ancestry branch omitted (claim dropped, evidence kept)                 → INCOMPLETE_CLOSURE
- foundation claim omitted (evidence kept)                               → INCOMPLETE_CLOSURE
- stored verdict wrong (re-sealed)                                       → VERDICT_MISMATCH
- parent resolved to a revision of another repository                    → TAMPERED "different repository"
- sources entry disagrees with its evidence record                       → TAMPERED
- evidence subject/URL/revision inconsistent                             → TAMPERED (identifier check)
- unsupported format / engine versions                                   → INVALID_VERSION
- malformed containers                                                   → MALFORMED
- aggregate byte cap exceeded                                            → TAMPERED
- modes reported: integrity + recomputation (offline); refetch only when requested
- refetch (fake fetcher): same bytes → matched; changed bytes → mismatched (TAMPERED); fetch error → unavailable
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import pytest

from app.certificates import verify as verify_mod
from app.certificates.export import export_audit
from app.certificates.refetch import refetch_records
from app.certificates.verify import _check_identifiers, verify_bundle
from app.contracts.ids import license_claim_id, new_evidence_record
from app.contracts.models import EvidenceRecord
from app.evidence.fetch import FetchError
from app.fixtures.synthetic import build_synthetic_dataset
from app.graph.store import GraphStore
from app.graph.writer import GraphWriter
from app.policy.profile import load_policy
from tests.certificates.test_certificates import _dump, _load, rehash

CHAT = "slot:synthetic-support-bot/chat"


@pytest.fixture(scope="module")
def sealed(tmp_path_factory):
    d = tmp_path_factory.mktemp("hard")
    with GraphStore(d / "s.rl") as s:
        GraphWriter(s).load_dataset(build_synthetic_dataset())
        export_audit(s, load_policy("policy:strict-permissive@1"), d / "b", created_at="2026-12-06T12:00:00Z",
                     slot_id=CHAT)
    return d / "b"


@pytest.fixture
def b(sealed, tmp_path):
    dst = tmp_path / "b"
    shutil.copytree(sealed, dst)
    return dst


def edit_input(b: Path, fn) -> None:
    g = _load(b / "graph.json")
    fn(g["evaluations"][0]["input"])
    _dump(b / "graph.json", g)
    rehash(b)


def status(b: Path):
    r = verify_bundle(b)
    return r.status.value, r.problems


def test_untouched_bundle_reports_offline_modes(sealed):
    r = verify_bundle(sealed)
    assert (r.status.value, r.modes, r.refetch) == ("VERIFIED", ["integrity", "recomputation"], None)


def test_claim_payload_modified_with_same_id_is_tampered(b):
    def flip(inp):
        inp["license_claims"][0]["recognized"] = not inp["license_claims"][0]["recognized"]
    edit_input(b, flip)
    st, problems = status(b)
    assert st == "TAMPERED" and any("payload differs" in p for p in problems)


def test_claim_value_modified_with_stale_id_is_tampered(b):
    def change(inp):
        inp["license_claims"][0]["value_raw"] = "apache-2.0-forged"
    edit_input(b, change)
    st, problems = status(b)
    assert st == "TAMPERED" and any("id does not match its payload" in p for p in problems)


def test_substituted_evidence_with_reissued_claim_is_tampered(b):
    g = _load(b / "graph.json")
    inp = g["evaluations"][0]["input"]
    victim = next(c for c in inp["license_claims"] if c["value_raw"] not in ("apache-2.0", "mit"))
    old = victim["evidence_ids"][0]
    rec = _load(b / "evidence" / f"{old[3:]}.json")
    rec.pop("id")
    rec["raw_value"] = "apache-2.0"  # substituted evidence now says permissive …
    new = new_evidence_record(**rec)
    (b / "evidence" / f"{old[3:]}.json").unlink()
    _dump(b / "evidence" / f"{new.id[3:]}.json", new.model_dump(mode="json", exclude_none=True))
    cert = _load(b / "cert.json")
    for s in cert["sources"]:
        if s["evidence_id"] == old:
            s["evidence_id"] = new.id
    _dump(b / "cert.json", cert)
    victim["evidence_ids"] = [new.id]  # … and the forger re-points the claim but keeps its restrictive value
    victim["id"] = license_claim_id(victim["subject_id"], victim["asserted_by"], victim["value_raw"], [new.id])
    _dump(b / "graph.json", g)
    rehash(b)
    st, problems = status(b)
    assert st == "TAMPERED" and any("not derivable" in p or "payload differs" in p for p in problems)


def test_omitted_ancestry_branch_is_incomplete_closure(b):
    edit_input(b, lambda inp: inp["ancestry_claims"].pop())
    assert status(b)[0] == "INCOMPLETE_CLOSURE"


def test_omitted_foundation_claim_is_incomplete_closure(b):
    def drop(inp):
        assert inp["foundation_claims"], "fixture must contain a foundation claim"
        inp["foundation_claims"].clear()
    edit_input(b, drop)
    st, problems = status(b)
    assert st == "INCOMPLETE_CLOSURE" and any("foundation claim" in p for p in problems)


def test_incorrect_stored_verdict_is_mismatch(b):
    g = _load(b / "graph.json")
    g["evaluations"][0]["result"]["verdict"] = "PASS"
    _dump(b / "graph.json", g)
    cert = _load(b / "cert.json")
    cert["decision"]["verdict"] = "PASS"
    _dump(b / "cert.json", cert)
    rehash(b)
    assert status(b)[0] == "VERDICT_MISMATCH"


def test_parent_resolved_to_another_repository_is_tampered(b):
    def swap(inp):
        target = inp["target_revision_id"]
        c = next(c for c in inp["ancestry_claims"] if c["child_id"] == target)
        c["parent_revision_id"] = target  # a revision that exists, but of a different repository
    edit_input(b, swap)
    st, problems = status(b)
    assert st == "TAMPERED" and any("different repository" in p for p in problems)


def test_source_entry_disagreeing_with_evidence_is_tampered(b):
    cert = _load(b / "cert.json")
    cert["sources"][0]["url"] = "https://huggingface.co/someone-else/model/resolve/main/README.md"
    _dump(b / "cert.json", cert)
    rehash(b)
    st, problems = status(b)
    assert st == "TAMPERED" and any("disagrees with its evidence" in p for p in problems)


def _rec(**kw) -> EvidenceRecord:
    base = {"source_kind": "model_card", "url": f"https://huggingface.co/o/m/resolve/{'a' * 40}/README.md",
                "revision_sha": "a" * 40, "subject_id": f"hf:o/m@{'a' * 40}", "field": "cardData.license",
                "raw_value": "mit", "retrieved_at": "t", "parser": "p", "parser_version": "1", "status": "ok"}
    return new_evidence_record(**(base | kw))


@pytest.mark.parametrize("kw,ok", [
    ({}, True),
    ({"source_kind": "hub_api", "url": "https://huggingface.co/api/models/o/m"}, True),
    ({"source_kind": "hub_api", "url": f"https://huggingface.co/api/models/o/m/revision/{'a' * 40}"}, True),
    ({"url": f"https://huggingface.co/x/y/resolve/{'a' * 40}/README.md"}, False),  # other repository
    ({"url": f"https://huggingface.co/o/m/resolve/{'b' * 40}/README.md"}, False),  # other commit
    ({"revision_sha": "b" * 40}, False),                                            # revision ≠ subject
    ({"url": f"https://evil.example/o/m/resolve/{'a' * 40}/README.md"}, False),     # non-HF host
    ({"source_kind": "hub_api", "url": "https://huggingface.co/api/models/x/y"}, False),
    ({"source_kind": "gguf_header", "subject_id": f"art:o/m@{'a' * 40}/m.gguf",
      "url": f"https://huggingface.co/o/m/resolve/{'a' * 40}/other.gguf"}, False),  # other artifact file
    ({"source_kind": "publisher_documentation", "url": "https://blog.example/post", "field": "foundation_root"},
     False),
    ({"subject_id": "hf:o/m"}, False),                                              # unpinned subject
])
def test_source_identifier_consistency(kw, ok):
    problems: list = []
    _check_identifiers([_rec(**kw)], problems)
    assert (not problems) is ok, problems


@pytest.mark.parametrize("field,value", [("format", "mv-cert/2.0"), ("format", "other/0.1"),
                                         ("engine", {"version": "0.2.0"}), ("engine", {"version": "1.0.0"}),
                                         ("engine", {})])
def test_unsupported_versions_are_invalid_version(b, field, value):
    cert = _load(b / "cert.json")
    cert[field] = value
    _dump(b / "cert.json", cert)
    rehash(b)
    assert status(b)[0] == "INVALID_VERSION"


@pytest.mark.parametrize("mutate", [
    lambda c: c.__setitem__("sources", "not-a-list"),
    lambda c: c.pop("decision"),
    lambda c: c["decision"].__setitem__("approved", "yes"),
    lambda c: c.__setitem__("policy", ["policy:strict-permissive@1"]),
])
def test_malformed_manifest_containers(b, mutate):
    cert = _load(b / "cert.json")
    mutate(cert)
    _dump(b / "cert.json", cert)
    st, problems = status(b)
    assert st == "MALFORMED" and any("cert.json is malformed" in p for p in problems)


def test_malformed_graph_container(b):
    _dump(b / "graph.json", {"format": "x", "evaluations": {"role": "target"}})
    rehash(b)
    assert status(b)[0] == "MALFORMED"


def test_cert_json_not_an_object(b):
    (b / "cert.json").write_text("[1, 2]", encoding="utf-8")
    assert status(b)[0] == "MALFORMED"


def test_aggregate_byte_cap(b, monkeypatch):
    monkeypatch.setattr(verify_mod, "MAX_BUNDLE_BYTES", 20_000)
    st, problems = status(b)
    assert st == "TAMPERED" and any("aggregate size cap" in p for p in problems)


# ------------------------------------------------------------------ refetch with a fake fetcher (no network)
README = b"---\nlicense: mit\n---\nhello\n"


def test_refetch_matches_mismatches_and_unavailable():
    sha = hashlib.sha256(README).hexdigest()
    good = _rec(content_sha256=sha)
    hub = _rec(source_kind="hub_api", url="https://huggingface.co/api/models/o/m", content_sha256="0" * 64)
    summary, problems = refetch_records(
        [good, hub],
        fetcher=lambda url: (200, README) if url.endswith("README.md") else
        (200, json.dumps({"sha": "a" * 40, "cardData": {"license": "mit"}}).encode()))
    assert (summary.get("matched"), summary.get("mismatched"), problems) == (2, None, [])
    summary, problems = refetch_records([good], fetcher=lambda url: (200, README + b"tampered"))
    assert summary["mismatched"] == 1 and problems

    def down(url):
        raise FetchError("offline")
    summary, problems = refetch_records([good], fetcher=down)
    assert (summary.get("unavailable"), problems) == (1, [])
