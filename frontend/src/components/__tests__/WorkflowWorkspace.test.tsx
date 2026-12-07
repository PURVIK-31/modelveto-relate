import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ModelVetoApiClient, ModelVetoApiError } from "../../api/client";
import type { HealthResponse, SimulationResult } from "../../contracts/models";
import { SYNTHETIC_POLICIES, SYNTHETIC_SCENARIOS } from "../../fixtures/syntheticWorkspace";
import { WorkflowWorkspace } from "../WorkflowWorkspace";

const HEALTH: HealthResponse = {
  status: "ok",
  engine_version: "0.3.0",
  relate_version: "1.5.0",
  store: "modelveto.rl",
  corpus: "real",
  store_counts: { revisions: 196 },
  working_copy: true,
  public_mode: true,
};

function healthyClient(extra: Record<string, unknown> = {}) {
  return {
    getHealth: vi.fn().mockResolvedValue(HEALTH),
    getPolicies: vi.fn().mockResolvedValue(SYNTHETIC_POLICIES),
    getModel: vi.fn().mockRejectedValue(new ModelVetoApiError("n/a", "not_found")),
    ...extra,
  } as unknown as ModelVetoApiClient;
}

// Mock Cytoscape canvas to avoid jsdom layout geometry limitations while keeping DOM tests fast
vi.mock("../LineageGraphCanvas", () => ({
  LineageGraphCanvas: ({
    graph,
    onSelectNode,
  }: {
    graph: { nodes: Array<{ id: string; label: string }> };
    onSelectNode: (id: string) => void;
  }) => (
    <div data-testid="mock-lineage-graph">
      {graph.nodes.map((n) => (
        <button key={n.id} type="button" onClick={() => onSelectNode(n.id)}>
          {n.label}:{n.id}
        </button>
      ))}
    </div>
  ),
}));

