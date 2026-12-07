import json

import httpx
import pytest

from app.contracts.models import EvidenceStatus
from app.ingestion.crawl import crawl, get_model
from app.ingestion.evidence_capture import capture_model, source_records
from app.ingestion.hub_client import Capture, HubClient, model_url, pinned_url

SHA = "1" * 40
REPO = "synthetic/child"
PARENT = "synthetic/parent"
SECOND = "synthetic/second"


def synthetic_model(repo, parents=None):
    """Synthetic Hub fixture with no real repositories or weights."""
    return {
        "id": repo, "sha": SHA, "private": False, "gated": False, "tags": ["license:mit"],
        "siblings": [{"rfilename": "README.md"}, {"rfilename": "LICENSE"}],
        "cardData": {"license": "mit", "base_model": parents} if parents else {"license": "mit"},
    }


def test_crawl_deduplicates_and_reports_cycles_and_depth(tmp_path):
    def reply(request):
        repo = request.url.path.removeprefix("/api/models/")
        parents = {
            REPO: [PARENT, SECOND, PARENT], PARENT: REPO, SECOND: "synthetic/frontier",
        }[repo]
        return httpx.Response(200, json=synthetic_model(repo, parents))

    transport = httpx.MockTransport(reply)
    with HubClient(tmp_path, transport=transport, min_interval=0) as client:
        models, gaps, cycles = crawl(client, [REPO], max_depth=1)
        assert client.requests == 3
    assert set(models) == {REPO, PARENT, SECOND}
    assert gaps == {"synthetic/frontier": "depth_limit"}
    assert cycles == [[REPO, PARENT, REPO]]
    with HubClient(tmp_path, offline=True, transport=transport) as client:
        model, status = get_model(client, REPO, SHA)
        assert status == "ok"
        assert model.source.url == model_url(REPO)
        assert client.requests == 0
        assert client.cache_hits == 1


def test_captures_pinned_card_and_explicit_missing_sources(tmp_path):
    card = b"---\nlicense: mit\nbase_model: synthetic/parent\n---\nSynthetic fixture.\n"
    seen = []

    def reply(request):
        seen.append(str(request.url))
        if str(request.url) == model_url(REPO):
            return httpx.Response(200, json=synthetic_model(REPO, PARENT))
        if str(request.url) == pinned_url(REPO, SHA, "README.md"):
            return httpx.Response(307, headers={
                "Location": f"/api/resolve-cache/models/{REPO}/{SHA}/README.md?etag=synthetic"
            })
        if request.url.path.endswith("README.md"):
            return httpx.Response(200, content=card)
        return httpx.Response(200, content=b"Synthetic license fixture\n")

    transport = httpx.MockTransport(reply)
    with HubClient(tmp_path, transport=transport, min_interval=0) as client:
        model, _ = get_model(client, REPO)
        evidence, statuses = capture_model(client, model)
        assert client.requests == 4
    assert all("/main/" not in url for url in seen)
    assert statuses == {"README.md": "ok", "config.json": "missing", "adapter_config.json": "missing", "LICENSE": "ok"}
    records = {row.field: row for row in evidence if row.source_kind != "hub_api"}
    assert records["cardData.base_model"].raw_value == PARENT
    assert records["cardData.base_model"].content_sha256
    assert records["adapter_config.base_model_name_or_path"].status == EvidenceStatus.MISSING
    assert records["adapter_config.base_model_name_or_path"].revision_sha == SHA
    assert records["license_file.text"].raw_value == "Synthetic license fixture\n"


@pytest.mark.parametrize("body", [
    b"---\nbase_model: [synthetic/parent\n---\n",
    b"---\nlicense: mit\nlicense: apache-2.0\n---\n",
    b"---\nlicense: !!python/object:example {}\n---\n",
    b"---\nmetadata: &ref [1, 2]\nlicense: *ref\n---\n",
])
def test_malformed_card_is_unparseable(tmp_path, body):
    transport = httpx.MockTransport(lambda _: httpx.Response(200, json=synthetic_model(REPO)))
    with HubClient(tmp_path, transport=transport, min_interval=0) as client:
        model, _ = get_model(client, REPO)
    capture = Capture(pinned_url(REPO, SHA, "README.md"), "2026-12-06T00:00:00+00:00", "ok", body)
    assert all(item.status == EvidenceStatus.UNPARSEABLE for item in source_records(model, capture, "README.md"))


