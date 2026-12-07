"""Deterministic policy evaluator (MV-009). Pure function: EvaluationInput × Policy → AuditResult.

Implements POLICY_SPEC mv-policy/0.2. No I/O, clock, randomness, network or LLM. Used unchanged by the API,
CLI, MCP and the offline certificate verifier.
"""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, field

from app.contracts.canonical import sha256_hex, stable_id
from app.contracts.models import (
    REASON_SEVERITY,
    AuditResult,
    AuditSubject,
    EvidenceGap,
    LineageEdge,
    LineageGraph,
    LineageNode,
    Reason,
    ReasonCode,
    Severity,
    Verdict,
)
from app.evidence.org_registry import registry_tag  # pure module: no graph code (verifier-safe)
from app.policy.input import AncestryClaimInput, ArtifactInfo, EvaluationInput
from app.policy.licenses import normalize_license
from app.policy.profile import Policy
from app.version import ENGINE_VERSION

__all__ = ["EvaluationInputError", "evaluate", "sort_reasons"]

_SEV_RANK = {Severity.BLOCK: 0, Severity.UNKNOWN: 1, Severity.INFO: 2}
_INACCESSIBLE = {"gated", "private", "error"}
_UNAVAILABLE_GAPS = {"unavailable_source", "unparseable_source"}
# Bound claims that assert the subject IS a foundation root; with declared parents they contest the ancestry.
_ROOT_ASSERTIONS = {"attested_root", "pretraining_declared"}


def _root_asserting(f) -> bool:
    return f.assertion.value in _ROOT_ASSERTIONS and f.binding.value != "unbound"


def _accepts(rule, f) -> tuple[bool, str]:
    """POLICY_SPEC §4.3 general acceptance rule for one FoundationClaim → (accepted, reason when not)."""
    src = f.asserted_by.value
    if src not in rule.accepted_foundation_sources:
        return False, f"{src} is not an accepted foundation source under this policy"
    if f.binding.value == "unbound":
        return False, (f"{src} evidence is not bound to this exact revision (revision mismatch, unpinned document, "                       "missing hash or no citation from the pinned card)")
    if src == "org_attestation":
        reg, _ = registry_tag(f.basis)
        if reg != rule.organization_registry:  # D-035: registry-scoped organization attestations
            have = f"registry '{reg}'" if reg else "no named registry"
            want = (f"only registry '{rule.organization_registry}'" if rule.organization_registry
                    else "only untagged attestations (it names no organization registry)")
            return False, f"organization attestation from {have} is not accepted by this policy, which trusts {want}"
        return (f.assertion.value == "attested_root"), "organization attestation does not assert a root"
    if src == "publisher_documentation":
        if f.assertion.value in rule.accepted_publisher_assertions:
            return True, ""
        return False, (f"publisher assertion '{f.assertion.value}' is not accepted (accepted: "                       f"{', '.join(sorted(rule.accepted_publisher_assertions)) or 'none'})")
    return False, f"{src} cannot evidence a foundation root"
_GAP_KINDS: dict[ReasonCode, set[str]] = {
    ReasonCode.MISSING_LICENSE_EVIDENCE: {"missing_license"},
    ReasonCode.UNSUPPORTED_LICENSE_EXPRESSION: {"unsupported_license_expression", "unparseable_source"},
    ReasonCode.UNRESOLVED_PARENT: {"unresolved_parent"},
    ReasonCode.INACCESSIBLE_PARENT: {"unresolved_parent", "unavailable_source"},
    ReasonCode.UNDECLARED_ROOT: {"missing_parent_declaration"},
    ReasonCode.SOURCE_UNAVAILABLE: _UNAVAILABLE_GAPS,
    ReasonCode.TRAVERSAL_LIMIT: {"traversal_limit"},
    ReasonCode.CYCLE_DETECTED: {"cycle_detected"},
    ReasonCode.MISSING_SLOT_METADATA: {"missing_slot_metadata"},
}


class EvaluationInputError(ValueError):
    pass


def sort_reasons(reasons: list[Reason]) -> list[Reason]:
    return sorted(reasons, key=lambda r: (_SEV_RANK[r.severity], r.code.value, r.subject_id, r.rule_id, r.message))


