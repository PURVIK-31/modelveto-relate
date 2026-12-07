import subprocess

import pytest

from app.contracts.models import EvidenceStatus, GgufStatus
from app.ingestion.gguf_bridge import gguf_evidence, read_gguf_header

PIN = "9217f5db79a29953eb74d5343926648285ec7e67"
URL = (
    f"https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/{PIN}/"
    "qwen2.5-0.5b-instruct-q2_k.gguf"
)


def test_returns_structured_refusal_for_unpinned_source():
    result = read_gguf_header(URL.replace(PIN, "main"))
    assert result.status == GgufStatus.REDIRECT_REFUSED
    assert result.requests == 0


def test_rejects_malformed_subprocess_result(monkeypatch):
    def run(args, **options):
        assert args[0] == "node"
        assert args[2:4] == ["--url", URL]
        assert options["shell"] is False
        return subprocess.CompletedProcess(args, 0, b'{}\n{}', b'')

    monkeypatch.setattr(subprocess, "run", run)
    assert read_gguf_header(URL).status == GgufStatus.PARSE_ERROR


def test_missing_node_is_unavailable(monkeypatch):
    def run(*args, **kwargs):
        raise FileNotFoundError

    monkeypatch.setattr(subprocess, "run", run)
    result = read_gguf_header(URL)
    assert result.status == GgufStatus.HTTP_ERROR and "Node.js was not found" in result.error
    assert gguf_evidence(result)[0].status == EvidenceStatus.UNAVAILABLE


def test_reader_process_failure_is_unavailable(monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: subprocess.CompletedProcess(
        args, 1, b"", b"node error"
    ))
    assert read_gguf_header(URL).status == GgufStatus.HTTP_ERROR


@pytest.mark.network
def test_pinned_qwen_header_and_evidence():
    result = read_gguf_header(URL)
    assert result.status == GgufStatus.OK, result
    assert result.kv_count == 26
    assert result.general["general.architecture"] == "qwen2"
    assert result.bytes_transferred == 8_000_000
    assert result.requests >= 4
    evidence = {item.field: item for item in gguf_evidence(result)}
    assert evidence["general.license"].status == EvidenceStatus.MISSING
    assert evidence["general.base_model.count"].status == EvidenceStatus.MISSING
    assert evidence["general.architecture"].raw_value == "qwen2"
    assert evidence["general.architecture"].revision_sha == PIN
