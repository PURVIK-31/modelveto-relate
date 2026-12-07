"""Independent offline certificate verifier (MV-013, CERTIFICATE_SPEC §5).

Trusted local code only: hashes are recomputed, the closure requirements are re-derived from the bundled
evidence records, and the SAME pure evaluator recomputes every decision. No Relate store, no network, no LLM,
and no query text from the bundle is ever executed. This module must not import `relate` or `app.graph`.

Verification modes (CERTIFICATE_SPEC §1.2), reported in `VerificationResult.modes`:
- `integrity`: bounded reads, typed manifest structure, file hashes, canonical evidence ids, source-identifier
  consistency (subject ↔ URL ↔ revision) and manifest ↔ evidence agreement;
- `recomputation`: every claim is re-derived from the bundled evidence with the MV-007 reconciliation and compared by
  FULL canonical payload (not only id), claim ids are recomputed from payloads, and the same pure evaluator
  recomputes every decision;
- `refetch` (optional, network, `app.certificates.refetch`): pinned sources are re-read live and compared.
Native Relate replay is a separate command (`app.certificates.replay`).

Honest scope: it does NOT authenticate who produced the bundle, and an internally consistent bundle from which
evidence, claims and ancestors were all removed together (or that was rewritten end to end with recomputed hashes)
passes offline; only refetching the pinned sources can expose that (CERTIFICATE_SPEC §1.1).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.contracts.canonical import CanonicalError, canonical_bytes, evidence_id, sha256_hex
from app.contracts.ids import ancestry_claim_id, foundation_claim_id, license_claim_id
from app.contracts.models import EvidenceRecord, SimulationResult, VerificationResult, VerificationStatus
from app.evidence.reconcile import ReconcileContext, derive
from app.policy.engine import EvaluationInputError, evaluate
from app.policy.input import EvaluationInput
from app.policy.profile import PolicyError, parse_policy
from app.version import CERT_FORMAT, ENGINE_VERSION

__all__ = ["verify_bundle"]

MAX_CERT_BYTES = 4 * 1024 * 1024
MAX_GRAPH_BYTES = 64 * 1024 * 1024
MAX_EVIDENCE_BYTES = 64 * 1024
MAX_EVIDENCE_FILES = 20_000
MAX_BUNDLE_BYTES = 192 * 1024 * 1024  # aggregate cap over every file read from one bundle
_EV_FILE = re.compile(r"^[0-9a-f]{64}\.json$")
_ORDER = [VerificationStatus.INVALID_VERSION, VerificationStatus.MALFORMED, VerificationStatus.TAMPERED,
          VerificationStatus.MISSING_EVIDENCE, VerificationStatus.INCOMPLETE_CLOSURE,
          VerificationStatus.VERDICT_MISMATCH]
_HF_KINDS = {"hub_api", "model_card", "license_file", "config_json", "adapter_config", "gguf_header"}
_DOC_HOSTS = ("https://huggingface.co/", "https://arxiv.org/")


# Typed bundle containers (validated before any field is read; extra informational fields are allowed).
class _M(BaseModel):
    model_config = ConfigDict(extra="allow", strict=True)


class _Engine(_M):
    version: str


class _Hashed(_M):
    sha256: str


class _PolicyRef(_Hashed):
    id: str


class _Decision(_M):
    id: str
    role: str
    verdict: str
    approved: bool
    reasons: list[dict]


class _Source(_M):
    evidence_id: str
    sha256: str
    url: str
    source_kind: str
    field: str
    revision_sha: str | None = None


class _Cert(_M):
    format: str
    engine: _Engine
    bundle_sha256: str
    decision: _Decision
    policy: _PolicyRef
    graph: _Hashed
    simulation: _Hashed | None = None
    sources: list[_Source]
    evidence_set_sha256: str


class _Eval(_M):
    role: str
    kind: str = "audit"
    input: dict
    result: dict


class _Graph(_M):
    evaluations: list[_Eval] = Field(min_length=1)


class _Fail(Exception):
    def __init__(self, status: VerificationStatus, problem: str) -> None:
        super().__init__(problem)
        self.status, self.problem = status, problem


def _no_constants(name: str) -> Any:
    raise ValueError(f"non-finite JSON constant {name}")


class _Reader:
    """Bounded reads of regular files with a per-file cap and an aggregate cap for the whole bundle."""

    def __init__(self, limit: int = MAX_BUNDLE_BYTES) -> None:
        self.total, self.limit = 0, limit

    def __call__(self, path: Path, cap: int) -> bytes:
        if path.is_symlink() or not path.is_file():
            raise _Fail(VerificationStatus.TAMPERED, f"missing or non-regular file: {path.name}")
        with path.open("rb") as fh:
            data = fh.read(cap + 1)
        if len(data) > cap:
            raise _Fail(VerificationStatus.TAMPERED, f"{path.name} exceeds size cap ({cap} bytes)")
        self.total += len(data)
        if self.total > self.limit:
            raise _Fail(VerificationStatus.TAMPERED, f"bundle exceeds aggregate size cap ({self.limit} bytes)")
        return data


def _shape(model: type[BaseModel], data: Any, name: str) -> Any:
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        raise _Fail(VerificationStatus.MALFORMED, f"{name} is malformed: {str(exc)[:240]}") from None


def _json(data: bytes, name: str) -> Any:
    try:
        return json.loads(data.decode("utf-8"), parse_constant=_no_constants)
    except (UnicodeDecodeError, ValueError) as exc:
        raise _Fail(VerificationStatus.TAMPERED, f"{name} is not valid JSON: {exc}") from None


def _major(v: str) -> str:
    return v.split(".", 1)[0]


def _compatible(bundle_engine: str, engine: str) -> bool:
    """Same major version; while major is 0 the minor version must match too (0.x minor changes are breaking)."""
    a, b = bundle_engine.split("."), engine.split(".")
    if len(a) < 2 or a[0] != b[0]:
        return False
    return a[0] != "0" or a[1] == b[1]


def verify_bundle(bundle: str | Path, *, refetch: bool = False, fetcher: Any = None,
                  max_bytes: int = MAX_BUNDLE_BYTES) -> VerificationResult:
    """Offline integrity + recomputation. With `refetch=True`, also re-read pinned sources live (network).
    `max_bytes` bounds the aggregate bytes read from the bundle (servers pass a lower cap)."""
    root = Path(bundle)
    problems: list[tuple[VerificationStatus, str]] = []
    checked: dict[str, int] = {}
    modes: list[str] = []
    refetch_summary: dict[str, int] | None = None
    claimed = recomputed = None
    _read = _Reader(min(max_bytes, MAX_BUNDLE_BYTES))
    try:
        cert = _json(_read(root / "cert.json", MAX_CERT_BYTES), "cert.json")
        if not isinstance(cert, dict):
            raise _Fail(VerificationStatus.MALFORMED, "cert.json is not an object")
        dec = cert.get("decision")
        claimed = dec.get("verdict") if isinstance(dec, dict) else None
        # 1. versions (only the two version fields are read before the structure is validated)
        fmt, eng = cert.get("format"), cert.get("engine")
        eng = eng.get("version") if isinstance(eng, dict) else None
        if not isinstance(fmt, str) or fmt.split("/")[0] != CERT_FORMAT.split("/")[0] \
                or _major(fmt.split("/")[-1]) != _major(CERT_FORMAT.split("/")[-1]):
            raise _Fail(VerificationStatus.INVALID_VERSION, f"unsupported bundle format {fmt!r}")
        if not isinstance(eng, str) or not _compatible(eng, ENGINE_VERSION):
            raise _Fail(VerificationStatus.INVALID_VERSION, f"bundle engine {eng!r} is incompatible with "
                                                            f"verifier engine {ENGINE_VERSION}")
        typed: _Cert = _shape(_Cert, cert, "cert.json")
        # 2. integrity
        body = {k: v for k, v in cert.items() if k != "bundle_sha256"}
        try:
            if sha256_hex(canonical_bytes(body)) != cert.get("bundle_sha256"):
                problems.append((VerificationStatus.TAMPERED, "bundle_sha256 does not match cert.json content"))
        except CanonicalError as exc:
            raise _Fail(VerificationStatus.TAMPERED, f"cert.json not canonicalizable: {exc}") from None
        policy_bytes = _read(root / "policy.yaml", 64 * 1024)
        if sha256_hex(policy_bytes) != typed.policy.sha256:
            problems.append((VerificationStatus.TAMPERED, "policy.yaml hash mismatch"))
        graph_bytes = _read(root / "graph.json", MAX_GRAPH_BYTES)
        if sha256_hex(graph_bytes) != typed.graph.sha256:
            problems.append((VerificationStatus.TAMPERED, "graph.json hash mismatch"))
        sim_bytes = None
        if typed.simulation is not None:
            sim_bytes = _read(root / "simulation.json", MAX_GRAPH_BYTES)
            if sha256_hex(sim_bytes) != typed.simulation.sha256:
                problems.append((VerificationStatus.TAMPERED, "simulation.json hash mismatch"))
        elif (root / "simulation.json").exists():
            problems.append((VerificationStatus.TAMPERED, "simulation.json present but not listed in cert.json"))
        evidence = _load_evidence(root, problems, _read)
        checked["evidence_files"] = len(evidence)
        listed = set()
        for src in typed.sources:
            eid = src.evidence_id
            listed.add(eid)
            rec = evidence.get(eid)
            if rec is None:
                problems.append((VerificationStatus.MISSING_EVIDENCE, f"source {eid} has no evidence file"))
            elif src.sha256 != rec[1]:
                problems.append((VerificationStatus.TAMPERED, f"source hash mismatch for {eid}"))
            elif (src.url, src.source_kind, src.field, src.revision_sha) != (
                    rec[0].url, rec[0].source_kind.value, rec[0].field, rec[0].revision_sha):
                problems.append((VerificationStatus.TAMPERED, (f"source entry for {eid} disagrees with its evidence "
                                                              "record (url / source kind / field / revision)")))
        for eid in sorted(set(evidence) - listed):
            problems.append((VerificationStatus.TAMPERED, f"evidence file {eid} is not listed in sources"))
        if typed.evidence_set_sha256 != sha256_hex("\n".join(sorted(s.evidence_id for s in typed.sources))):
            problems.append((VerificationStatus.TAMPERED, "evidence_set_sha256 does not match sources"))
        _check_identifiers([v[0] for v in evidence.values()], problems)

        try:
            policy = parse_policy(policy_bytes)
        except PolicyError as exc:
            raise _Fail(VerificationStatus.TAMPERED, f"policy.yaml invalid: {exc}") from None
        if policy.id != typed.policy.id:
            problems.append((VerificationStatus.TAMPERED, "policy id does not match manifest"))
        evals = _shape(_Graph, _json(graph_bytes, "graph.json"), "graph.json").evaluations
        records = {k: v[0] for k, v in evidence.items()}
        modes.append("integrity")

        # 3–6. per evaluation: evidence presence, closure re-derivation, recomputation
        recomputed_by_role: dict[str, Any] = {}
        for i, ev in enumerate(evals):
            try:
                inp = EvaluationInput.model_validate(ev.input)
            except ValidationError as exc:
                raise _Fail(VerificationStatus.MALFORMED, f"evaluation {i} input invalid: {str(exc)[:200]}") from None
            _check_evidence_present(inp, records, problems)
            _check_closure(inp, records, problems)
            checked[f"revisions[{ev.role}]"] = len(inp.revisions)
            try:
                res = evaluate(inp, policy, kind=ev.kind)
            except EvaluationInputError as exc:
                raise _Fail(VerificationStatus.INCOMPLETE_CLOSURE, str(exc)) from None
            recomputed_by_role[ev.role] = res
            got = {"decision_id": res.decision_id, "verdict": res.verdict.value, "approved": res.approved,
                   "reasons": [r.model_dump(mode="json") for r in res.reasons]}
            if got != ev.result:
                problems.append((VerificationStatus.VERDICT_MISMATCH,
                                 (f"evaluation {ev.role}: recomputed {res.verdict.value} "
                                 f"({len(res.reasons)} reasons) != claimed {ev.result.get('verdict')}")))
        decision = typed.decision
        primary = recomputed_by_role.get(decision.role)
        if primary is None:
            raise _Fail(VerificationStatus.TAMPERED, "decision role not present in graph.json")
        recomputed = primary.verdict.value
        if (decision.id, decision.verdict, decision.approved, decision.reasons) != (
                primary.decision_id, primary.verdict.value, primary.approved,
                [r.model_dump(mode="json") for r in primary.reasons]):
            problems.append((VerificationStatus.VERDICT_MISMATCH, "manifest decision differs from recomputation"))
        if sim_bytes is not None:
            _check_simulation(sim_bytes, recomputed_by_role, problems)
        checked["evaluations"] = len(evals)
        checked["reasons"] = len(primary.reasons)
        modes.append("recomputation")
        if refetch:
            from app.certificates.refetch import refetch_records  # network code is never imported offline

            refetch_summary, bad = refetch_records(list(records.values()), fetcher=fetcher)
            problems.extend((VerificationStatus.TAMPERED, f"refetch: {m}") for m in bad)
            modes.append("refetch")
    except _Fail as f:
        problems.append((f.status, f.problem))

    claimed = claimed if claimed in ("PASS", "BLOCK", "UNKNOWN") else None
    note = ("Modes performed: " + (", ".join(modes) or "none") + ". "
            + ("Bundled evidence was compared with the pinned public sources re-read now. " if "refetch" in modes
               else "Offline only: the evidence was not compared with the live pinned sources (use --refetch). ")
            + "An unsigned bundle does not authenticate its producer and cannot prove that no source was omitted; "
              "native Relate replay is a separate check (`replay`).")
    if not problems:
        return VerificationResult(status=VerificationStatus.VERIFIED, claimed_verdict=claimed,
                                  recomputed_verdict=recomputed, checked=checked, modes=modes,
                                  refetch=refetch_summary, note=note)
    worst = min((p[0] for p in problems), key=_ORDER.index)
    return VerificationResult(status=worst, claimed_verdict=claimed, recomputed_verdict=recomputed,
                              problems=[f"{s.value}: {m}" for s, m in problems], checked=checked, modes=modes,
                              refetch=refetch_summary, note=note)


def _load_evidence(root: Path, problems: list, _read: _Reader) -> dict[str, tuple[EvidenceRecord, str]]:
    d = root / "evidence"
    if not d.is_dir():
        raise _Fail(VerificationStatus.MISSING_EVIDENCE, "evidence/ directory missing")
    files = sorted(d.iterdir())
    if len(files) > MAX_EVIDENCE_FILES:
        raise _Fail(VerificationStatus.TAMPERED, "too many evidence files")
    out: dict[str, tuple[EvidenceRecord, str]] = {}
    for f in files:
        if not _EV_FILE.match(f.name):
            problems.append((VerificationStatus.TAMPERED, f"unexpected file in evidence/: {f.name}"))
            continue
        data = _read(f, MAX_EVIDENCE_BYTES)
        digest = sha256_hex(data)
        try:
            rec = EvidenceRecord.model_validate(_json(data, f.name))
        except ValidationError as exc:
            problems.append((VerificationStatus.TAMPERED, f"{f.name} invalid record: {str(exc)[:120]}"))
            continue
        if rec.id != "ev:" + f.name[:-5] or evidence_id(rec.model_dump(mode="json")) != rec.id:
            problems.append((VerificationStatus.TAMPERED, f"evidence {f.name} content does not match its id"))
            continue
        if canonical_bytes(rec.model_dump(mode="json", exclude_none=True)) != data:
            problems.append((VerificationStatus.TAMPERED, f"evidence {f.name} is not in canonical form"))
        out[rec.id] = (rec, digest)
    return out


def _check_evidence_present(inp: EvaluationInput, records: dict, problems: list) -> None:
    for c in [*inp.license_claims, *inp.ancestry_claims, *inp.foundation_claims]:
        for e in c.evidence_ids:
            if e not in records:
                problems.append((VerificationStatus.MISSING_EVIDENCE, f"claim {c.id} cites missing evidence {e}"))


def _subject_parts(subject: str) -> tuple[str, str, str | None] | None:
    """(repo, sha, artifact path or None) for `hf:<repo>@<sha>` / `art:<repo>@<sha>/<path>` subjects."""
    m = re.match(r"^(hf|art):([^@]+)@([0-9a-f]{40})(?:/(.+))?$", subject)
    if not m or (m.group(1) == "art") != (m.group(4) is not None):
        return None
    return m.group(2), m.group(3), m.group(4)


def _url_names_subject(r: EvidenceRecord, repo: str, sha: str, path: str | None) -> bool:
    """Hub API: /api/models/<repo>[/revision/<sha>] with revision_sha == sha. Files: /<repo>/resolve/<sha>/<file>."""
    prefix = "synthetic://huggingface.co" if r.synthetic else "https://huggingface.co"
    if not r.url.startswith(prefix + "/"):
        return False
    rest = r.url[len(prefix):].split("?", 1)[0].split("#", 1)[0]
    m = re.match(r"^/api/models/(.+?)(?:/revision/([0-9a-f]{40}))?$", rest)
    if m and r.source_kind.value == "hub_api":
        return m.group(1).casefold() == repo.casefold() and m.group(2) in (None, sha) and r.revision_sha == sha
    m = re.match(r"^/(.+?)/resolve/([0-9a-f]{40})(?:/(.*))?$", rest)
    if not m or m.group(1).casefold() != repo.casefold() or m.group(2) != sha:
        return False
    return path is None or (m.group(3) or "") == path


def _check_identifiers(records: list[EvidenceRecord], problems: list) -> None:
    """Each evidence record's subject, revision and source URL must name the same repository and commit."""
    for r in sorted(records, key=lambda x: x.id):
        parts = _subject_parts(r.subject_id)
        kind = r.source_kind.value
        if parts is None:
            problems.append((VerificationStatus.TAMPERED, f"evidence {r.id} has an unrecognized subject id"))
            continue
        repo, sha, path = parts
        if r.revision_sha is not None and r.revision_sha != sha:
            problems.append((VerificationStatus.TAMPERED, (f"evidence {r.id}: revision_sha {r.revision_sha} differs "
                                                          f"from its subject commit {sha}")))
        if kind in _HF_KINDS and not _url_names_subject(r, repo, sha, path):
            problems.append((VerificationStatus.TAMPERED, (f"evidence {r.id}: source URL {r.url[:120]} does not name "
                                                          "its subject repository and commit (and file for artifacts)")))
        elif kind == "publisher_documentation" and not r.url.startswith(_DOC_HOSTS):
            problems.append((VerificationStatus.TAMPERED, f"evidence {r.id}: publisher document host not supported"))


