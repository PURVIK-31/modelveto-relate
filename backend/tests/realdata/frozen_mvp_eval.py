"""Execute the frozen MVP's 37 prelabels and controlled metadata baselines."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import yaml

from app.certificates.export import export_audit
from app.certificates.replay import ReplayError, replay_bundle
from app.certificates.verify import verify_bundle
from app.contracts.ids import new_evidence_record
from app.evidence.fields import parse_base_models
from app.evidence.reconcile import ReconcileContext, derive
from app.fixtures.synthetic import build_synthetic_dataset, rev_id
from app.graph.records import ParentResolution
from app.graph.snapshot import logical_snapshot
from app.graph.store import GraphStore
from app.graph.writer import GraphWriter
from app.ingestion import gguf_bridge
from app.ingestion.public_corpus import PUBLIC_CORPUS, ROOT, read_public_dataset
from app.policy.engine import evaluate
from app.policy.licenses import normalize_license
from app.policy.profile import load_policy
from app.policy.service import audit_project, audit_revision
from app.simulation.replace import simulate_replacement
from app.version import ENGINE_VERSION
from tests.policy.builder import B, slot
from tests.policy.test_engine_cases import policy as synthetic_policy

TAG_SHA = "4e0fd1fa725f575055a5aa65e61652d206eb2ec8"
POLICY = load_policy("policy:strict-permissive@1")
PUBLISHER = load_policy("policy:publisher-documented-origin@1")
CREATED = "2026-12-06T00:00:00Z"
APP = "app:synthetic-support-bot"
SLOT = "slot:synthetic-support-bot/chat"
LABEL_DIR = ROOT / "tests/evaluation/cases"
HISTORIC = ROOT / "data/evidence/feasibility-targeted-2026-12-06.json"
LICENSE_ALLOW = {"apache-2.0", "mit", "bsd-3-clause"}
MARKED = {
    ("DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it-Q8_0-GGUF", "DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it"),
    ("DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it-Q8_0-GGUF", "meta-llama/Llama-3.2-1B-Instruct"),
    ("DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it", "meta-llama/Llama-3.2-1B-Instruct"),
}


def reduce_store(dataset, repos: set[str], path: Path):
    revisions = {r.id: r.repo_id for r in dataset.revisions if r.repo_id in repos}
    artifacts = {a.id: a.revision_id for a in dataset.artifacts if a.revision_id in revisions}
    evidence = [e for e in dataset.evidence if e.subject_id in revisions or e.subject_id in artifacts]
    c = ReconcileContext(
        revisions=revisions, artifacts=artifacts,
        resolved={repo.casefold(): rid for rid, repo in revisions.items()},
        canonical_repo={r.repo_id.casefold(): r.repo_id for r in dataset.repositories},
    )
    claims = derive(evidence, c)
    with GraphStore(path) as store:
        GraphWriter(store).load_dataset(dataset.model_copy(update={
            "revisions": [r for r in dataset.revisions if r.id in revisions],
            "artifacts": [a for a in dataset.artifacts if a.id in artifacts], "evidence": evidence,
            "license_claims": claims.license_claims, "ancestry_claims": claims.ancestry_claims,
            "gaps": claims.gaps, "parent_resolutions": [
                ParentResolution(claim_id=r.claim_id, parent_revision_id=r.parent_revision_id)
                for r in claims.resolutions
            ],
        }))


def summary(result):
    return {"verdict": result.verdict.value, "approved": result.approved,
            "reasons": sorted({r.code.value for r in result.reasons}),
            "closure": sorted(n.id.removeprefix("hf:") for n in result.lineage.nodes if n.label == "ModelRevision")}


def meets(observed, verdict, reasons=()):
    return observed["verdict"] == verdict and observed["approved"] == (verdict == "PASS") and (
        set(reasons) <= set(observed["reasons"])
    )


def real_cases(labels, dataset, directory):
    repos = {r.repo_id for r in dataset.revisions}
    historic = {r["id"] for r in json.loads(HISTORIC.read_bytes())["models"]}
    native, scoped = directory / "public.rl", directory / "historic.rl"
    reduce_store(dataset, repos, native)
    reduce_store(dataset, historic, scoped)
    ids = {r.repo_id: r.id for r in dataset.revisions}
    out = {}
    with GraphStore(native, read_only=True) as public, GraphStore(scoped, read_only=True) as old:
        for key, label in labels.items():
            if not key.startswith("real-"):
                continue
            target = old if key in {"real-internvl-merge", "real-unsloth-distill-qwen-two-allowed-labels",
                                    "real-unsloth-distill-llama-conflict"} else public
            req = None
            if key == "real-smollm2-no-accepted-attestation":
                req = slot(task="text-generation", allowed_architectures=["llama"], allowed_formats=["gguf"],
                           max_params=1_000_000_000)
            observed = summary(audit(target, "hf:" + label["subject"], POLICY, req))
            ok = meets(observed, label["expected_verdict"], label["required_reasons"])
            if "required_closure" in label:
                ok &= set(label["required_closure"]) == set(observed["closure"])
            ok &= set(label.get("required_closure_subset", [])) <= set(observed["closure"])
            out[key] = (ok, observed)

        def report(key, result, verdict, reasons, predicate=lambda _: True):
            obs = summary(result)
            out[key] = (meets(obs, verdict, reasons) and predicate(obs), obs)

        target = next(i for i in ids if i.endswith("1B-it-Q8_0-GGUF"))
        doey = audit(public, ids[target], POLICY)
        edges = {(e.source.split("@")[0].removeprefix("hf:"), e.target.split("@")[0].removeprefix("hf:"))
                 for e in doey.lineage.edges if e.props.get("violation_path")}
        report("public-doey-ancestry-multiroute", doey, "BLOCK", ["LICENSE_NOT_ALLOWED"], lambda _: MARKED <= edges)
        out["public-doey-ancestry-multiroute"][1]["marked_edges"] = sorted(edges)
        gemma = audit(public, ids["lemuralabs/Gemma-2B-Uncensored-GGUF"], POLICY)
        report("public-gemma-two-hop-block", gemma, "BLOCK", ["LICENSE_NOT_ALLOWED"],
               lambda o: {ids[r].removeprefix("hf:") for r in ("google/gemma-2-2b-it", "google/gemma-2-2b")}
               <= set(o["closure"]))
        intern = audit(public, ids["OpenGVLab/InternVL2_5-1B"], POLICY)
        report("public-internvl-merged-and-resolved", intern, "UNKNOWN", ["UNDECLARED_ROOT"],
               lambda o: "UNRESOLVED_PARENT" not in o["reasons"] and len(o["closure"]) == 5)
        qwen_repo = "Qwen/Qwen2.5-0.5B-Instruct-GGUF"
        qwen = audit(public, ids[qwen_repo], POLICY)
        header = {r.field: r.status.value for r in dataset.evidence
                  if r.source_kind.value == "gguf_header" and r.subject_id.startswith("art:" + qwen_repo + "@")}
        report("public-qwen-header-absent-claims", qwen, "UNKNOWN", ["UNDECLARED_ROOT"],
               lambda o: len(o["closure"]) == 3 and header.get("general.license") == "missing"
               and header.get("general.base_model.count") == "missing"
               and "CONTRADICTORY_LICENSE_EVIDENCE" not in o["reasons"])
        demo_slot = slot(task="text-generation", max_params=2_000_000_000, allowed_formats=["gguf"])
        report("public-coder-all-parents-but-no-root-attestation",
               audit(public, ids["Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF"], POLICY, demo_slot),
               "UNKNOWN", ["UNDECLARED_ROOT"], lambda o: "UNRESOLVED_PARENT" not in o["reasons"])
        report("public-smol-360-card-task-gap",
               audit(public, ids["HuggingFaceTB/SmolLM2-360M-Instruct-GGUF"], POLICY, demo_slot),
               "UNKNOWN", ["UNDECLARED_ROOT", "MISSING_SLOT_METADATA"])
        report("public-smol-135-no-generic-root-promotion",
               audit(public, ids["HuggingFaceTB/SmolLM2-135M"], POLICY), "UNKNOWN", ["UNDECLARED_ROOT"])
    dossier = json.loads((ROOT / "data/evidence/smollm2-publisher-origin.json").read_bytes())
    root = next(r for r in dossier["roots"] if r["repo_id"].endswith("360M"))
    out["public-smol-360-from-scratch-unresolved"] = (
        root["pretraining_tokens_reported"] == 4_000_000_000_000
        and root["checkpoint_initialization"].startswith("unspecified"),
        {"method": "publisher evidence dossier review", "card_sha256": root["sha256"],
         "paper_sha256": dossier["paper"]["sha256"], "initialization": root["checkpoint_initialization"]},
    )
    return out


def audit(store, revision, selected_policy, req=None):
    if req is None:
        return audit_revision(store, revision, selected_policy)
    from app.graph.queries import load_evaluation_input

    limits = selected_policy.traversal_rule
    return evaluate(load_evaluation_input(store, revision, max_depth=limits.max_depth,
                                          max_nodes=limits.max_nodes, slot=req), selected_policy)


def synthetic_cases(labels):
    out = {}
    builders = {
        "restrictive-second-parent": B().rev("t", "apache-2.0").rev("a", "apache-2.0", root="org_attestation")
        .rev("b", "llama3.2", root="org_attestation").parent("t", "a", "merge").parent("t", "b", "merge"),
        "missing-parent-declaration": B().rev("t", "apache-2.0"),
        "inaccessible-parent": B().rev("t", "apache-2.0").parent("t", "p", resolved=False, fetch_status="gated"),
        "unresolved-pin": B().rev("t", "apache-2.0").parent("t", "p", resolved=False, basis="pinned_by_source"),
        "unsupported-license-prevents-pass": B().rev("t", "apache-2.0", "MIT OR Example", root="org_attestation"),
    }
    for name in ("eligible", "over-budget", "missing-artifact-count"):
        count = {"eligible": 300_000_000, "over-budget": 1_100_000_000, "missing-artifact-count": None}[name]
        key = "synthetic-" + (name if count is None else "candidate-" + name)
        b = B().rev("t", "apache-2.0", root="org_attestation", pipeline_tag="text-generation",
                    architecture="llama", param_count=count, param_count_source="gguf_header" if count else None)
        art = b.artifact("t", "sample.gguf")
        req = slot(task="text-generation", max_params=1_000_000_000, allowed_formats=["gguf"],
                   allowed_architectures=["llama"], artifact_id=art)
        observed = summary(evaluate(b.build("t", req), POLICY))
        out[key] = (meets(observed, labels[key]["expected_verdict"], labels[key]["required_reasons"]), observed)
    for name, b in builders.items():
        key = "synthetic-" + name
        observed = summary(evaluate(b.build("t"), POLICY))
        out[key] = (meets(observed, labels[key]["expected_verdict"], labels[key]["required_reasons"]), observed)

    for name, raw, norm, verdict in [
        ("exact-legacy-alias", " Apache License, Version 2.0 ", "recognized", "PASS"),
        ("confusable", "MІT", "unrecognized", "UNKNOWN"),
        ("long-value", "MIT" + "x" * 260, "unrecognized", "UNKNOWN"),
        ("spdx-with", "Apache-2.0 WITH example-exception", "unsupported_expression", "UNKNOWN"),
    ]:
        cls = normalize_license(raw)
        observed = summary(evaluate(B().rev("t", raw, root="org_attestation").build("t"), POLICY))
        observed.update(raw=raw, normalization=cls.status, canonical=cls.key)
        out["synthetic-normalization-" + name] = (cls.status == norm and meets(observed, verdict), observed)

    cycle = B().rev("t", "mit").rev("p", "mit").parent("t", "p").parent("p", "t")
    cap = (B().rev("t", "mit").rev("p1", "mit", root="org_attestation")
           .rev("p2", "mit", root="org_attestation").rev("p3", "mit", root="org_attestation")
           .parent("t", "p1", "merge").parent("t", "p2", "merge").parent("t", "p3", "merge"))
    contested = (B().rev("t", "mit").rev("m", "mit", root="org_attestation")
                 .rev("p", "llama3.2", root="org_attestation").parent("t", "m").parent("m", "p"))
    for name, b, p, expected, reasons in [
        ("closure-cycle", cycle, POLICY, "UNKNOWN", ["CYCLE_DETECTED"]),
        ("closure-node-cap", cap, synthetic_policy(max_nodes=2), "UNKNOWN", ["TRAVERSAL_LIMIT"]),
        ("contested-only-path", contested, POLICY, "UNKNOWN", ["CONTRADICTORY_ANCESTRY_EVIDENCE"]),
        ("deny-rule-precedes-contradiction", B().rev("t", "mit", "llama3.2", root="org_attestation"),
         synthetic_policy(deny="[llama3.2]"), "BLOCK", ["DENIED_LICENSE"]),
        ("root-does-not-launder-license", B().rev("t", "llama3.2", root="org_attestation"), POLICY,
         "BLOCK", ["LICENSE_NOT_ALLOWED", "FOUNDATION_ROOT_EVIDENCED"]),
        ("root-evidence-unaccepted-kind", B().rev("t", "mit", root="model_card"), POLICY,
         "UNKNOWN", ["UNDECLARED_ROOT"]),
    ]:
        observed = summary(evaluate(b.build("t"), p))
        out["synthetic-" + name] = (meets(observed, expected, reasons), observed)
    return out


def integrity_cases(directory):
    out = {}
    path = directory / "synthetic.rl"
    with GraphStore(path) as store:
        GraphWriter(store).load_dataset(build_synthetic_dataset())
        before = logical_snapshot(store)
        outcome = simulate_replacement(store, APP, SLOT, rev_id("open-chat-0.5b-GGUF"), POLICY)
        audit_after = audit_project(store, APP, POLICY).verdict.value
        after = logical_snapshot(store)
        out["synthetic-linked-rollback-independent-check"] = (
            before == after != outcome.rollback.during_sha256 and audit_after == "BLOCK"
            and outcome.candidate.verdict.value == "PASS",
            {"before": before, "after": after, "during": outcome.rollback.during_sha256, "after_audit": audit_after,
             "candidate": outcome.candidate.verdict.value},
        )
        for change, expected in (("deleted", "MISSING_EVIDENCE"), ("edited", "TAMPERED")):
            bundle = directory / change
            export_audit(store, POLICY, bundle, created_at=CREATED, slot_id=SLOT)
            chosen = next(iter(sorted((bundle / "evidence").iterdir())))
            if change == "deleted":
                chosen.unlink()
            else:
                chosen.write_bytes(chosen.read_bytes() + b"\n")
            observed = verify_bundle(bundle).status.value
            try:
                replay_bundle(bundle, directory / f"{change}-replay.rl")
            except ReplayError:
                refused = True
            else:
                refused = False
            key = f"synthetic-cert-{change}-evidence-{'file' if change == 'deleted' else 'record'}"
            out[key] = (observed == expected and refused, {"status": observed, "replay_refused": refused})
        published = directory / "catalog-check"
        export_audit(store, POLICY, published, created_at=CREATED, slot_id=SLOT)
        # A separately collected synthetic source for the same subject is outside the exported graph snapshot.
        independent = new_evidence_record(
            source_kind="model_card", url="synthetic://independent-catalog/additional-card", synthetic=True,
            subject_id=rev_id("helpful-chat-0.9b-GGUF"), field="cardData.license", raw_value="Apache-2.0",
            status="ok", retrieved_at=CREATED, parser="synthetic", parser_version="1",
        )
        listed = {r["evidence_id"] for r in json.loads((published / "cert.json").read_bytes())["sources"]}
        missing = sorted((listed | {independent.id}) - listed)
        observed = verify_bundle(published).status.value
        out["synthetic-cert-omission-outside-trust-boundary"] = (
            observed == "VERIFIED" and missing == [independent.id],
            {"status": observed, "independent_catalog_missing_ids": missing},
        )
    test_id = "tests/certificates/test_certificates.py::test_ancestor_and_claim_removed_but_evidence_kept_is_incomplete_closure"
    probe = subprocess.run([sys.executable, "-m", "pytest", "-q", test_id], cwd=ROOT / "backend",
                           capture_output=True, text=True, timeout=60, check=False)
    out["synthetic-cert-omission-with-retained-evidence"] = (
        probe.returncode == 0, {"regression": test_id, "exit": probe.returncode, "output": probe.stdout.strip()},
    )
    url = "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/" \
          "9217f5db79a29953eb74d5343926648285ec7e67/qwen2.5-0.5b-instruct-q2_k.gguf"
    with patch.object(gguf_bridge.subprocess, "run", side_effect=FileNotFoundError):
        result = gguf_bridge.read_gguf_header(url)
    status = gguf_bridge.gguf_evidence(result)[0].status.value
    out["synthetic-node-unavailable-evidence-status"] = (
        result.status.value == "http_error" and status == "unavailable",
        {"transport": result.status.value, "evidence": status, "diagnostic": result.error},
    )
    return out


def baselines(dataset, directory):
    targets = (
        "DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it-Q8_0-GGUF", "unsloth/DeepSeek-R1-Distill-Llama-8B-GGUF",
        "unsloth/DeepSeek-R1-Distill-Qwen-1.5B-GGUF", "lemuralabs/Gemma-2B-Uncensored-GGUF",
        "OpenGVLab/InternVL2_5-1B", "bartowski/SmolLM2-135M-Instruct-GGUF",
    )
    ids = {r.repo_id.casefold(): r.id for r in dataset.revisions}
    cards = {(r.subject_id, r.field): r.raw_value for r in dataset.evidence
             if r.source_kind.value == "model_card" and r.status.value == "ok"}

    def verdict(target_ids):
        norm = [normalize_license(cards.get((i, "cardData.license"))).key for i in target_ids]
        if any(x and x not in LICENSE_ALLOW for x in norm):
            return "BLOCK"
        return "UNKNOWN" if any(x is None for x in norm) else "PASS"

    def walk(target):
        pending = [target]
        visited, unresolved = set(), set()
        while pending:
            ident = pending.pop()
            if ident in visited:
                continue
            visited.add(ident)
            for parent in parse_base_models(cards.get((ident, "cardData.base_model"))):
                if parent.casefold() in ids:
                    pending.append(ids[parent.casefold()])
                else:
                    unresolved.add(parent)
        return sorted(visited), sorted(unresolved)

    with GraphStore(directory / "public.rl", read_only=True) as native:
        for repo in targets:
            target = ids[repo.casefold()]
            chain, gaps = walk(target)
            chain_verdict = verdict(chain)
            yield {
                "target": target, "card_only_license_screen": verdict([target]),
                "card_ancestry_license_screen": "UNKNOWN" if gaps and chain_verdict == "PASS" else chain_verdict,
                "card_ancestry_closure": chain, "card_ancestry_unresolved": gaps,
                "modelveto_strict": summary(audit_revision(native, target, POLICY)),
            }


def run(output):
    commit = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
    if commit != TAG_SHA:
        raise ValueError(f"Run this harness from the frozen release, got {commit}")
    output.mkdir(parents=True)
    labels = {case["id"]: case for path in sorted(LABEL_DIR.glob("*.yaml"))
              for case in yaml.safe_load(path.read_bytes())["cases"]}
    dataset = read_public_dataset()
    cases = real_cases(labels, dataset, output) | synthetic_cases(labels) | integrity_cases(output)
    if len(labels) != 37 or set(labels) != set(cases):
        raise ValueError(f"Prelabels differ from executable cases: {sorted(set(labels) ^ set(cases))}")
    receipt = {
        "tag": "v0.1.0-mvp", "commit": commit, "engine_version": ENGINE_VERSION,
        "policies": {p.id: p.sha256 for p in (POLICY, PUBLISHER)},
        "public_pack_sha256": hashlib.sha256(PUBLIC_CORPUS.read_bytes()).hexdigest(),
        "historical_scope_sha256": hashlib.sha256(HISTORIC.read_bytes()).hexdigest(),
        "cases": [{"id": key, "matched": cases[key][0], "observed": cases[key][1], "prelabel": labels[key]}
                  for key in sorted(labels)],
        "shared_baselines": list(baselines(dataset, output)),
    }
    (output / "case-results.json").write_text(json.dumps(receipt, indent=2, sort_keys=True), encoding="utf-8")
    print(f"{sum(match for match, _ in cases.values())}/{len(cases)} prelabels matched")
    for key, (match, observed) in cases.items():
        if not match:
            print(key, json.dumps(observed))
    return 0 if all(match for match, _ in cases.values()) else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    sys.exit(run(parser.parse_args().output.resolve()))
