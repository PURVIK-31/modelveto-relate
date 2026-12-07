"""MV-024 narrow Python scanner + repository audit. SYNTHETIC store; scanned code is never executed.

Expected (written before running):
- literal `from_pretrained("org/name")` → literal; single module constants → constant (revision pinned if 40-hex)
- reassigned name, function parameter, f-string, os.environ[...], call result → dynamic (reason recorded)
- "./models/x" → local_path; "gpt2" (no org) → invalid; revision "main" → not a pin (revision None, detail)
- pipeline(task) with no model → no reference; pipeline(model="org/name") → literal
- unparseable file → one `invalid` <parse> reference; .venv / symlinks / oversized files skipped
- a file that would write a marker if executed leaves no marker
Repository audit (strict policy, synthetic store):
- generated manifest, pinned PASS model only → PASS (exit approved)
- same + a dynamic reference → UNKNOWN, finding dynamic_reference
- modelveto.yaml declares the BLOCK model; code also loads the PASS model → BLOCK, finding undeclared_in_manifest
- code pins a different commit than modelveto.yaml → UNKNOWN finding revision_differs_from_manifest
- reference to a repository with no captured evidence → UNKNOWN finding not_ingested
- no supported reference → PASS with an explicit "does not prove absence" note
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from app.cli.__main__ import main as cli
from app.fixtures.synthetic import build_synthetic_dataset, rev_id
from app.graph.store import GraphStore
from app.graph.writer import GraphWriter
from app.policy.profile import load_policy
from app.scanner import python_refs
from app.scanner.audit import audit_repository
from app.scanner.python_refs import scan_repository, scan_source

GOOD = rev_id("open-chat-0.5b-GGUF").removeprefix("hf:")
BAD = rev_id("helpful-chat-0.9b-GGUF").removeprefix("hf:")
GOOD_REPO, GOOD_SHA = GOOD.split("@")
BAD_REPO, BAD_SHA = BAD.split("@")
STRICT = load_policy("policy:strict-permissive@1")


def refs(src: str):
    return [(r.call, r.status, r.repo_id, r.revision) for r in scan_source(src, "m.py")]


def test_literal_and_constant_references():
    src = f'''
from transformers import AutoModelForCausalLM
REPO = "{GOOD_REPO}"
REV: str = "{GOOD_SHA}"
a = AutoModelForCausalLM.from_pretrained("org/name")
b = AutoModelForCausalLM.from_pretrained(REPO, revision=REV)
c = AutoModelForCausalLM.from_pretrained(pretrained_model_name_or_path="org/other", revision="main")
'''
    assert refs(src) == [("AutoModelForCausalLM.from_pretrained", "literal", "org/name", None),
                         ("AutoModelForCausalLM.from_pretrained", "constant", GOOD_REPO, GOOD_SHA),
                         ("AutoModelForCausalLM.from_pretrained", "literal", "org/other", None)]
    assert "branch/tag" in scan_source(src, "m.py")[2].detail


@pytest.mark.parametrize("expr,reason", [
    ("NAME", "not a single module-level string constant"),  # reassigned below
    ("name_param", "not a single module-level string constant"),
    ('f"org/{x}"', "f-string"),
    ('os.environ["MODEL"]', "subscript"),
    ('os.getenv("MODEL")', "getenv()"),
    ('"org/" + x', "string expression"),
])
def test_dynamic_references_are_reported_with_reason(expr, reason):
    src = f'''
import os
NAME = "org/a"
NAME = "org/b"
def load(name_param, x=1):
    return AutoModel.from_pretrained({expr})
'''
    (r,) = scan_source(src, "m.py")
    assert (r.status, r.repo_id) == ("dynamic", None) and reason in r.detail


def test_local_invalid_pipeline_and_hub_calls():
    src = '''
from transformers import pipeline
from huggingface_hub import hf_hub_download, snapshot_download
pipeline("text-generation")
pipeline("text-generation", model="org/pipe")
AutoModel.from_pretrained("./models/x")
AutoModel.from_pretrained("gpt2")
hf_hub_download(repo_id="org/gguf", filename="m.Q4.gguf", revision="''' + "a" * 40 + '''")
snapshot_download(repo_id="org/snap")
'''
    assert refs(src) == [("pipeline", "literal", "org/pipe", None),
                         ("AutoModel.from_pretrained", "local_path", None, None),
                         ("AutoModel.from_pretrained", "invalid", None, None),
                         ("hf_hub_download", "literal", "org/gguf", "a" * 40),
                         ("snapshot_download", "literal", "org/snap", None)]


def test_unparseable_file_is_reported():
    (r,) = scan_source("def broken(:\n", "bad.py")
    assert (r.status, r.call) == ("invalid", "<parse>")


def test_walk_bounds_and_code_is_never_executed(tmp_path, monkeypatch):
    marker = tmp_path / "EXECUTED"
    (tmp_path / "evil.py").write_text(
        f"open({str(marker)!r}, 'w').write('x')\nAutoModel.from_pretrained('org/evil')\n", encoding="utf-8")
    (tmp_path / ".venv").mkdir()
    (tmp_path / ".venv" / "lib.py").write_text("AutoModel.from_pretrained('org/vendored')\n", encoding="utf-8")
    (tmp_path / "big.py").write_text("x = 1\n" * 200, encoding="utf-8")
    monkeypatch.setattr(python_refs, "MAX_FILE_BYTES", 600)
    res = scan_repository(tmp_path)
    assert [r.repo_id for r in res.references] == ["org/evil"]
    assert (res.files_scanned, res.files_skipped) == (1, 1)
    assert not marker.exists()


# ------------------------------------------------------------------ repository audit
@pytest.fixture(scope="module")
def store_path(tmp_path_factory):
    p = tmp_path_factory.mktemp("scan") / "s.rl"
    with GraphStore(p) as s:
        GraphWriter(s).load_dataset(build_synthetic_dataset())
    return p


def repo(tmp_path: Path, code: str, manifest: str | None = None) -> Path:
    d = tmp_path / "proj"
    d.mkdir()
    (d / "app.py").write_text(code, encoding="utf-8")
    if manifest:
        (d / "modelveto.yaml").write_text(manifest, encoding="utf-8")
    return d


def run(store_path, d):
    with GraphStore(store_path) as s:
        return audit_repository(s, STRICT, d)


PINNED_GOOD = f'hf_hub_download(repo_id="{GOOD_REPO}", filename="x.gguf", revision="{GOOD_SHA}")\n'


def test_generated_manifest_pass(store_path, tmp_path):
    res = run(store_path, repo(tmp_path, PINNED_GOOD))
    assert (res.verdict.value, res.approved, res.manifest_source, res.findings) == ("PASS", True,
                                                                                    "generated_from_scan", [])
    assert cli(["audit-repo", str(tmp_path / "proj"), "--store", str(store_path)]) == 0


def test_dynamic_reference_makes_unknown(store_path, tmp_path):
    res = run(store_path, repo(tmp_path, PINNED_GOOD + "import os\nAutoModel.from_pretrained(os.environ['M'])\n"))
    assert (res.verdict.value, res.approved) == ("UNKNOWN", False)
    assert [f.issue for f in res.findings] == ["dynamic_reference"]
    assert cli(["audit-repo", str(tmp_path / "proj"), "--store", str(store_path)]) == 11


def _manifest(sha: str) -> str:
    return f"""application: {{id: app:proj, name: proj, synthetic: true}}
