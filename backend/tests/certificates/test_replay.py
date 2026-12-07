"""Native Relate replay of bundles (SYNTHETIC data). Expected: untouched audit and simulation bundles reproduce
every check; a tampered bundle is refused before anything is written."""

from __future__ import annotations

import shutil

import pytest

from app.certificates.export import export_audit, export_simulation
from app.certificates.replay import ReplayError, replay_bundle
from app.fixtures.synthetic import build_synthetic_dataset, rev_id
from app.graph.store import GraphStore
from app.graph.writer import GraphWriter
from app.policy.profile import load_policy
from app.simulation.replace import simulate_replacement

POLICY = load_policy("policy:strict-permissive@1")
CHAT = "slot:synthetic-support-bot/chat"


@pytest.fixture(scope="module")
def bundles(tmp_path_factory):
    d = tmp_path_factory.mktemp("replay")
    with GraphStore(d / "s.rl") as s:
        GraphWriter(s).load_dataset(build_synthetic_dataset())
        export_audit(s, POLICY, d / "audit", created_at="2026-12-06T00:00:00Z", slot_id=CHAT)
        sim = simulate_replacement(s, "app:synthetic-support-bot", CHAT, rev_id("open-chat-0.5b-GGUF"), POLICY)
        export_simulation(s, POLICY, d / "sim", sim, created_at="2026-12-06T00:00:00Z")
    return d


@pytest.mark.parametrize("name", ["audit", "sim"])
def test_bundle_replays_natively(bundles, tmp_path, name):
    rep = replay_bundle(bundles / name, tmp_path / "replay.rl")
    assert rep["ok"], [c for c in rep["checks"] if not c["ok"]]
    assert rep["corpus"] == "synthetic"
    assert len(rep["checks"]) == (5 if name == "audit" else 8)


def test_tampered_bundle_is_not_replayed(bundles, tmp_path):
    b = tmp_path / "b"
    shutil.copytree(bundles / "audit", b)
    f = min((b / "evidence").iterdir())
    f.write_bytes(f.read_bytes().replace(b'"ok"', b'"missing"'))
    with pytest.raises(ReplayError, match="refusing"):
        replay_bundle(b, tmp_path / "x.rl")
    assert not (tmp_path / "x.rl").exists()