def _payload_problems(kind: str, inp_claims: list, expected: dict, recompute, problems: list,
                      records: dict) -> None:
    """Input claims must equal the canonical derivation by full payload, and ids must match their payloads."""
    for c in inp_claims:
        if recompute(c) != c.id:
            problems.append((VerificationStatus.TAMPERED, f"{kind} claim {c.id} id does not match its payload"))
            continue
        e = expected.get(c.id)
        if e is None:
            if all(x in records for x in c.evidence_ids):  # missing evidence is reported separately
                problems.append((VerificationStatus.TAMPERED, (f"{kind} claim {c.id} is not derivable from bundled "
                                                              "evidence")))
            continue
        got = c.model_dump(mode="json", exclude={"parent_revision_id"})
        want = e.model_dump(mode="json")
        diff = sorted(k for k in set(got) | set(want) if got.get(k) != want.get(k))
        if diff:
            problems.append((VerificationStatus.TAMPERED, (f"{kind} claim {c.id} payload differs from the canonical "
                                                          f"derivation of its evidence (fields: {', '.join(diff)})")))


def _check_closure(inp: EvaluationInput, records: dict[str, EvidenceRecord], problems: list) -> None:
    """Re-derive, with the same MV-007 reconciliation, every claim the bundled evidence requires; compare payloads.

    A claim the evidence does not produce, or whose payload/id differs from the canonical derivation → TAMPERED.
    Evidence that requires a claim the input lacks (a dropped restrictive license, parent or foundation claim) →
    INCOMPLETE_CLOSURE. A parent resolved to a revision of a different repository → TAMPERED. An ancestor named by a
    resolved claim but absent from the bundle (outside the loader frontier) → INCOMPLETE_CLOSURE.
    """
    revs = {r.id: r.repo_id for r in inp.revisions}
    subjects = set(revs) | {a.id for a in inp.artifacts}
    claimed_parent = {c.id: c.parent_revision_id for c in inp.ancestry_claims}
    canonical = {**{r.repo_id.casefold(): r.repo_id for r in inp.repositories},
                 **{r.repo_id.casefold(): r.repo_id for r in inp.revisions}}
    for c in inp.ancestry_claims:  # resolution must point at a revision of the declared repository
        p = c.parent_revision_id
        if p is not None and (p not in revs and _subject_parts(p) is None
                              or (revs.get(p) or (_subject_parts(p) or ("",))[0]).casefold()
                              != c.parent_repo_id.casefold()):
            problems.append((VerificationStatus.TAMPERED, (f"ancestry claim {c.id} resolves {c.parent_repo_id} to "
                                                          f"{p}, a revision of a different repository")))
    ctx = ReconcileContext(
        revisions=revs,
        artifacts={a.id: a.revision_id for a in inp.artifacts},
        resolved={c.parent_repo_id.casefold(): p for c in inp.ancestry_claims
                  if (p := c.parent_revision_id) is not None},
        canonical_repo=canonical,
        repo_status={r.repo_id.casefold(): r.fetch_status for r in inp.repositories},
    )
    expected = derive([r for r in records.values() if r.subject_id in subjects], ctx)
    exp_lc = {c.id: c for c in expected.license_claims}
    exp_ac = {c.id: c for c in expected.ancestry_claims}
    exp_fc = {c.id: c for c in expected.foundation_claims}
    _payload_problems("license", inp.license_claims, exp_lc,
                      lambda c: license_claim_id(c.subject_id, c.asserted_by.value, c.value_raw, c.evidence_ids),
                      problems, records)
    _payload_problems("ancestry", inp.ancestry_claims, exp_ac,
                      lambda c: ancestry_claim_id(c.child_id, c.parent_repo_id, c.relation.value, c.evidence_ids),
                      problems, records)
    _payload_problems("foundation", inp.foundation_claims, exp_fc,
                      lambda c: foundation_claim_id(c.subject_id, c.asserted_by.value, c.assertion.value,
                                                    c.binding.value, c.basis, c.evidence_ids),
                      problems, records)
    for cid in sorted(set(exp_lc) - {c.id for c in inp.license_claims}):
        problems.append((VerificationStatus.INCOMPLETE_CLOSURE, (f"bundled evidence requires license claim {cid}, "
                                                                "which the evaluation input omits")))
    for cid in sorted(set(exp_fc) - {c.id for c in inp.foundation_claims}):
        problems.append((VerificationStatus.INCOMPLETE_CLOSURE, (f"bundled evidence requires foundation claim {cid}, "
                                                                "which the evaluation input omits")))
    for cid, c in sorted(exp_ac.items()):
        if cid not in claimed_parent:
            ev = ", ".join(c.evidence_ids)
            problems.append((VerificationStatus.INCOMPLETE_CLOSURE, (f"evidence {ev} declares parent {c.parent_repo_id} "
                                                                    f"of {c.child_id} but the bundle has no matching "
                                                                    "ancestry claim")))
    unresolved_gaps = {g.subject_id for g in inp.gaps if g.kind.value == "unresolved_parent"}
    frontier = set(inp.frontier_ids)
    for c in inp.ancestry_claims:
        if c.parent_revision_id is None:
            if c.child_id not in unresolved_gaps:
                problems.append((VerificationStatus.INCOMPLETE_CLOSURE,
                                 f"unresolved parent {c.parent_repo_id} of {c.child_id} has no unresolved_parent gap"))
        elif c.parent_revision_id not in revs and c.child_id not in frontier:
            problems.append((VerificationStatus.INCOMPLETE_CLOSURE,
                             f"ancestor {c.parent_revision_id} of {c.child_id} is missing from the bundle"))


def _check_simulation(sim_bytes: bytes, by_role: dict, problems: list) -> None:
    try:
        sim = SimulationResult.model_validate(json.loads(sim_bytes.decode("utf-8"), parse_constant=_no_constants))
    except (ValueError, ValidationError) as exc:
        problems.append((VerificationStatus.TAMPERED, f"simulation.json invalid: {str(exc)[:160]}"))
        return
    rb = sim.rollback
    if not (rb.restored and rb.intermediate_differed and rb.before_sha256 == rb.after_sha256 != rb.during_sha256):
        problems.append((VerificationStatus.VERDICT_MISMATCH, ("simulation rollback summary does not show a restored "
                                                               "original state with a differing intermediate state")))
    for role, project in (("original", sim.original), ("candidate", sim.candidate)):
        slot = next((s.result for s in project.slots if s.slot_id == sim.slot_id), None)
        res = by_role.get(role)
        if slot is None or res is None or slot.verdict != res.verdict or slot.reasons != res.reasons:
            problems.append((VerificationStatus.VERDICT_MISMATCH,
                             f"simulation {role} slot result differs from recomputation"))