slots:
  - name: chat
    model: {{repo_id: {BAD_REPO}, revision: '{sha}'}}
"""


def test_repository_manifest_governs_and_undeclared_reference_is_finding(store_path, tmp_path):
    code = f'hf_hub_download(repo_id="{BAD_REPO}", filename="x", revision="{BAD_SHA}")\n' + PINNED_GOOD
    res = run(store_path, repo(tmp_path, code, _manifest(BAD_SHA)))
    assert (res.verdict.value, res.manifest_source) == ("BLOCK", "repository_manifest")
    assert [f.issue for f in res.findings] == ["undeclared_in_manifest"]
    assert cli(["audit-repo", str(tmp_path / "proj"), "--store", str(store_path)]) == 10


def test_code_pinning_another_commit_than_manifest(store_path, tmp_path):
    code = f'hf_hub_download(repo_id="{BAD_REPO}", filename="x", revision="{"0" * 40}")\n'
    res = run(store_path, repo(tmp_path, code, _manifest(BAD_SHA)))
    assert "revision_differs_from_manifest" in [f.issue for f in res.findings]
    assert res.verdict.value == "BLOCK"  # the manifest's own model is still a violation


def test_not_ingested_reference(store_path, tmp_path):
    res = run(store_path, repo(tmp_path, 'AutoModel.from_pretrained("nobody/never-captured")\n'))
    assert (res.verdict.value, [f.issue for f in res.findings], res.project) == ("UNKNOWN", ["not_ingested"], None)


def test_no_reference_is_pass_with_absence_note(store_path, tmp_path):
    res = run(store_path, repo(tmp_path, "print('hello')\n"))
    assert res.verdict.value == "PASS" and any("does not prove absence" in n for n in res.notes)


def test_symlinked_manifest_is_ignored(store_path, tmp_path):
    if not hasattr(os, "symlink"):
        pytest.skip("no symlinks")
    d = repo(tmp_path, PINNED_GOOD)
    target = tmp_path / "elsewhere.yaml"
    target.write_text(_manifest(BAD_SHA), encoding="utf-8")
    try:
        (d / "modelveto.yaml").symlink_to(target)
    except OSError:
        pytest.skip("symlink creation not permitted")
    assert run(store_path, d).manifest_source == "generated_from_scan"
