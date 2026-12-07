"""MV-015 CLI exit codes (API_CONTRACT §3) on SYNTHETIC data. Expected: PASS 0, BLOCK 10, UNKNOWN 11,
not-verified 12, usage 2, invalid input 3, store unavailable 4; --json emits exactly one JSON document."""

from __future__ import annotations

import json

import pytest

from app.cli.__main__ import main
from app.fixtures.synthetic import rev_id


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    path = tmp_path_factory.mktemp("cli") / "demo.rl"
    assert main(["init-synthetic", "--store", str(path)]) == 0
    return str(path)


@pytest.mark.parametrize(("name", "code"), [
    ("helpful-chat-0.9b-GGUF", 10), ("open-chat-0.5b-GGUF", 0), ("mystery-base-0.4b", 11)])
def test_audit_exit_codes(store, name, code, capsys):
    assert main(["audit", rev_id(name), "--store", store, "--json"]) == code
    doc = json.loads(capsys.readouterr().out)  # exactly one JSON document
    assert doc["synthetic"] is True and doc["approved"] is (code == 0)


def test_project_suggest_simulate_export_verify(store, tmp_path, capsys):
    assert main(["audit-project", "app:synthetic-support-bot", "--store", store]) == 10
    assert "SYNTHETIC" in capsys.readouterr().out
    assert main(["suggest", "app:synthetic-support-bot", "--slot", "chat", "--store", store, "--limit", "3"]) == 0
    out = tmp_path / "sim-bundle"
    assert main(["simulate", "app:synthetic-support-bot", "--slot", "chat", "--candidate",
                 rev_id("open-chat-0.5b-GGUF"), "--store", store, "--export", str(out)]) == 0
    text = capsys.readouterr().out
    assert "BLOCK -> PASS" in text and "restored=True" in text
    assert main(["verify", str(out), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "VERIFIED"
    assert main(["export-cert", "--slot", "slot:synthetic-support-bot/chat", "--store", store,
                 "--out", str(tmp_path / "audit")]) == 0
    assert main(["audit-project", "app:synthetic-support-bot", "--store", store]) == 10  # simulation not persisted


def test_error_exit_codes(store, tmp_path):
    assert main(["verify", str(tmp_path / "nope")]) == 12
    assert main(["audit", "synthetic-org/x", "--store", store]) == 2  # unpinned
    assert main(["audit", rev_id("does-not-exist"), "--store", store]) == 3
    assert main(["audit", rev_id("open-chat-0.5b"), "--store", str(tmp_path / "missing.rl")]) == 4
    assert main(["audit", rev_id("open-chat-0.5b"), "--store", store, "--policy", "no-such-policy"]) == 3
    assert main(["bogus-command"]) == 2
