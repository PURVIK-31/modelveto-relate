/* eslint-disable react-refresh/only-export-components -- pure helpers are co-located for unit tests */
import { useMemo, useState } from "react";
import type {
  CandidateStatus,
  FailedConstraint,
  PolicySummary,
  Reason,
  ReplacementCandidate,
  Verdict,
} from "../contracts/models";
import { StatusBadge } from "./StatusBadge";

export const NO_COMPLIANT_SENTENCE = "No compliant replacement found under this policy.";
export const ILLUSTRATIVE_BANNER_TEXT =
  "Illustrative organization registry — fictional ACME approvals; not genuine independent attestations";

export const CONSTRAINT_LABELS: Record<FailedConstraint, string> = {
  licensing_policy: "License not allowed by policy",
  missing_foundation_evidence: "No accepted foundation evidence for the root model",
  incomplete_ancestry: "Ancestry is incomplete",
  unresolved_license_evidence: "License evidence is missing or unresolved",
  missing_requirement_metadata: "Requirement metadata is missing",
  incompatible_task: "Task is incompatible with the slot",
  incompatible_architecture: "Architecture is incompatible with the slot",
  parameter_limit: "Exceeds the slot's parameter limit",
  artifact_format: "Artifact format is not accepted by the slot",
  slot_requirement: "Slot requirement not met",
  other: "Other policy reason",
};

export function constraintLabel(c: string): string {
  return CONSTRAINT_LABELS[c as FailedConstraint] ?? c.replace(/_/g, " ");
}

/** Grouping follows the verdict. The backend derives `status` from the verdict too; if the two ever disagree the
 *  verdict wins, so an UNKNOWN or BLOCK candidate can never be shown as approved. */
export function candidateStatus(c: ReplacementCandidate): CandidateStatus {
  return c.verdict === "PASS" ? "approved" : c.verdict === "BLOCK" ? "rejected" : "requires_review";
}

export function formatParams(n: number | null | undefined): string {
  if (n === null || n === undefined) return "unknown";
  if (n >= 1e9) return `${+(n / 1e9).toFixed(2)}B`;
  if (n >= 1e6) return `${+(n / 1e6).toFixed(1)}M`;
  return String(n);
}

export function isIllustrativePolicy(p: PolicySummary | undefined | null, id?: string): boolean {
  if (p?.organization_registry?.illustrative === true) return true;
  return (p?.id ?? id ?? "").includes("acme-illustrative");
}

export const BUDGETS = [
  { id: "all", label: "Any size", test: () => true },
  { id: "le0.5", label: "≤0.5B", test: (n: number) => n <= 0.5e9 },
  { id: "0.5-2", label: "0.5–2B", test: (n: number) => n > 0.5e9 && n <= 2e9 },
  { id: "2-4", label: "2–4B", test: (n: number) => n > 2e9 && n <= 4e9 },
  { id: "4-8", label: "4–8B", test: (n: number) => n > 4e9 && n <= 8e9 },
  { id: "gt8", label: ">8B", test: (n: number) => n > 8e9 },
] as const;

const EVIDENCE_GROUP = [
  "missing_foundation_evidence",
  "incomplete_ancestry",
  "unresolved_license_evidence",
  "missing_requirement_metadata",
];
const COMPAT_GROUP = ["incompatible_architecture", "incompatible_task", "artifact_format", "slot_requirement"];

/** One-line diagnosis from backend-supplied failed_constraints; never invents a verdict. */
export function diagnose(cands: ReplacementCandidate[]): string {
  const counts = { evidence: 0, compat: 0, params: 0, license: 0 };
  for (const c of cands) {
    const f = c.failed_constraints ?? [];
    if (f.some((x) => EVIDENCE_GROUP.includes(x))) counts.evidence++;
    if (f.some((x) => COMPAT_GROUP.includes(x))) counts.compat++;
    if (f.includes("parameter_limit")) counts.params++;
    if (f.includes("licensing_policy")) counts.license++;
  }
  const top = (Object.entries(counts) as Array<[keyof typeof counts, number]>).sort((a, b) => b[1] - a[1])[0];
  if (!top || top[1] === 0) return "Diagnosis: the backend did not categorize why these candidates were not approved.";
  const text = {
    evidence:
      "insufficient evidence (missing foundation, ancestry, license or requirement evidence), not a proven violation",
    compat: "incompatible architecture, task or artifact format",
    params: "parameter limits exceeded",
    license: "licensing policy",
  }[top[0]];
  return `Diagnosis: the main obstacle is ${text}.`;
}

