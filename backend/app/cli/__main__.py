"""`python -m app.cli` — ModelVeto CLI policy gate (MV-015, API_CONTRACT §3). Thin surface over the services.

Exit codes: 0 approved / VERIFIED · 10 BLOCK · 11 UNKNOWN · 12 certificate not verified · 2 usage error ·
3 invalid input or policy · 4 store unavailable · 1 internal error. Any denial is nonzero.
`--json` prints exactly one JSON document on stdout; human summaries and logs go to stdout/stderr respectively.
Verdicts are policy decision support, not legal advice.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel

EXIT = {"PASS": 0, "BLOCK": 10, "UNKNOWN": 11}
EXIT_NOT_VERIFIED, EXIT_USAGE, EXIT_INPUT, EXIT_STORE, EXIT_INTERNAL = 12, 2, 3, 4, 1
CANONICAL_STORE = (Path(__file__).resolve().parents[3] / "data" / "modelveto.rl").resolve()


class CliError(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code


def _emit(args: argparse.Namespace, obj: BaseModel | dict, summary: str) -> None:
    if args.json:
        data = obj.model_dump(mode="json") if isinstance(obj, BaseModel) else obj
        sys.stdout.write(json.dumps(data, sort_keys=True) + "\n")
    else:
        sys.stdout.write(_illustrative_banner(args) + summary + "\n")


def _illustrative_banner(args: argparse.Namespace) -> str:
    """Visible disclosure for policies that trust an ILLUSTRATIVE organization registry (D-035)."""
    policy = getattr(args, "_policy_obj", None)
    reg = getattr(policy, "organization_registry", None)
    if not reg:
        return ""
    from app.evidence.org_registry import OrgRegistryError, load_registry

    try:
        illustrative = load_registry(reg).illustrative
    except OrgRegistryError:
        illustrative = True
    return (f"[ILLUSTRATIVE ORGANIZATION REGISTRY '{reg}' - fictional approvals, not genuine independent "
            "attestations]\n" if illustrative else f"[ORGANIZATION REGISTRY '{reg}']\n")


def _banner(synthetic_evidence: bool, illustrative_wiring: bool = False) -> str:
    if synthetic_evidence:
        return "[SYNTHETIC FIXTURE DATA - not a finding about any real model]\n"
    if illustrative_wiring:
        return "[ILLUSTRATIVE APPLICATION WIRING - model evidence is real, captured from pinned public sources]\n"
    return ""


def _project_banner(res) -> str:
    return _banner(any(s.result.synthetic for s in res.slots), res.synthetic)


class _Scratch:
    """Writable private copy of the canonical store for commands that only need rolled-back transactions, so the
    committed data/modelveto.rl bytes are never touched and no lock is held on it (MEMORY M-025)."""

    def __init__(self, path: Path) -> None:
        import shutil
        import tempfile

        from app.api.worker import WORK_DIR

        WORK_DIR.mkdir(parents=True, exist_ok=True)
        self._dir = Path(tempfile.mkdtemp(prefix="mv-cli-", dir=WORK_DIR))
        self._path = self._dir / path.name
        try:
            shutil.copyfile(path, self._path)
        except PermissionError:
            shutil.rmtree(self._dir, ignore_errors=True)
            raise CliError(EXIT_STORE, f"store is held by another process: {path}") from None
        self._store = None

    def __enter__(self):
        from app.graph.store import GraphStore

        self._store = GraphStore(self._path)
        return self._store

    def __exit__(self, *exc):
        import shutil

        self._store.close()
        shutil.rmtree(self._dir, ignore_errors=True)


def _open(args: argparse.Namespace, *, write: bool = False, scratch: bool = False):
    from app.graph.store import GraphStore

    path = Path(args.store).resolve()
    policy = getattr(args, "_policy_obj", None)
    if not write and getattr(policy, "organization_registry", None):
        scratch = True  # D-035: the registry overlay needs a writable copy; the canonical store is never written
    if scratch and path == CANONICAL_STORE:
        return _Scratch(path)
    write = write or scratch
    if write and path == CANONICAL_STORE and args.command in ("init-synthetic", "apply-manifest"):
        raise CliError(EXIT_INPUT, "refusing to write synthetic data or manifests into data/modelveto.rl")
    if not write and not path.exists():
        raise CliError(EXIT_STORE, f"store not found: {path}")
    try:
        return GraphStore(path, read_only=not write)
    except Exception as exc:  # noqa: BLE001 - surface store problems with the contract exit code
        raise CliError(EXIT_STORE, f"cannot open store {path}: {exc}") from None


def _policy(args: argparse.Namespace):
    from app.policy.profile import PolicyError, load_policy

    try:
        policy = load_policy(args.policy)
        args._policy_obj = policy
        return policy
    except PolicyError as exc:
        raise CliError(EXIT_INPUT, str(exc)) from None


def _revision(arg: str, revision: str | None) -> str:
    from app.graph.records import revision_id

    if arg.startswith("hf:"):
        return arg
    repo, _, sha = arg.partition("@")
    sha = revision or sha
    if not sha:
        raise CliError(EXIT_USAGE, "give a pinned revision: <repo_id>@<sha40> or --revision <sha40>")
    try:
        return revision_id(repo, sha)
    except ValueError as exc:
        raise CliError(EXIT_USAGE, str(exc)) from None


def _slot_id(app_id: str, slot: str) -> str:
    return slot if slot.startswith("slot:") else f"slot:{app_id.removeprefix('app:')}/{slot}"


def _reason_lines(reasons, limit: int = 12) -> str:
    out = []
    for r in reasons[:limit]:
        out.append(f"  - {r.severity.value:<7} {r.code.value}: {r.message}")
        if len(r.path) > 1:
            out.append("      path: " + " -> ".join(p.removeprefix("hf:").split("@")[0] for p in r.path))
    if len(reasons) > limit:
        out.append(f"  … {len(reasons) - limit} more (use --json)")
    return "\n".join(out)


# ------------------------------------------------------------------------------------------- commands
def cmd_init_synthetic(args):
    from app.fixtures.synthetic import build_synthetic_dataset
    from app.graph.invariants import check_invariants
    from app.graph.writer import GraphWriter

    path = Path(args.store)
    if path.exists():
        if not args.force:
            raise CliError(EXIT_INPUT, f"{path} exists; pass --force to replace this scratch store")
        path.unlink()
    with _open(args, write=True) as store:
        counts = GraphWriter(store).load_dataset(build_synthetic_dataset())
        violations = check_invariants(store)
    if violations:
        raise CliError(EXIT_INTERNAL, f"invariant violations: {violations[:3]}")
    _emit(args, {"store": str(path), "corpus": "synthetic", "counts": counts},
          _banner(True) + f"Created synthetic store {path}: {counts}")
    return 0


def cmd_audit(args):
    from app.graph.queries import LoadError
    from app.policy.service import audit_revision

    policy = _policy(args)
    rid = _revision(args.target, args.revision)
    with _open(args) as store:
        try:
            res = audit_revision(store, rid, policy)
        except LoadError as exc:
            raise CliError(EXIT_INPUT, str(exc)) from None
    _emit(args, res, _banner(res.synthetic) + f"{res.verdict.value}  {rid}  under {policy.id}"
          f"  (approved={str(res.approved).lower()})\n{_reason_lines(res.reasons)}")
    return EXIT[res.verdict.value]


def cmd_audit_project(args):
    from app.graph.queries import LoadError
    from app.policy.service import audit_project

    policy = _policy(args)
    with _open(args) as store:
        try:
            res = audit_project(store, args.application, policy)
        except LoadError as exc:
            raise CliError(EXIT_INPUT, str(exc)) from None
    lines = [f"  {s.slot_id}: {s.result.verdict.value}  uses {s.result.subject.revision_id}" for s in res.slots]
    _emit(args, res, _project_banner(res) + f"{res.verdict.value}  {res.application_id}  under {policy.id}"
          f"  (approved={str(res.approved).lower()})\n" + "\n".join(lines))
    return EXIT[res.verdict.value]


def cmd_scan(args):
    from app.scanner.python_refs import scan_repository

    try:
        res = scan_repository(args.path)
    except ValueError as exc:
        raise CliError(EXIT_INPUT, str(exc)) from None
    lines = [f"  {r.file}:{r.line}  {r.call:<36} {r.status:<10} {r.repo_id or '-'}"
             f"{'@' + r.revision[:12] if r.revision else ''}{'  (' + r.detail + ')' if r.detail else ''}"
             for r in res.references]
    _emit(args, res, f"Scanned {res.files_scanned} Python files ({res.files_skipped} skipped); "
          f"{len(res.references)} model reference(s). Code was not executed.\n" + "\n".join(lines))
    return 0


def cmd_audit_repo(args):
    from app.api.operations import OperationError
    from app.scanner.audit import audit_repository

    policy = _policy(args)
    with _open(args, scratch=True) as store:
        try:
            res = audit_repository(store, policy, args.path)
        except (OperationError, ValueError) as exc:
            raise CliError(EXIT_INPUT, str(exc)) from None
    lines = [f"  manifest: {res.manifest_source}"]
    if res.project is not None:
        lines += [f"  {s.slot_id}: {s.result.verdict.value}  uses {s.result.subject.revision_id}"
                  for s in res.project.slots]
    lines += [f"  FINDING {f.issue}: {f.message}" for f in res.findings]
    lines += [f"  note: {n}" for n in res.notes]
    _emit(args, res, f"{res.verdict.value}  repository {res.scan.root} under {policy.id}  "
          f"(approved={str(res.approved).lower()}; {len(res.scan.references)} reference(s), "
          f"{len(res.findings)} finding(s))\n" + "\n".join(lines))
    return EXIT[res.verdict.value]


def cmd_apply_manifest(args):
    from app.policy.manifest import ManifestError, apply_manifest, parse_manifest

    try:
        m = parse_manifest(Path(args.manifest).read_bytes())
    except (OSError, ManifestError) as exc:
        raise CliError(EXIT_INPUT, str(exc)) from None
    with _open(args, write=True) as store:
        try:
            notes = apply_manifest(store, m)
        except ManifestError as exc:
            raise CliError(EXIT_INPUT, str(exc)) from None
    _emit(args, {"application_id": m.application.id, "notes": notes, "manifest_sha256": m.sha256},
          f"Applied {m.application.id} ({len(m.slots)} slots)" + "".join(f"\n  note: {n}" for n in notes))
    return 0


def cmd_suggest(args):
    from app.graph.queries import LoadError
    from app.simulation.replace import find_candidates

    policy = _policy(args)
    with _open(args) as store:
        try:
            cands = find_candidates(store, _slot_id(args.application, args.slot), policy, limit=args.limit)
        except (LoadError, ValueError) as exc:
            raise CliError(EXIT_INPUT, str(exc)) from None
    lines = [f"  #{c.rank} {c.verdict.value:<7} {c.revision_id}" for c in cands] or ["  (no structurally fit candidates)"]
    _emit(args, {"candidates": [c.model_dump(mode="json") for c in cands]},
          "Candidates (policy and declared-requirement fit only; functional equivalence not tested):\n"
          + "\n".join(lines))
    return 0 if cands and cands[0].verdict.value == "PASS" else 11


def cmd_simulate(args):
    from app.certificates.export import export_simulation
    from app.graph.queries import LoadError
    from app.simulation.replace import SimulationError, simulate_replacement

    policy = _policy(args)
    slot = _slot_id(args.application, args.slot)
    with _open(args, write=True) as store:
        try:
            sim = simulate_replacement(store, args.application, slot, _revision(args.candidate, None), policy)
        except (LoadError, SimulationError) as exc:
            raise CliError(EXIT_INPUT, str(exc)) from None
        bundle = None
        if args.export:
            bundle = export_simulation(store, policy, Path(args.export), sim, created_at=_now())
    rb = sim.rollback
    summary = (_project_banner(sim.candidate) +
               f"Simulated {slot}: {sim.original_revision_id}\n         -> {sim.candidate_revision_id}\n"
               f"  project verdict: {sim.original.verdict.value} -> {sim.candidate.verdict.value}\n"
               f"  rollback: before={rb.before_sha256[:12]} during={rb.during_sha256[:12]} "
               f"after={rb.after_sha256[:12]} intermediate_differed={rb.intermediate_differed} "
               f"restored={rb.restored} persisted_changes={sim.persisted_changes}")
    if bundle:
        summary += f"\n  certificate: {bundle['bundle_path']} ({bundle['bundle_sha256'][:16]}…)"
    _emit(args, sim, summary)
    return EXIT[sim.candidate.verdict.value]


def cmd_export_cert(args):
    from app.certificates.export import ExportError, export_audit
    from app.graph.queries import LoadError

    policy = _policy(args)
    with _open(args) as store:
        try:
            info = export_audit(store, policy, Path(args.out), created_at=_now(),
                                revision_id=_revision(args.revision, None) if args.revision else None,
                                slot_id=args.slot)
        except (ExportError, LoadError) as exc:
            raise CliError(EXIT_INPUT, str(exc)) from None
    _emit(args, info, f"Exported {info['verdict']} decision {info['decision_id'][:20]}… to {info['bundle_path']}")
    return 0


def cmd_verify(args):
    from app.certificates.verify import verify_bundle

    res = verify_bundle(args.bundle, refetch=args.refetch)
    extra = f"\n  refetch: {res.refetch}" if res.refetch is not None else ""
    _emit(args, res, f"{res.status.value}  claimed={res.claimed_verdict} recomputed={res.recomputed_verdict}  "
          f"modes={'+'.join(res.modes)}\n" + "\n".join(f"  - {p}" for p in res.problems) + extra
          + f"\n  note: {res.note}\n  native Relate replay: `replay <bundle> --store <new .rl>`")
    return 0 if res.status.value == "VERIFIED" else EXIT_NOT_VERIFIED


def cmd_replay(args):
    from app.certificates.replay import ReplayError, replay_bundle

    path = Path(args.store).resolve()
    if path == CANONICAL_STORE:
        raise CliError(EXIT_INPUT, "replay writes a new scratch store; refusing data/modelveto.rl")
    try:
        rep = replay_bundle(args.bundle, path)
    except ReplayError as exc:
        raise CliError(EXIT_NOT_VERIFIED, str(exc)) from None
    lines = [f"  {'OK  ' if c['ok'] else 'FAIL'} {c['check']}" for c in rep["checks"]]
    _emit(args, rep, f"Native replay of {rep['bundle']} into {rep['store']} ({rep['corpus']} corpus): "
          f"{'REPRODUCED' if rep['ok'] else 'NOT REPRODUCED'}\n" + "\n".join(lines))
    return 0 if rep["ok"] else EXIT_NOT_VERIFIED


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="modelveto", description="ModelVeto policy gate (decision support, not "
                                "legal advice).")
    sub = p.add_subparsers(dest="command", required=True)

    def add(name, fn, *, store=True, policy=False):
        sp = sub.add_parser(name)
        sp.set_defaults(fn=fn)
        sp.add_argument("--json", action="store_true", help="print exactly one JSON document")
        if store:
            sp.add_argument("--store", required=True, help="Relate store path (.rl)")
        if policy:
            sp.add_argument("--policy", default="policy:strict-permissive@1", help="policy id or YAML path")
        return sp

    sp = add("init-synthetic", cmd_init_synthetic)
    sp.add_argument("--force", action="store_true")
    sp = add("audit", cmd_audit, policy=True)
    sp.add_argument("target", help="hf:<repo>@<sha>, <repo>@<sha>, or <repo> with --revision")
    sp.add_argument("--revision")
    sp = add("audit-project", cmd_audit_project, policy=True)
    sp.add_argument("application", help="app:<slug>")
    sp = add("scan", cmd_scan, store=False)
    sp.add_argument("path", help="repository directory (static AST scan; code is never executed)")
    sp = add("audit-repo", cmd_audit_repo, policy=True)
    sp.add_argument("path", help="repository directory; uses its modelveto.yaml when present")
    sp = add("apply-manifest", cmd_apply_manifest)
    sp.add_argument("manifest")
    sp = add("suggest", cmd_suggest, policy=True)
    sp.add_argument("application")
    sp.add_argument("--slot", required=True)
    sp.add_argument("--limit", type=int, default=10)
    sp = add("simulate", cmd_simulate, policy=True)
    sp.add_argument("application")
    sp.add_argument("--slot", required=True)
    sp.add_argument("--candidate", required=True)
    sp.add_argument("--export", help="also write a verification bundle to this new directory")
    sp = add("export-cert", cmd_export_cert, policy=True)
    g = sp.add_mutually_exclusive_group(required=True)
    g.add_argument("--revision")
    g.add_argument("--slot", help="slot:<app>/<name>")
    sp.add_argument("--out", required=True)
    sp = add("replay", cmd_replay)
    sp.add_argument("bundle")
    sp = add("verify", cmd_verify, store=False)
    sp.add_argument("bundle")
    sp.add_argument("--refetch", action="store_true",
                    help="NETWORK: also re-read the pinned sources (HF + versioned arXiv only, bounded) and compare")
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return EXIT_USAGE if exc.code else 0
    try:
        return args.fn(args)
    except CliError as exc:
        sys.stderr.write(f"error: {exc}\n")
        return exc.code
    except Exception as exc:  # noqa: BLE001 - internal errors map to exit 1, never to approval
        sys.stderr.write(f"internal error: {type(exc).__name__}: {exc}\n")
        return EXIT_INTERNAL


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