@dataclass
class _Ctx:
    inp: EvaluationInput
    policy: Policy
    revs: dict = field(default_factory=dict)
    parents: dict = field(default_factory=lambda: defaultdict(list))  # child -> [AncestryClaimInput]
    lcs: dict = field(default_factory=lambda: defaultdict(list))
    fcs: dict = field(default_factory=lambda: defaultdict(list))
    gaps: dict = field(default_factory=lambda: defaultdict(list))
    repos: dict = field(default_factory=dict)
    depth: dict = field(default_factory=dict)
    ptr: dict = field(default_factory=dict)
    clean_ptr: dict = field(default_factory=dict)
    limited: dict = field(default_factory=dict)
    contested: set = field(default_factory=set)
    cycles: list = field(default_factory=list)
    scope_artifacts: list = field(default_factory=list)
    reasons: list = field(default_factory=list)
    evidence: set = field(default_factory=set)
    block_edges: set = field(default_factory=set)

    def path(self, node: str) -> list[str]:
        if node not in self.depth:
            return []
        ptr = self.clean_ptr if node in self.clean_ptr else self.ptr
        out = [node]
        while ptr[out[-1]] is not None:
            out.append(ptr[out[-1]])
        return out[::-1]

    def resolved_parents(self, node: str) -> list[str]:
        return sorted({c.parent_revision_id for c in self.parents[node] if c.parent_revision_id})

    def add(self, code: ReasonCode, rule_id: str, subject: str, message: str, *, evidence: list[str] | None = None,
            path: list[str] | None = None) -> None:
        gaps = sorted(g.id for g in self.gaps[subject] if g.kind in _GAP_KINDS.get(code, set()))
        self.reasons.append(Reason(
            code=code, severity=REASON_SEVERITY[code], rule_id=rule_id, subject_id=subject,
            evidence_ids=sorted(set(evidence or [])), gap_ids=gaps,
            path=path if path is not None else self.path(subject), message=message,
        ))


# ----------------------------------------------------------------------------- graph walk
def _index(ctx: _Ctx) -> None:
    inp = ctx.inp
    ctx.revs = {r.id: r for r in inp.revisions}
    if inp.target_revision_id not in ctx.revs:
        raise EvaluationInputError(f"target revision missing from input: {inp.target_revision_id}")
    for c in inp.ancestry_claims:
        ctx.parents[c.child_id].append(c)
    for c in inp.license_claims:
        ctx.lcs[c.subject_id].append(c)
    for c in inp.foundation_claims:
        ctx.fcs[c.subject_id].append(c)
    for g in inp.gaps:
        ctx.gaps[g.subject_id].append(g)
    ctx.repos = {r.repo_id: r for r in inp.repositories}
    ctx.contested = {n for n in ctx.parents if ctx.parents[n] and any(_root_asserting(f) for f in ctx.fcs.get(n, []))}
    target = inp.target_revision_id
    arts = [a for a in inp.artifacts if a.revision_id == target]
    if inp.slot and inp.slot.artifact_id:
        arts = [a for a in arts if a.id == inp.slot.artifact_id]
    ctx.scope_artifacts = arts


def _walk(ctx: _Ctx) -> None:
    tr = ctx.policy.traversal_rule
    frontier = set(ctx.inp.frontier_ids)
    t = ctx.inp.target_revision_id
    ctx.depth, ctx.ptr = {t: 0}, {t: None}
    queue = deque([t])
    while queue:
        n = queue.popleft()
        parents = ctx.resolved_parents(n)
        if not parents:
            continue
        if ctx.depth[n] >= tr.max_depth:
            ctx.limited[n] = f"depth limit {tr.max_depth} reached"
            continue
        for p in parents:
            if p in ctx.depth:
                continue
            if p not in ctx.revs:
                if n in frontier:
                    ctx.limited[n] = "evaluation input truncated by loader bounds"
                continue
            if len(ctx.depth) >= tr.max_nodes:
                ctx.limited[n] = f"node budget {tr.max_nodes} reached"
                continue
            ctx.depth[p] = ctx.depth[n] + 1
            ctx.ptr[p] = n
            queue.append(p)
    # Uncontested reachability (POLICY_SPEC §4.2): never expand a contested node.
    ctx.clean_ptr = {t: None}
    queue = deque([t])
    while queue:
        n = queue.popleft()
        if n in ctx.contested or ctx.depth[n] >= tr.max_depth:
            continue
        for p in ctx.resolved_parents(n):
            if p in ctx.depth and p not in ctx.clean_ptr:
                ctx.clean_ptr[p] = n
                queue.append(p)
    ctx.cycles = _cycles(ctx)


