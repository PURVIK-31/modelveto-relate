import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { PolicySummary, ReplacementCandidate } from "../../contracts/models";
import {
  CandidateGroups,
  IllustrativeBanner,
  NO_COMPLIANT_SENTENCE,
  PolicyComparison,
  ReasonAnnotation,
  foundationBasis,
  isIllustrativePolicy,
} from "../ReplacementPanels";

// SYNTHETIC FIXTURES: invented revisions and policies, not real backend data.
const base = { requirement_checks: {}, reasons: [], compatibility_note: "SYNTHETIC" };
const cand = (id: string, rank: number, o: Partial<ReplacementCandidate>): ReplacementCandidate => ({
  revision_id: `rev:synthetic/${id}@aaaa`,
  rank,
  verdict: "UNKNOWN",
  ...base,
  ...o,
});
const UNKNOWN_C = cand("unk", 1, {
  verdict: "UNKNOWN", status: "requires_review", failed_constraints: ["missing_foundation_evidence"],
  parameter_count: 1.7e9, architecture: "llama", task: "text-generation",
});
const BLOCK_C = cand("blk", 2, {
  verdict: "BLOCK", status: "rejected", failed_constraints: ["incompatible_architecture", "parameter_limit"],
  parameter_count: 9e9, architecture: "qwen2", task: "text-generation",
});
const PASS_C = cand("ok", 1, { verdict: "PASS", status: "approved", failed_constraints: [], parameter_count: 3e9, architecture: "llama", task: "text-generation" });

const renderGroups = (c: ReplacementCandidate[]) =>
  render(
    <CandidateGroups
      candidates={c}
      renderAction={() => null}
      isSimulated={() => false}
      parseName={(id) => ({ name: id, owner: "o", sha: "s" })}
      requirementKeys={[]}
      requirementLabel={(k) => k}
      renderCheck={() => null}
    />,
  );

const ACME: PolicySummary = {
  id: "policy:acme-illustrative-strict@1", name: "acme-illustrative-strict", version: 1, sha256: "x", description: "SYNTHETIC",
  organization_registry: { id: "acme-illustrative", organization: "ACME Corp", illustrative: true, notice: "Fictional registry notice", authority: "a", effective_date: "2026-01-01", sha256: "y" },
  accepted_foundation_sources: ["org_attestation"],
};
const STRICT: PolicySummary = { id: "policy:strict-permissive@1", name: "strict-permissive", version: 1, sha256: "x", description: "", accepted_foundation_sources: ["org_attestation"] };
const PUB: PolicySummary = { id: "policy:publisher-documented-origin@1", name: "publisher-documented-origin", version: 1, sha256: "x", description: "", accepted_foundation_sources: ["org_attestation", "publisher_documentation"] };
// A policy whose NAME mentions "publisher" but whose rule accepts only org attestations: text must follow the rule.
const MISLEADING_NAME: PolicySummary = { id: "policy:publisher-lookalike@1", name: "publisher-lookalike", version: 1, sha256: "x", description: "", accepted_foundation_sources: ["org_attestation"] };