describe("WorkflowWorkspace", () => {
  it("never fabricates verdicts in live mode when backend is unavailable", async () => {
    const failingClient = {
      getPolicies: vi
        .fn()
        .mockRejectedValue(
          new ModelVetoApiError("Connection refused", "network_error", true),
        ),
      getHealth: vi
        .fn()
        .mockRejectedValue(
          new ModelVetoApiError("Connection refused", "network_error", true),
        ),
    } as unknown as ModelVetoApiClient;

    render(
      <WorkflowWorkspace apiClient={failingClient} initialMode="live" connectRetryDelaysMs={[0, 0]} />,
    );

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/API Error:/i);
    });
    expect(screen.getByText("No evaluation yet")).toBeInTheDocument();
    // Bounded: exactly one attempt per scheduled delay, then it stops.
    expect(failingClient.getHealth).toHaveBeenCalledTimes(2);
    expect(screen.getByRole("button", { name: "Reconnect" })).toBeInTheDocument();
  });

  it("shows a backend-starting state during a cold start, with the offline explorer one click away", async () => {
    const getHealth = vi
      .fn()
      .mockRejectedValueOnce(new ModelVetoApiError("Connection refused", "network_error", true))
      .mockResolvedValue(HEALTH);
    const client = healthyClient({ getHealth });

    render(<WorkflowWorkspace apiClient={client} initialMode="live" connectRetryDelaysMs={[0, 40, 40]} />);

    expect(await screen.findByTestId("backend-connecting")).toHaveTextContent(/Starting the backend/i);
    expect(screen.getByRole("button", { name: "Explore real evidence offline" })).toBeInTheDocument();
    expect(screen.getByTestId("run-audit-btn")).toBeDisabled();

    await waitFor(() => expect(screen.getByTestId("backend-health-badge")).toHaveTextContent(/corpus: real/));
    expect(screen.queryByTestId("backend-connecting")).not.toBeInTheDocument();
    expect(getHealth).toHaveBeenCalledTimes(2);
  });

  it("stops retrying at once on a non-retryable answer", async () => {
    const client = healthyClient({
      getHealth: vi.fn().mockRejectedValue(new ModelVetoApiError("missing", "not_found", false, null, 404)),
    });
    render(<WorkflowWorkspace apiClient={client} initialMode="live" connectRetryDelaysMs={[0, 0, 0]} />);
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent(/not_found/));
    expect(client.getHealth).toHaveBeenCalledTimes(1);
  });

  it("honours Retry-After on a rate-limited audit without retrying automatically", async () => {
    const auditProject = vi
      .fn()
      .mockRejectedValue(new ModelVetoApiError("too many requests", "rate_limited", true, null, 429, 7));
    const client = healthyClient({ auditProject });
    render(<WorkflowWorkspace apiClient={client} initialMode="live" connectRetryDelaysMs={[0]} />);

    const run = screen.getByTestId("run-audit-btn");
    await waitFor(() => expect(run).toBeEnabled());
    fireEvent.click(run);

    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent(/busy/i));
    expect(run).toBeDisabled();
    expect(run).toHaveTextContent(/Retry in [1-7]s/);
    await new Promise((r) => setTimeout(r, 600));
    expect(auditProject).toHaveBeenCalledTimes(1);
  });

  it("says why candidates are missing after a 429 and loads them on a manual retry", async () => {
    const bundle = SYNTHETIC_SCENARIOS[0];
    const sim = structuredClone(bundle.simulation) as SimulationResult;
    sim.original.slots = [{ slot_id: sim.slot_id, result: bundle.audit }];
    const findReplacements = vi
      .fn()
      .mockRejectedValueOnce(new ModelVetoApiError("too many requests", "rate_limited", true, null, 429, 1))
      .mockResolvedValue(bundle.replacements);
    const client = healthyClient({ auditProject: vi.fn().mockResolvedValue(sim.original), findReplacements });
    render(<WorkflowWorkspace apiClient={client} initialMode="live" connectRetryDelaysMs={[0]} />);

    const run = screen.getByTestId("run-audit-btn");
    await waitFor(() => expect(run).toBeEnabled());
    fireEvent.click(run);
    await screen.findAllByRole("status", { name: /BLOCK:/ });
    fireEvent.click(screen.getByRole("button", { name: "Replace" }));

    expect(screen.getByText("Candidates did not load")).toBeInTheDocument();
    expect(screen.getByText(/busy/i)).toBeInTheDocument();
    const retry = screen.getByTestId("load-candidates-btn");
    expect(retry).toBeDisabled(); // Retry-After cooldown
    await waitFor(() => expect(retry).toBeEnabled(), { timeout: 3000 });
    expect(findReplacements).toHaveBeenCalledTimes(1); // nothing retried automatically
    fireEvent.click(retry);
    expect(await screen.findByTestId("simulate-btn-1")).toBeInTheDocument();
    expect(findReplacements).toHaveBeenCalledTimes(2);
  });

  it("clears the previous verdict on a new audit and explains not_found for repos outside the store", async () => {
    const bundle = SYNTHETIC_SCENARIOS[0];
    const auditModel = vi
      .fn()
      .mockResolvedValueOnce(bundle.audit)
      .mockRejectedValueOnce(
        new ModelVetoApiError("model revision not ingested: hf:mistralai/x", "not_found", false, null, 404),
      );
    const client = healthyClient({ auditModel });
    render(<WorkflowWorkspace apiClient={client} initialMode="live" connectRetryDelaysMs={[0]} />);

    const run = screen.getByTestId("run-audit-btn");
    await waitFor(() => expect(run).toBeEnabled());
    fireEvent.click(screen.getByRole("button", { name: "Model Revision" }));
    fireEvent.click(run);
    await screen.findAllByRole("status", { name: /BLOCK:/ });

    fireEvent.change(screen.getByLabelText("Hugging Face Repo ID"), { target: { value: "mistralai/x" } });
    expect(screen.getByLabelText("Commit SHA")).toHaveValue(""); // SHA never carried to another repo
    // Re-query: after an audit the target panel re-renders (it folds on phones).
    await waitFor(() => expect(screen.getByTestId("run-audit-btn")).toBeEnabled());
    fireEvent.click(screen.getByTestId("run-audit-btn"));

    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent(/pinned in its store/));
    expect(screen.queryAllByRole("status", { name: /BLOCK:/ })).toHaveLength(0); // stale verdict gone
    expect(screen.getByText("No evaluation yet")).toBeInTheDocument();
  });

  it("opens the synthetic scenarios from the examples without calling the API", async () => {
    const auditProject = vi.fn();
    const client = healthyClient({ auditProject });
    render(<WorkflowWorkspace apiClient={client} initialMode="live" connectRetryDelaysMs={[0]} />);
    await waitFor(() => expect(screen.getByTestId("run-audit-btn")).toBeEnabled());
    fireEvent.click(screen.getByRole("button", { name: "Synthetic scenarios" }));
    expect(screen.getByRole("region", { name: /Synthetic fixture notice/i })).toBeInTheDocument();
    expect(auditProject).not.toHaveBeenCalled();
  });

  it("animates the verdict the simulation actually returned (never assumes PASS)", async () => {
    const bundle = SYNTHETIC_SCENARIOS[0];
    const sim = structuredClone(bundle.simulation) as SimulationResult;
    const slotId = sim.slot_id;
    // The backend's per-slot results: BLOCK before, UNKNOWN after (not PASS).
    sim.original.slots = [{ slot_id: slotId, result: bundle.audit }];
    sim.candidate.verdict = "UNKNOWN";
    sim.candidate.slots = [{ slot_id: slotId, result: { ...bundle.audit, verdict: "UNKNOWN" } }];
    const client = healthyClient({
      auditProject: vi.fn().mockResolvedValue(sim.original),
      findReplacements: vi.fn().mockResolvedValue(bundle.replacements),
      simulateReplacement: vi.fn().mockResolvedValue(sim),
    });
    render(<WorkflowWorkspace apiClient={client} initialMode="live" connectRetryDelaysMs={[0]} />);

    const run = screen.getByTestId("run-audit-btn");
    await waitFor(() => expect(run).toBeEnabled());
    fireEvent.click(run);
    await screen.findAllByRole("status", { name: /BLOCK:/ });

    fireEvent.click(screen.getByRole("button", { name: "Replace" }));
    fireEvent.click(screen.getByTestId("simulate-btn-1"));

    const after = await screen.findByTestId("simulation-after-verdict");
    expect(after).toHaveTextContent("UNKNOWN");
    expect(after).not.toHaveTextContent("PASS");
    expect(screen.getByTestId("simulation-before-verdict")).toHaveTextContent("BLOCK");
  });

  it("labels synthetic fixtures visibly and renders AUDIT -> EXPLAIN -> REPLACE -> VERIFY areas", () => {
    render(<WorkflowWorkspace initialMode="synthetic-fixture" />);

    expect(
      screen.getByRole("region", { name: /Synthetic fixture notice/i }),
    ).toHaveTextContent(/Synthetic fixture/i);

    // Workflow stages drive the main view
    const stageButton = (name: string) => screen.getByRole("button", { name });
    expect(stageButton("Audit")).toHaveAttribute("aria-current", "step");
    expect(stageButton("Explain")).toBeInTheDocument();
    expect(stageButton("Replace")).toBeInTheDocument();
    expect(stageButton("Verify")).toBeInTheDocument();

    // BLOCK verdict & conflicting claims in inspector
    expect(
      screen.getAllByRole("status", { name: /BLOCK:/i }).length,
    ).toBeGreaterThan(0);
    expect(screen.getByText("Conflict")).toBeInTheDocument();

    // Replacement & Simulation rollback check
    fireEvent.click(stageButton("Replace"));
    expect(stageButton("Replace")).toHaveAttribute("aria-current", "step");
    expect(
      screen.getByText(/Simulation Rollback Check/i),
    ).toBeInTheDocument();
    expect(screen.getByText(/Graph restored after rollback/i)).toBeInTheDocument();
    expect(screen.getByText(/Nothing persisted/i)).toBeInTheDocument();

    // Verification certificate badge
    fireEvent.click(stageButton("Verify"));
    expect(
      screen.getByRole("status", { name: /Certificate verification status: VERIFIED/i }),
    ).toBeInTheDocument();

    // Switch to UNKNOWN and PASS synthetic fixtures
    fireEvent.click(stageButton("Audit"));
    const fixtureSelect = screen.getByLabelText(
      /Select synthetic fixture scenario/i,
    );
    fireEvent.change(fixtureSelect, {
      target: { value: "synthetic-unknown-unresolved" },
    });
    expect(
      screen.getAllByRole("status", { name: /UNKNOWN:/i }).length,
    ).toBeGreaterThan(0);

    fireEvent.change(fixtureSelect, {
      target: { value: "synthetic-pass-permissive" },
    });
    expect(
      screen.getByRole("status", { name: /PASS:/i }),
    ).toBeInTheDocument();
  });

  it("renders real OneLLM & DeepSeek evidence comparison without fabricating a verdict", () => {
    render(<WorkflowWorkspace initialMode="real-evidence" />);

    expect(
      screen.getByRole("region", { name: /Real evidence case selector/i }),
    ).toHaveTextContent(/Real pinned evidence/i);
    expect(
      screen.getByTestId("real-evidence-not-evaluated"),
    ).toHaveTextContent(/NOT EVALUATED/i);
    expect(
      screen.getByRole("region", { name: /Card vs GGUF evidence comparison/i }),
    ).toHaveTextContent("DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it-Q8_0-GGUF");

    const caseSelect = screen.getByLabelText(/Select real evidence case/i);
    fireEvent.change(caseSelect, {
      target: { value: "real-deepseek-llama-discrepancy" },
    });
    expect(
      screen.getByRole("region", { name: /Card vs GGUF evidence comparison/i }),
    ).toHaveTextContent(/CONFLICT: Model card claims llama3\.1 while GGUF header/i);
  });
});