def _cycles(ctx: _Ctx) -> list[list[str]]:
    """Tarjan SCC (iterative) over the closure subgraph; returns one explicit cycle per cyclic SCC."""
    nodes = sorted(ctx.depth)
    succ = {n: [p for p in ctx.resolved_parents(n) if p in ctx.depth] for n in nodes}
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    on_stack: set[str] = set()
    stack: list[str] = []
    sccs: list[list[str]] = []
    counter = 0
    for root in nodes:
        if root in index:
            continue
        work = [(root, 0)]
        while work:
            v, i = work.pop()
            if i == 0:
                index[v] = low[v] = counter
                counter += 1
                stack.append(v)
                on_stack.add(v)
            recurse = False
            for j in range(i, len(succ[v])):
                w = succ[v][j]
                if w not in index:
                    work.append((v, j + 1))
                    work.append((w, 0))
                    recurse = True
                    break
                if w in on_stack:
                    low[v] = min(low[v], index[w])
            if recurse:
                continue
            if low[v] == index[v]:
                comp = []
                while True:
                    w = stack.pop()
                    on_stack.discard(w)
                    comp.append(w)
                    if w == v:
                        break
                if len(comp) > 1 or v in succ[v]:
                    sccs.append(sorted(comp))
            if work:
                parent = work[-1][0]
                low[parent] = min(low[parent], low[v])
    cycles = []
    for comp in sorted(sccs):
        members, start = set(comp), comp[0]
        prev = {start: None}
        q = deque([start])
        end = None
        while q and end is None:
            v = q.popleft()
            for w in succ[v]:
                if w == start:
                    end = v
                    break
                if w in members and w not in prev:
                    prev[w] = v
                    q.append(w)
        cyc = [start]
        v = end
        while v is not None and v != start:
            cyc.append(v)
            v = prev[v]
        cycles.append([start, *cyc[1:][::-1], start])
    return cycles


# ----------------------------------------------------------------------------- rules
def _license_rule(ctx: _Ctx) -> None:
    rule = ctx.policy.license_rule
    if rule is None:
        return
    rid = ctx.policy.rule_id(rule)
    table = ctx.policy.license_normalization
    target = ctx.inp.target_revision_id
    for n in sorted(ctx.depth):
        claims = list(ctx.lcs[n])
        if n == target:
            for a in ctx.scope_artifacts:
                claims += ctx.lcs[a.id]
        for c in claims:
            ctx.evidence.update(c.evidence_ids)
        allowed, not_allowed, unrecognized, denied = [], [], [], []
        for c in claims:
            norm = normalize_license(c.value_raw, table) if c.status != "unparseable" else None
            if norm is None or norm.status != "recognized":
                unrecognized.append(c)
            elif norm.key in rule.deny:
                denied.append((c, norm.key))
            elif norm.key in rule.allow:
                allowed.append((c, norm.key))
            else:
                not_allowed.append((c, norm.key))
        not_allowed_all = not_allowed + denied

        def ev(items: list) -> list[str]:
            return [e for it in items for e in (it[0] if isinstance(it, tuple) else it).evidence_ids]

        if denied:
            keys = sorted({k for _, k in denied})
            ctx.add(ReasonCode.DENIED_LICENSE, rid, n, f"{n} is asserted to be licensed {', '.join(keys)}, which "
                    "the policy explicitly denies.", evidence=ev(denied))
        elif not claims:
            ctx.add(ReasonCode.MISSING_LICENSE_EVIDENCE, rid, n, f"No license evidence was found for {n}.")
        elif allowed and not_allowed_all:
            a = sorted({k for _, k in allowed})
            b = sorted({k for _, k in not_allowed_all})
            ctx.add(ReasonCode.CONTRADICTORY_LICENSE_EVIDENCE, rid, n,
                    f"Sources disagree about {n}: allowed {', '.join(a)} vs not allowed {', '.join(b)}; "
                    "no source is privileged.", evidence=ev(allowed + not_allowed_all))
        elif unrecognized:
            raw = sorted({c.value_raw[:80] for c in unrecognized})
            ctx.add(ReasonCode.UNSUPPORTED_LICENSE_EXPRESSION, rid, n,
                    f"License value(s) {raw} for {n} are not recognized by table {table}.",
                    evidence=ev(unrecognized))
        elif not_allowed_all:
            keys = sorted({k for _, k in not_allowed_all})
            ctx.add(ReasonCode.LICENSE_NOT_ALLOWED, rid, n,
                    f"{n} is licensed {', '.join(keys)}, which is outside the policy allowlist.",
                    evidence=ev(not_allowed_all))