describe("candidate groups", () => {
  it("shows the exact no-compliant sentence and closest candidates with failed constraints", () => {
    renderGroups([UNKNOWN_C, BLOCK_C]);
    const alert = screen.getByTestId("no-compliant");
    expect(alert).toHaveAttribute("role", "alert");
    expect(within(alert).getByText(NO_COMPLIANT_SENTENCE)).toBeInTheDocument();
    expect(NO_COMPLIANT_SENTENCE).toBe("No compliant replacement found under this policy.");
    expect(within(alert).getByText(/^Diagnosis: .*insufficient evidence/)).toBeInTheDocument();
    expect(within(alert).getAllByText("No accepted foundation evidence for the root model").length).toBeGreaterThan(0);
    expect(within(alert).getByText("Exceeds the slot's parameter limit")).toBeInTheDocument();
  });

  it("puts UNKNOWN under requires further review and never as approved", () => {
    renderGroups([UNKNOWN_C, BLOCK_C]);
    expect(screen.queryByTestId("group-approved")).toBeNull();
    const review = screen.getByTestId("group-requires_review");
    expect(within(review).getByRole("heading", { name: /Requires further review — not approved/ })).toBeInTheDocument();
    expect(review.textContent).toContain("1.7B params");
    expect(review.textContent).not.toMatch(/Approved under this policy/);
    expect(screen.getByTestId("group-rejected")).toBeInTheDocument();
  });

  it("omits the no-compliant state when a PASS candidate exists", () => {
    renderGroups([PASS_C, UNKNOWN_C]);
    expect(screen.queryByTestId("no-compliant")).toBeNull();
    expect(screen.getByTestId("group-approved")).toBeInTheDocument();
  });

  it("filters by status, architecture and parameter budget", () => {
    renderGroups([PASS_C, UNKNOWN_C, BLOCK_C]);
    fireEvent.change(screen.getByLabelText("Filter by status"), { target: { value: "rejected" } });
    expect(screen.getByTestId("filter-count")).toHaveTextContent("Showing 1 of 3");
    fireEvent.change(screen.getByLabelText("Filter by status"), { target: { value: "all" } });
    fireEvent.change(screen.getByLabelText("Filter by architecture"), { target: { value: "llama" } });
    expect(screen.getByTestId("filter-count")).toHaveTextContent("Showing 2 of 3");
    fireEvent.change(screen.getByLabelText("Filter by parameter budget"), { target: { value: "0.5-2" } });
    expect(screen.getByTestId("filter-count")).toHaveTextContent("Showing 1 of 3");
    expect(screen.getByTestId("group-requires_review")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Filter by parameter budget"), { target: { value: "gt8" } });
    expect(screen.getByText("No candidates match the selected filters.")).toBeInTheDocument();
  });
});

describe("candidate presentation invariants", () => {
  const rankCells = (group: HTMLElement) =>
    within(group).getAllByRole("row").slice(1).map((r) => r.querySelector("td")?.textContent ?? "");

  it("keeps the backend's order inside each group (no client-side re-ranking)", () => {
    // Expected: rows appear exactly in input order, even when that order is not numeric by rank.
    const a = cand("a", 2, { verdict: "PASS", status: "approved", parameter_count: 9e9 });
    const b = cand("b", 1, { verdict: "PASS", status: "approved", parameter_count: 1e8 });
    const c = cand("c", 3, { verdict: "PASS", status: "approved", parameter_count: 5e8 });
    renderGroups([a, b, c]);
    expect(rankCells(screen.getByTestId("group-approved"))).toEqual(["2", "1", "3"]);
  });

  it("never groups a non-PASS verdict as approved, even if a status field claims it", () => {
    const inconsistent = cand("x", 1, { verdict: "UNKNOWN", status: "approved" });
    const blocked = cand("y", 2, { verdict: "BLOCK", status: "approved" });
    renderGroups([inconsistent, blocked]);
    expect(screen.queryByTestId("group-approved")).toBeNull();
    expect(screen.getByTestId("no-compliant")).toBeInTheDocument();
    expect(within(screen.getByTestId("group-requires_review")).getAllByText("rev:synthetic/x@aaaa").length).toBeGreaterThan(0);
    expect(within(screen.getByTestId("group-rejected")).getAllByText("rev:synthetic/y@aaaa").length).toBeGreaterThan(0);
  });

  it("separates approved, requires-review and rejected into distinct labelled sections, each row with its own verdict badge", () => {
    renderGroups([PASS_C, UNKNOWN_C, BLOCK_C]);
    const groups = ["approved", "requires_review", "rejected"].map((g) => screen.getByTestId(`group-${g}`));
    expect(groups.map((g) => g.getAttribute("aria-label"))).toEqual([
      "Approved under this policy",
      "Requires further review — not approved",
      "Rejected",
    ]);
    expect(within(groups[0]).getByRole("status", { name: /^PASS:/ })).toBeInTheDocument();
    expect(within(groups[1]).getByRole("status", { name: /^UNKNOWN:/ })).toBeInTheDocument();
    expect(within(groups[2]).getByRole("status", { name: /^BLOCK:/ })).toBeInTheDocument();
    // Each row renders the verdict badge in the same row as the candidate (mobile layout stacks, never drops it).
    for (const g of groups) {
      for (const row of within(g).getAllByRole("row").slice(1)) {
        expect(within(row).getAllByRole("status")).toHaveLength(1);
      }
    }
  });

  it("policy comparison only marks the selected policy and offers no control that changes it", () => {
    render(<PolicyComparison policies={[STRICT, PUB, ACME]} selectedId={PUB.id} />);
    const cmp = screen.getByTestId("policy-comparison");
    expect(within(cmp).getAllByText("(selected)")).toHaveLength(1);
    expect(within(cmp).getByRole("rowheader", { name: /publisher-documented-origin/, hidden: true })).toHaveTextContent("(selected)");
    expect(cmp.querySelectorAll("button, select, input, a")).toHaveLength(0);
  });
});

describe("policy disclosure", () => {
  it("shows the illustrative banner with the registry notice", () => {
    expect(isIllustrativePolicy(ACME)).toBe(true);
    expect(isIllustrativePolicy(STRICT)).toBe(false);
    render(<IllustrativeBanner policy={ACME} />);
    expect(screen.getByTestId("illustrative-banner")).toHaveTextContent(
      "Illustrative organization registry — fictional ACME approvals; not genuine independent attestations",
    );
    expect(screen.getByTestId("illustrative-banner")).toHaveTextContent("Fictional registry notice");
  });

  it("derives per-policy foundation basis from the summaries", () => {
    render(<PolicyComparison policies={[STRICT, PUB, ACME]} selectedId={STRICT.id} />);
    const t = screen.getByRole("table", { hidden: true });
    expect(within(t).getByText("Organization attestations only")).toBeInTheDocument();
    expect(within(t).getByText(/bound publisher documentation \(publisher-declared, not independent proof\)/)).toBeInTheDocument();
    expect(within(t).getByText(/ACME Corp ILLUSTRATIVE registry only \(fictional/)).toBeInTheDocument();
  });

  it("follows the policy rule, not the policy name", () => {
    expect(foundationBasis(MISLEADING_NAME)).toBe("Organization attestations only");
    expect(foundationBasis({ ...STRICT, accepted_foundation_sources: undefined })).toBe("Not stated by the policy summary");
  });

  it("labels publisher vs organization vs illustrative evidence distinctly and explains UNDECLARED_ROOT", () => {
    const r = (code: "FOUNDATION_ROOT_EVIDENCED" | "UNDECLARED_ROOT", message: string) => ({
      code, severity: code === "UNDECLARED_ROOT" ? ("UNKNOWN" as const) : ("INFO" as const),
      rule_id: "r", subject_id: "s", evidence_ids: [], gap_ids: [], path: [], message,
    });
    const { rerender } = render(<ReasonAnnotation reason={r("FOUNDATION_ROOT_EVIDENCED", "via publisher_documentation")} />);
    expect(screen.getByTestId("foundation-source")).toHaveTextContent("Publisher-declared documentation");
    rerender(<ReasonAnnotation reason={r("FOUNDATION_ROOT_EVIDENCED", "via org_attestation")} />);
    expect(screen.getByTestId("foundation-source")).toHaveTextContent("Organization attestation");
    expect(screen.getByTestId("foundation-source")).not.toHaveTextContent("Publisher-declared");
    rerender(<ReasonAnnotation reason={r("FOUNDATION_ROOT_EVIDENCED", "ILLUSTRATIVE org_attestation")} />);
    expect(screen.getByTestId("foundation-source")).toHaveTextContent("ILLUSTRATIVE organization registry (fictional ACME)");
    rerender(<ReasonAnnotation reason={r("UNDECLARED_ROOT", "x")} />);
    expect(screen.getByTestId("undeclared-root-note")).toHaveTextContent(/no foundation evidence accepted by the selected policy/);
  });
});