def test_list_parent_values_and_utf8_truncation(tmp_path):
    transport = httpx.MockTransport(lambda _: httpx.Response(200, json=synthetic_model(REPO)))
    with HubClient(tmp_path, transport=transport, min_interval=0) as client:
        model, _ = get_model(client, REPO)
    body = f"---\nlicense_name: {'é' * 2500}\nbase_model: [{PARENT}, {SECOND}]\n---\n".encode()
    capture = Capture(pinned_url(REPO, SHA, "README.md"), "2026-12-06T00:00:00+00:00", "ok", body)
    records = {item.field: item for item in source_records(model, capture, "README.md")}
    assert json.loads(records["cardData.base_model"].raw_value) == [PARENT, SECOND]
    assert records["cardData.license_name"].raw_truncated
    assert records["cardData.license_name"].status == EvidenceStatus.TRUNCATED
    assert len(records["cardData.license_name"].raw_value.encode()) == 4096


@pytest.mark.parametrize(("body", "status", "value"), [
    (b"SPDX-License-Identifier: Apache-2.0 OR MIT\n", EvidenceStatus.OK, "Apache-2.0 OR MIT"),
    (b"SPDX-License-Identifier: Apache-2.0\nSPDX-License-Identifier: MIT\n", EvidenceStatus.UNPARSEABLE, None),
    (b"Apache License\n", EvidenceStatus.MISSING, None),
])
def test_license_spdx_is_extracted_only_from_explicit_evidence(tmp_path, body, status, value):
    transport = httpx.MockTransport(lambda _: httpx.Response(200, json=synthetic_model(REPO)))
    with HubClient(tmp_path, transport=transport, min_interval=0) as client:
        model, _ = get_model(client, REPO)
    capture = Capture(pinned_url(REPO, SHA, "LICENSE"), "2026-12-06T00:00:00+00:00", "ok", body)
    records = {item.field: item for item in source_records(model, capture, "LICENSE")}
    assert records["license_file.spdx_id"].status == status
    assert records["license_file.spdx_id"].raw_value == value


def test_rejects_offhost_metadata_redirect_and_disallowed_files(tmp_path):
    def reply(request):
        assert request.url.host == "huggingface.co"
        return httpx.Response(302, headers={"Location": "https://outside.example/README.md"})

    with HubClient(tmp_path, transport=httpx.MockTransport(reply), min_interval=0) as client:
        assert client.file(REPO, SHA, "README.md").status == "redirect_refused"
        with pytest.raises(ValueError, match="Only approved"):
            client.file(REPO, SHA, "model.safetensors")
        assert client.requests == 1


def test_stops_at_run_request_limit_across_redirects(tmp_path):
    def reply(_):
        return httpx.Response(307, headers={"Location": f"/api/resolve-cache/models/{REPO}/{SHA}/README.md"})

    with HubClient(tmp_path, transport=httpx.MockTransport(reply), min_interval=0, max_requests=1) as client:
        assert client.file(REPO, SHA, "README.md").status == "run_budget_exceeded"
        assert client.requests == 1


def test_rejects_pinned_http_response_reporting_wrong_commit(tmp_path):
    def reply(_):
        return httpx.Response(200, headers={"x-repo-commit": "2" * 40}, content=b"synthetic")

    with HubClient(tmp_path, transport=httpx.MockTransport(reply), min_interval=0) as client:
        result = client.file(REPO, SHA, "README.md")
        assert result.status == "revision_mismatch"
        assert client.transferred == 0


@pytest.mark.network
def test_public_hub_pinned_card(tmp_path):
    repo = "Qwen/Qwen2.5-0.5B-Instruct-GGUF"
    sha = "9217f5db79a29953eb74d5343926648285ec7e67"
    with HubClient(tmp_path) as client:
        model, status = get_model(client, repo, sha)
        assert status == "ok"
        assert model.sha == sha
        capture = client.file(repo, sha, "README.md")
        assert capture.status == "ok"
        evidence = {item.field: item for item in source_records(model, capture, "README.md")}
    assert evidence["cardData.license"].raw_value == "apache-2.0"
    assert evidence["cardData.base_model"].raw_value == "Qwen/Qwen2.5-0.5B-Instruct"