def _ancestry_rule(ctx: _Ctx) -> None:
    rule = ctx.policy.ancestry_rule
    frontier = set(ctx.inp.frontier_ids)
    for n in sorted(ctx.depth):
        for c in ctx.parents[n]:
            ctx.evidence.update(c.evidence_ids)
        for f in ctx.fcs[n]:
            ctx.evidence.update(f.evidence_ids)
    if rule is None:
        return
    rid = ctx.policy.rule_id(rule)
    for n in sorted(ctx.depth):
        claims: list[AncestryClaimInput] = ctx.parents[n]
        all_fc = ctx.fcs[n]
        verdicts = [(f, *_accepts(rule, f)) for f in all_fc]
        accepted = [f for f, ok, _ in verdicts if ok]
        derivation = [f for f in all_fc if f.assertion.value == "derivation_declared" and f.binding.value != "unbound"]
        unavailable = [g for g in ctx.gaps[n] if g.kind.value in _UNAVAILABLE_GAPS]
        if unavailable:
            ctx.add(ReasonCode.SOURCE_UNAVAILABLE, rid, n,
                    f"Ancestry/license sources for {n} could not be read; declared parents may be incomplete.")
        elif not claims:
            if accepted and derivation:
                ctx.add(ReasonCode.CONTRADICTORY_ANCESTRY_EVIDENCE, rid, n,
                        f"{n} has accepted foundation-root evidence but a bound publisher document declares it is "
                        "derived from another model; neither root status nor a parent is established.",
                        evidence=[e for f in accepted + derivation for e in f.evidence_ids])
            elif accepted:
                kinds = sorted({f"{f.asserted_by.value} ({f.assertion.value}, {f.binding.value})" for f in accepted})
                declared = any(f.asserted_by.value == "publisher_documentation" for f in accepted)
                illustrative = sorted({registry_tag(f.basis)[0] for f in accepted
                                       if f.asserted_by.value == "org_attestation" and registry_tag(f.basis)[1]})
                ctx.add(ReasonCode.FOUNDATION_ROOT_EVIDENCED, rid, n,
                        f"{n} is accepted as a foundation-model root by {', '.join(kinds)}"
                        + ("; publisher-declared origin, not an independent guarantee of training provenance"
                           if declared else "")
                        + (f"; ILLUSTRATIVE organization registry '{', '.join(illustrative)}': a fictional example "
                           "approval, not a genuine independent attestation" if illustrative else "")
                        + "; its own license and requirements are still checked.",
                        evidence=[e for f in accepted for e in f.evidence_ids])
            else:
                why = sorted({f"{f.asserted_by.value} ({f.assertion.value}, {f.binding.value}): {reason}"
                              for f, _, reason in verdicts})
                extra = f" Foundation evidence present but not accepted: {'; '.join(why)}." if why else ""
                ctx.add(ReasonCode.UNDECLARED_ROOT, rid, n,
                        f"{n} declares no parent and has no accepted foundation-root evidence; it is not assumed to "
                        f"be independent.{extra}", evidence=[e for f in all_fc for e in f.evidence_ids])
        elif any(_root_asserting(f) for f in all_fc):
            ctx.add(ReasonCode.CONTRADICTORY_ANCESTRY_EVIDENCE, rid, n,
                    f"{n} is claimed to be a foundation root but also declares {len(claims)} parent(s).",
                    evidence=[e for f in all_fc if _root_asserting(f) for e in f.evidence_ids]
                    + [e for c in claims for e in c.evidence_ids])
        for c in claims:
            p = c.parent_revision_id
            if p is None:
                repo = ctx.repos.get(c.parent_repo_id)
                status = repo.fetch_status if repo else "not_fetched"
                code = ReasonCode.INACCESSIBLE_PARENT if status in _INACCESSIBLE else ReasonCode.UNRESOLVED_PARENT
                ctx.add(code, rid, n, f"Declared parent {c.parent_repo_id} of {n} could not be resolved "
                        f"(repository status: {status}).", evidence=c.evidence_ids)
            elif p not in ctx.revs:
                if n not in ctx.limited and n not in frontier:
                    ctx.add(ReasonCode.UNRESOLVED_PARENT, rid, n, f"Parent revision {p} of {n} is absent from the "
                            "evaluation input.", evidence=c.evidence_ids)
            elif p in ctx.depth and c.parent_basis.value == "declared_repo_only":
                ctx.add(ReasonCode.PARENT_REVISION_NOT_PINNED_BY_SOURCE, rid, n,
                        f"{n} names parent {c.parent_repo_id} by repository only; resolved to the head observed at "
                        "fetch time.", evidence=c.evidence_ids)