function Chips({ items }: { items: string[] | undefined }) {
  if (!items || items.length === 0) return null;
  return (
    <ul aria-label="Failed constraints" className="mt-1 flex flex-wrap gap-1">
      {items.map((c) => (
        <li key={c} className="rounded-md bg-raised px-1.5 py-0.5 text-[11px] text-ink-2 ring-1 ring-line-strong ring-inset">
          {constraintLabel(c)}
        </li>
      ))}
    </ul>
  );
}

export function IllustrativeBanner({ policy }: { policy: PolicySummary | undefined }) {
  const reg = policy?.organization_registry;
  return (
    <div
      role="note"
      data-testid="illustrative-banner"
      className="mb-5 rounded-xl border border-unknown/40 bg-unknown-soft px-4 py-3 text-[14px] text-ink"
    >
      <p className="font-medium">{ILLUSTRATIVE_BANNER_TEXT}</p>
      {reg?.notice && <p className="mt-1 text-[13px] text-ink-2">{reg.notice}</p>}
    </div>
  );
}

/** What establishes a foundation root, derived from the policy summary only. */
export function foundationBasis(p: PolicySummary): string {
  const reg = p.organization_registry;
  if (reg) {
    return reg.illustrative === true || isIllustrativePolicy(p)
      ? `${reg.organization} ILLUSTRATIVE registry only (fictional approvals)`
      : `Organization attestations from the ${reg.organization} registry only`;
  }
  // Derived from the policy's own ancestry rule (GET /api/policies), never from its name.
  const sources = p.accepted_foundation_sources ?? [];
  const org = sources.includes("org_attestation");
  const pub = sources.includes("publisher_documentation");
  if (org && pub)
    return "Organization attestations, or bound publisher documentation (publisher-declared, not independent proof)";
  if (pub) return "Bound publisher documentation only (publisher-declared, not independent proof)";
  if (org) return "Organization attestations only";
  return "Not stated by the policy summary";
}