def _traversal_rule(ctx: _Ctx) -> None:
    tr = ctx.policy.traversal_rule
    rid = ctx.policy.rule_id(tr)
    for n in sorted(ctx.limited):
        ctx.add(ReasonCode.TRAVERSAL_LIMIT, rid, n, f"Ancestry beyond {n} was not evaluated: {ctx.limited[n]}.")
    for cyc in ctx.cycles:
        ctx.add(ReasonCode.CYCLE_DETECTED, rid, cyc[0], f"DERIVED_FROM cycle: {' -> '.join(cyc)}.", path=cyc)


def _slot_rule(ctx: _Ctx) -> None:
    slot, rule = ctx.inp.slot, ctx.policy.slot_rule
    if slot is None or rule is None:
        return
    rid = ctx.policy.rule_id(rule)
    t = ctx.inp.target_revision_id
    rev = ctx.revs[t]

    def check(name: str, present: bool, ok: bool, detail: str) -> None:
        if not present:
            ctx.add(ReasonCode.MISSING_SLOT_METADATA, rid, t, f"Slot requirement '{name}' cannot be checked: {detail}.")
        elif not ok:
            ctx.add(ReasonCode.SLOT_REQUIREMENT_VIOLATED, rid, t, f"Slot requirement '{name}' violated: {detail}.")

    if slot.task:
        check("task", rev.pipeline_tag is not None, rev.pipeline_tag == slot.task,
              f"required {slot.task}, revision declares {rev.pipeline_tag}")
    if slot.allowed_architectures:
        check("allowed_architectures", rev.architecture is not None,
              rev.architecture in slot.allowed_architectures,
              f"allowed {sorted(slot.allowed_architectures)}, revision architecture {rev.architecture}")
    if slot.max_params:
        check("max_params", rev.param_count is not None,
              rev.param_count is not None and rev.param_count <= slot.max_params,
              f"max {slot.max_params}, revision has {rev.param_count} (source: {rev.param_count_source})")
    if slot.allowed_formats:
        arts: list[ArtifactInfo] = ctx.scope_artifacts
        formats = sorted({a.format for a in arts})
        allowed = set(slot.allowed_formats)
        if not arts:
            check("allowed_formats", False, False, "no artifact in scope for the slot")
        elif all(f in allowed for f in formats):
            pass
        elif not any(f in allowed for f in formats):
            check("allowed_formats", True, False, f"allowed {sorted(allowed)}, artifact format(s) {formats}")
        else:
            check("allowed_formats", False, False,
                  f"slot pins no artifact and the revision mixes formats {formats}")


def _downgrade_contested(ctx: _Ctx) -> None:
    target = ctx.inp.target_revision_id
    out = []
    for r in ctx.reasons:
        if r.severity is Severity.BLOCK and r.subject_id != target and r.subject_id not in ctx.clean_ptr:
            out.append(Reason(
                code=ReasonCode.CONTRADICTORY_ANCESTRY_EVIDENCE, severity=Severity.UNKNOWN, rule_id=r.rule_id,
                subject_id=r.subject_id, evidence_ids=r.evidence_ids, gap_ids=r.gap_ids, path=r.path,
                message=f"{r.code.value} at {r.subject_id} is not established: every path from the target passes "
                        f"through contested ancestry. Original finding: {r.message}",
            ))
        else:
            out.append(r)
    ctx.reasons = out


def _support(ctx: _Ctx, subject: str) -> tuple[set[tuple[str, str]], int | None]:
    """Uncontested ancestry edges on ANY route target → subject, and the number of such routes (None if cyclic)."""
    tr = ctx.policy.traversal_rule
    fwd = set(ctx.clean_ptr)
    rev: dict[str, list[str]] = defaultdict(list)
    for a in fwd:
        if a in ctx.contested or ctx.depth[a] >= tr.max_depth:
            continue
        for b in ctx.resolved_parents(a):
            if b in ctx.depth:
                rev[b].append(a)
    back, queue = {subject}, deque([subject])
    while queue:
        for a in rev[queue.popleft()]:
            if a not in back:
                back.add(a)
                queue.append(a)
    edges = {(a, b) for b in back for a in rev[b] if a in back or a in fwd}
    edges = {(a, b) for a, b in edges if a in back}
    memo: dict[str, int] = {}
    visiting: set[str] = set()

    def count(n: str) -> int | None:
        if n == ctx.inp.target_revision_id:
            return 1
        if n in memo:
            return memo[n]
        if n in visiting:
            return None
        visiting.add(n)
        total = 0
        for a in rev[n]:
            if a in back:
                c = count(a)
                if c is None:
                    return None
                total += c
        visiting.discard(n)
        memo[n] = total
        return total

    return edges, count(subject)


def _annotate_routes(ctx: _Ctx) -> None:
    """BLOCK findings on ancestors: mark every supporting edge and state how many declared routes support them."""
    out = []
    for r in ctx.reasons:
        if r.severity is Severity.BLOCK and r.subject_id != ctx.inp.target_revision_id and r.subject_id in ctx.depth:
            edges, routes = _support(ctx, r.subject_id)
            ctx.block_edges |= edges
            n = "an undetermined number of" if routes is None else str(routes)
            r = r.model_copy(update={"message": f"{r.message} Supported by {n} declared ancestry route(s) from the "
                                                f"target; the shortest is cited."})
        out.append(r)
    ctx.reasons = out


def _dedupe(reasons: list[Reason]) -> list[Reason]:
    merged: dict[tuple, Reason] = {}
    for r in reasons:
        key = (r.code, r.rule_id, r.subject_id, r.message, tuple(r.path))
        if key in merged:
            m = merged[key]
            merged[key] = m.model_copy(update={"evidence_ids": sorted({*m.evidence_ids, *r.evidence_ids}),
                                               "gap_ids": sorted({*m.gap_ids, *r.gap_ids})})
        else:
            merged[key] = r
    return list(merged.values())