export function PolicyComparison({ policies, selectedId }: { policies: PolicySummary[]; selectedId: string }) {
  if (policies.length === 0) return null;
  return (
    <details className="mb-5 rounded-xl border border-line bg-white px-4 py-3 text-[14px]" data-testid="policy-comparison">
      <summary className="cursor-pointer text-ink">Compare policies: what establishes a foundation root</summary>
      <table className="mt-3 w-full border-collapse text-left text-[13px]">
        <caption className="sr-only">Foundation-root evidence accepted by each policy</caption>
        <thead>
          <tr className="text-xs text-ink-3">
            <th scope="col" className="py-1 pr-3 font-normal">Policy</th>
            <th scope="col" className="py-1 font-normal">Foundation root established by</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {policies.map((p) => (
            <tr key={p.id}>
              <th scope="row" className="py-2 pr-3 align-top font-medium text-ink">
                {p.name}
                {p.id === selectedId && <span className="ml-1 text-xs font-normal text-ink-3">(selected)</span>}
              </th>
              <td className="py-2 text-ink-2">{foundationBasis(p)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-2 text-xs text-ink-3">
        Registered policies accept different foundation evidence. Switching policy is your choice; it is never done automatically.
      </p>
    </details>
  );
}

export interface FoundationSource {
  kind: "publisher" | "org" | "illustrative";
  label: string;
}

export function foundationSource(reason: Pick<Reason, "code" | "message">): FoundationSource | null {
  if (reason.code !== "FOUNDATION_ROOT_EVIDENCED") return null;
  const m = reason.message;
  if (/ILLUSTRATIVE/.test(m)) return { kind: "illustrative", label: "ILLUSTRATIVE organization registry (fictional ACME)" };
  if (/org_attestation/.test(m)) return { kind: "org", label: "Organization attestation" };
  if (/publisher_documentation/.test(m)) return { kind: "publisher", label: "Publisher-declared documentation" };
  return null;
}

export function ReasonAnnotation({ reason }: { reason: Reason }) {
  const src = foundationSource(reason);
  if (src) {
    const tone =
      src.kind === "publisher" ? "bg-sky-soft text-sky-ink" : src.kind === "illustrative" ? "bg-unknown-soft text-unknown" : "bg-pass-soft text-pass";
    return (
      <p className="mt-1.5 text-xs" data-testid="foundation-source">
        <span className="text-ink-3">Evidence source: </span>
        <span className={`rounded-md px-1.5 py-0.5 font-medium ${tone}`}>{src.label}</span>
        {src.kind === "publisher" && <span className="text-ink-3"> · declared by the publisher, not independently verified</span>}
      </p>
    );
  }
  if (reason.code === "UNDECLARED_ROOT") {
    return (
      <p className="mt-1.5 max-w-[72ch] text-[13px] leading-relaxed text-ink-2" data-testid="undeclared-root-note">
        This model&apos;s lineage ends at a root with no foundation evidence accepted by the selected policy. It would be resolved by
        publisher documentation bound to the exact revision (accepted only by the publisher-documented-origin policy) or by an
        organization attestation.
      </p>
    );
  }
  return null;
}

const GROUPS: Array<{ status: CandidateStatus; title: string; note: string }> = [
  { status: "approved", title: "Approved under this policy", note: "Verdict PASS" },
  { status: "requires_review", title: "Requires further review — not approved", note: "Verdict UNKNOWN: evidence is missing or unresolved" },
  { status: "rejected", title: "Rejected", note: "Verdict BLOCK" },
];

interface CandidateGroupsProps {
  candidates: ReplacementCandidate[];
  renderAction: (c: ReplacementCandidate) => React.ReactNode;
  isSimulated: (c: ReplacementCandidate) => boolean;
  parseName: (revisionId: string) => { name: string };
  requirementKeys: string[];
  requirementLabel: (k: string) => string;
  renderCheck: (v: Verdict | undefined) => React.ReactNode;
}

const selectClass = "h-9 rounded-lg border border-line-strong bg-white px-2 text-[13px] text-ink focus-visible:border-sky";

export function CandidateGroups(props: CandidateGroupsProps) {
  const { candidates } = props;
  const [status, setStatus] = useState<"all" | CandidateStatus>("all");
  const [arch, setArch] = useState("all");
  const [budget, setBudget] = useState<(typeof BUDGETS)[number]["id"]>("all");

  const archs = useMemo(
    () => Array.from(new Set(candidates.map((c) => c.architecture).filter((a): a is string => !!a))).sort(),
    [candidates],
  );
  const budgetDef = BUDGETS.find((b) => b.id === budget) ?? BUDGETS[0];
  const filtered = candidates.filter((c) => {
    if (status !== "all" && candidateStatus(c) !== status) return false;
    if (arch !== "all" && c.architecture !== arch) return false;
    if (budget !== "all") {
      if (c.parameter_count === null || c.parameter_count === undefined) return false;
      if (!budgetDef.test(c.parameter_count)) return false;
    }
    return true;
  });
  const hasApproved = candidates.some((c) => candidateStatus(c) === "approved");
  const closest = candidates.filter((c) => candidateStatus(c) !== "approved").slice(0, 3);

  return (
    <div>
      {!hasApproved && (
        <div role="alert" aria-live="polite" data-testid="no-compliant" className="mx-6 mb-4 rounded-xl border border-line-strong bg-raised px-4 py-3">
          <p className="text-[16px] font-medium text-ink">{NO_COMPLIANT_SENTENCE}</p>
          <p className="mt-1 text-[13px] text-ink-2">{diagnose(candidates)}</p>
          <p className="mt-3 text-xs text-ink-3">Closest candidates, none of them approved</p>
          <ul aria-label="Closest candidates" className="mt-1 space-y-2">
            {closest.map((c) => (
              <li key={c.revision_id} className="text-[13px] text-ink">
                <span className="font-mono text-xs">{c.revision_id}</span>
                <span className="ml-2 text-ink-3">{candidateStatus(c) === "requires_review" ? "requires further review" : "rejected"}</span>
                <Chips items={c.failed_constraints} />
              </li>
            ))}
          </ul>
        </div>
      )}

      <fieldset className="mx-6 mb-4 flex flex-wrap gap-3 border-0 p-0">
        <legend className="sr-only">Filter candidates</legend>
        <label className="text-xs text-ink-3">
          <span className="mb-1 block">Status</span>
          <select aria-label="Filter by status" className={selectClass} value={status} onChange={(e) => setStatus(e.target.value as typeof status)}>
            <option value="all">All statuses</option>
            <option value="approved">Approved</option>
            <option value="requires_review">Requires review</option>
            <option value="rejected">Rejected</option>
          </select>
        </label>
        <label className="text-xs text-ink-3">
          <span className="mb-1 block">Architecture</span>
          <select aria-label="Filter by architecture" className={selectClass} value={arch} onChange={(e) => setArch(e.target.value)}>
            <option value="all">All architectures</option>
            {archs.map((a) => (
              <option key={a} value={a}>{a}</option>
            ))}
          </select>
        </label>
        <label className="text-xs text-ink-3">
          <span className="mb-1 block">Parameter budget</span>
          <select aria-label="Filter by parameter budget" className={selectClass} value={budget} onChange={(e) => setBudget(e.target.value as typeof budget)}>
            {BUDGETS.map((b) => (
              <option key={b.id} value={b.id}>{b.label}</option>
            ))}
          </select>
        </label>
        <p aria-live="polite" className="self-end pb-2 text-xs text-ink-3" data-testid="filter-count">
          Showing {filtered.length} of {candidates.length}
        </p>
      </fieldset>

      {GROUPS.map((g) => {
        const rows = filtered.filter((c) => candidateStatus(c) === g.status);
        if (rows.length === 0) return null;
        return (
          <section key={g.status} aria-label={g.title} data-testid={`group-${g.status}`} className="mb-4">
            <h3 className="px-6 py-2 text-[14px] font-medium text-ink">
              {g.title} <span className="tabular text-ink-3">{rows.length}</span>
              <span className="ml-2 text-xs font-normal text-ink-3">{g.note}</span>
            </h3>
            <div className="relative overflow-x-auto">
              {/* Below `sm` each row is a 3-column grid (rank · candidate · verdict, action underneath) so the verdict badge
                  is never clipped by horizontal scroll on phones; from `sm` up it is the unchanged table. */}
              <table className="block w-full border-collapse text-left text-[14px] sm:table md:min-w-[820px]">
                <thead className="hidden sm:table-header-group">
                  <tr className="border-y border-line bg-raised/60 text-xs text-ink-3">
                    <th scope="col" className="w-12 px-4 py-2 font-normal sm:px-6">Rank</th>
                    <th scope="col" className="px-3 py-2 font-normal">Candidate</th>
                    <th scope="col" className="px-3 py-2 font-normal">Verdict</th>
                    {props.requirementKeys.map((k) => (
                      <th key={k} scope="col" className="hidden px-2 py-2 text-center font-normal md:table-cell" title={k}>
                        {props.requirementLabel(k)}
                      </th>
                    ))}
                    <th scope="col" className="px-6 py-2 text-right font-normal"><span className="sr-only">Action</span></th>
                  </tr>
                </thead>
                <tbody className="block divide-y divide-line sm:table-row-group">
                  {rows.map((cand) => {
                    const rev = props.parseName(cand.revision_id);
                    return (
                      <tr
                        key={cand.revision_id}
                        data-testid={`candidate-row-${cand.rank}`}
                        className={`grid grid-cols-[2.5rem_minmax(0,1fr)_auto] items-start sm:table-row ${props.isSimulated(cand) ? "bg-sky-soft/60" : "hover:bg-raised/50"}`}
                      >
                        <td className="tabular py-3 pl-4 text-ink-3 sm:px-6">{cand.rank}</td>
                        <td className="min-w-0 px-3 py-3 sm:max-w-[420px]" title={cand.revision_id}>
                          <p className="truncate text-ink">{rev.name}</p>
                          <p className="truncate font-mono text-[11px] text-ink-3">{cand.revision_id}</p>
                          <p className="mt-0.5 text-xs text-ink-2">
                            {formatParams(cand.parameter_count)} params · {cand.architecture ?? "architecture unknown"} · {cand.task ?? "task unknown"}
                          </p>
                          <Chips items={cand.failed_constraints} />
                        </td>
                        <td className="py-3 pr-4 sm:px-3"><StatusBadge verdict={cand.verdict} size="sm" /></td>
                        {props.requirementKeys.map((k) => (
                          <td key={k} className="hidden px-2 py-3 text-center md:table-cell">{props.renderCheck(cand.requirement_checks[k])}</td>
                        ))}
                        <td className="col-span-2 col-start-2 px-3 pb-3 sm:px-6 sm:py-3 sm:text-right">{props.renderAction(cand)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>
        );
      })}
      {filtered.length === 0 && <p className="px-6 pb-4 text-[14px] text-ink-2">No candidates match the selected filters.</p>}
    </div>
  );
}