# ----------------------------------------------------------------------------- result
def _lineage(ctx: _Ctx, reasons: list[Reason]) -> LineageGraph:
    worst: dict[str, Severity] = {}
    for r in reasons:
        if r.severity is not Severity.INFO and (r.subject_id not in worst
                                                or _SEV_RANK[r.severity] < _SEV_RANK[worst[r.subject_id]]):
            worst[r.subject_id] = r.severity
    block_edges = set(ctx.block_edges) | {
        (a, b) for r in reasons if r.severity is Severity.BLOCK for a, b in zip(r.path, r.path[1:])}
    nodes, edges = [], []
    for n in sorted(ctx.depth):
        rev = ctx.revs[n]
        nodes.append(LineageNode(id=n, label="ModelRevision", props={
            "repo_id": rev.repo_id, "revision_sha": rev.revision_sha, "depth": ctx.depth[n],
            "status": worst[n].value if n in worst else "PASS", "synthetic": rev.synthetic,
            "licenses": sorted({c.value_raw for c in ctx.lcs[n]}),
            "foundation_claims": sorted({f.asserted_by.value for f in ctx.fcs[n]}),
            "contested": n in ctx.contested, "target": n == ctx.inp.target_revision_id,
        }))
        pairs: dict[str, list[AncestryClaimInput]] = defaultdict(list)
        for c in ctx.parents[n]:
            if c.parent_revision_id and c.parent_revision_id in ctx.depth:
                pairs[c.parent_revision_id].append(c)
            elif c.parent_revision_id is None:
                repo = ctx.repos.get(c.parent_repo_id)
                rnode = f"hf:{c.parent_repo_id}"
                if all(x.id != rnode for x in nodes):
                    nodes.append(LineageNode(id=rnode, label="ModelRepository", props={
                        "repo_id": c.parent_repo_id, "fetch_status": repo.fetch_status if repo else "not_fetched",
                        "status": "UNKNOWN"}))
                edges.append(LineageEdge(source=n, target=rnode, type="DECLARES_PARENT", props={
                    "relation": c.relation.value, "claim_ids": [c.id], "resolved": False}))
        for p, cs in sorted(pairs.items()):
            edges.append(LineageEdge(source=n, target=p, type="DERIVED_FROM", props={
                "relation": min({c.relation.value for c in cs}),
                "claim_ids": sorted(c.id for c in cs), "contested": n in ctx.contested,
                "violation_path": (n, p) in block_edges,
            }))
        for g in sorted(ctx.gaps[n], key=lambda g: g.id):
            nodes.append(LineageNode(id=g.id, label="EvidenceGap", props={"kind": g.kind.value, "detail": g.detail}))
            edges.append(LineageEdge(source=n, target=g.id, type="HAS_GAP"))
    return LineageGraph(nodes=sorted(nodes, key=lambda x: x.id),
                        edges=sorted(edges, key=lambda e: (e.source, e.target, e.type)),
                        truncated=bool(ctx.limited))


def evaluate(inp: EvaluationInput, policy: Policy, *, kind: str = "audit") -> AuditResult:
    inp = inp.normalized()
    ctx = _Ctx(inp=inp, policy=policy)
    _index(ctx)
    _walk(ctx)
    _license_rule(ctx)
    _ancestry_rule(ctx)
    _traversal_rule(ctx)
    _slot_rule(ctx)
    _downgrade_contested(ctx)
    _annotate_routes(ctx)
    reasons = sort_reasons(_dedupe(ctx.reasons))
    sev = {r.severity for r in reasons}
    verdict = Verdict.BLOCK if Severity.BLOCK in sev else Verdict.UNKNOWN if Severity.UNKNOWN in sev else Verdict.PASS

    t = inp.target_revision_id
    gaps: list[EvidenceGap] = sorted(
        (g for s in [*ctx.depth, *(a.id for a in ctx.scope_artifacts)] for g in ctx.gaps[s]), key=lambda g: g.id)
    evidence = sorted(ctx.evidence)
    ev_set = sha256_hex("\n".join(evidence))
    slot = inp.slot
    subject = AuditSubject(revision_id=t, application_id=slot.application_id if slot else None,
                           slot_id=slot.id if slot else None,
                           artifact_ids=sorted(a.id for a in ctx.scope_artifacts))
    synthetic = any(ctx.revs[n].synthetic for n in ctx.depth) or any(a.synthetic for a in ctx.scope_artifacts)
    decision_id = stable_id("dec", kind, t, subject.slot_id, policy.id, policy.sha256, inp.sha256(), ENGINE_VERSION)
    return AuditResult(
        decision_id=decision_id, verdict=verdict, approved=verdict is Verdict.PASS, subject=subject,
        policy_id=policy.id, reasons=reasons, gaps=gaps, lineage=_lineage(ctx, reasons), evidence_ids=evidence,
        engine_version=ENGINE_VERSION, evidence_set_sha256=ev_set, synthetic=synthetic,
    )
