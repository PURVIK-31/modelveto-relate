import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import {
  ArrowRight,
  Check,
  CircleAlert,
  CircleCheck,
  CircleSlash,
  FileCheck2,
  Loader2,
  Play,
  RotateCcw,
} from "lucide-react";
import { ModelVetoApiClient, ModelVetoApiError } from "../api/client";
import type {
  AuditResult,
  DataProvenance,
  EvidenceGap,
  EvidenceRecord,
  ExportCertificateResponse,
  FoundationClaim,
  LicenseClaim,
  LineageGraph,
  LineageNode,
  ModelDetailResponse,
  ProjectAuditResult,
  ReplacementCandidate,
  SimulationResult,
  SlotAuditResult,
  VerificationResult,
  WorkflowStage,
} from "../contracts/models";
import {
  REAL_EVIDENCE_CASES,
  type RealEvidenceComparisonRow,
} from "../data/realEvidenceCases";
import {
  SYNTHETIC_POLICIES,
  SYNTHETIC_SCENARIOS,
  type SyntheticScenarioBundle,
} from "../fixtures/syntheticWorkspace";
import { humanizeCode, nodeName, parseRevision, prettifyIds, shortSha } from "../lib/format";
import { useBackendConnection } from "../lib/useBackendConnection";
import { STORE_REPOS } from "../data/storeRepos";
import { EvidenceComparisonPanel } from "./EvidenceComparisonPanel";
import { EvidenceInspector } from "./EvidenceInspector";
import { LineageGraphCanvas } from "./LineageGraphCanvas";
import { CandidateGroups, IllustrativeBanner, PolicyComparison, ReasonAnnotation, isIllustrativePolicy } from "./ReplacementPanels";
import { StatusBadge, VerdictMark, VerificationBadge } from "./StatusBadge";
import { WasmWorkbenchPanel } from "./WasmWorkbenchPanel";
import "./WorkflowWorkspace.css";

const WORKFLOW_STAGES: Array<{ id: WorkflowStage; label: string; hint: string }> = [
  { id: "AUDIT", label: "Audit", hint: "Check a model or project" },
  { id: "EXPLAIN", label: "Explain", hint: "Inspect lineage and evidence" },
  { id: "REPLACE", label: "Replace", hint: "Simulate a model swap" },
  { id: "VERIFY", label: "Verify", hint: "Replay the certificate" },
];

interface LiveQuickPreset {
  id: string;
  label: string;
  description: string;
  /** "fixture" opens the labeled synthetic scenarios instead of calling the API. */
  kind: "model" | "project" | "fixture";
  repo_id?: string;
  revision?: string;
  application_id?: string;
}

const LIVE_QUICK_PRESETS: LiveQuickPreset[] = [
  {
    id: "demo-local-assistant",
    label: "Demo app",
    description:
      "Real canonical demo: OneLLM is blocked; SmolLM2 GGUFs replace it under publisher-origin (the backend ranks 1.7B first; the original SmolLM2-135M replacement is still PASS — simulate it from its row)",
    kind: "project",
    application_id: "app:demo-local-assistant",
  },
  {
    id: "edge-summarizer",
    label: "Edge summarizer",
    description: "Real evidence: Gemma 2 2B blocked; Qwen3 1.7B GGUF is the top publisher-origin PASS",
    kind: "project",
    application_id: "app:edge-summarizer",
  },
  {
    id: "workstation-copilot",
    label: "Workstation copilot",
    description: "Real evidence: Llama 3.1 8B blocked; Qwen3 8B GGUF is the top publisher-origin PASS",
    kind: "project",
    application_id: "app:workstation-copilot",
  },
  {
    id: "research-notebook",
    label: "Research notebook",
    description: "Real evidence: Qwen2.5 3B license unrecognized (UNKNOWN); Qwen3 4B GGUF replaces it",
    kind: "project",
    application_id: "app:research-notebook",
  },
  {
    id: "support-server",
    label: "Support server",
    description: "Real evidence: Tulu 3 8B (Llama 3.1) blocked and over budget; Qwen3 4B Base replaces it",
    kind: "project",
    application_id: "app:support-server",
  },
  {
    id: "visual-qa",
    label: "Visual QA",
    description: "Real evidence: no compliant multimodal replacement under any registered policy",
    kind: "project",
    application_id: "app:visual-qa",
  },
  {
    id: "qwen3-8b",
    label: "Qwen3 8B GGUF",
    description: "Real: PASS under publisher-origin via Qwen3-8B-Base, UNKNOWN under strict",
    kind: "model",
    repo_id: "Qwen/Qwen3-8B-GGUF",
    revision: "7c41481f57cb95916b40956ab2f0b139b296d974",
  },
  {
    id: "phi35-mini",
    label: "Phi-3.5 mini GGUF",
    description: "Real: UNKNOWN under both policies; the root's publisher card describes it as an update over an earlier model",
    kind: "model",
    repo_id: "bartowski/Phi-3.5-mini-instruct-GGUF",
    revision: "6d70da17e749a471ccb62ade694486011a75cda3",
  },
  {
    id: "onellm",
    label: "OneLLM GGUF",
    description: "Real: blocked through its Meta ancestor",
    kind: "model",
    repo_id: "DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it-Q8_0-GGUF",
    revision: "a943905f9d0fe4bb21beaca5702b9e75cd9e16ba",
  },
  {
    id: "smollm2-135m",
    label: "SmolLM2 135M",
    description: "Real: PASS under publisher-origin, UNKNOWN under strict",
    kind: "model",
    repo_id: "bartowski/SmolLM2-135M-Instruct-GGUF",
    revision: "09816acd5d99df7be770d85ea30822623dab342c",
  },
  {
    id: "deepseek-llama",
    label: "DeepSeek Llama 8B",
    description: "Real: model card and GGUF header disagree",
    kind: "model",
    repo_id: "unsloth/DeepSeek-R1-Distill-Llama-8B-GGUF",
    revision: "615f8936e16dfde29dcc00be71145d4d5ce8ed53",
  },
  {
    id: "deepseek-qwen",
    label: "DeepSeek Qwen 1.5B",
    description: "Real: apache-2.0 vs mit",
    kind: "model",
    repo_id: "unsloth/DeepSeek-R1-Distill-Qwen-1.5B-GGUF",
    revision: "3cb4d15544a2a5e07439592b9a0965b6445fbd34",
  },
  {
    id: "gemma-derivative",
    label: "Gemma 2B derivative",
    description: "Real: two-hop ancestry",
    kind: "model",
    repo_id: "lemuralabs/Gemma-2B-Uncensored-GGUF",
    revision: "6fa789156dcfa02b12afa823dbce86c740a7558f",
  },
  {
    id: "llama31-8b",
    label: "Llama 3.1 8B",
    description: "Real: Meta Llama 3.1 license outside the permissive allowlist",
    kind: "model",
    repo_id: "bartowski/Meta-Llama-3.1-8B-Instruct-GGUF",
  },
  {
    id: "gemma2-2b",
    label: "Gemma 2 2B",
    description: "Real: three-revision lineage ending at Google's Gemma terms",
    kind: "model",
    repo_id: "bartowski/gemma-2-2b-it-GGUF",
  },
  {
    id: "tinyllama",
    label: "TinyLlama 1.1B",
    description: "Real: no foundation-root evidence, so UNKNOWN rather than a guess",
    kind: "model",
    repo_id: "TheBloke/TinyLlama-1.1B-Chat-v1.0-GGUF",
  },
  {
    id: "synthetic-scenarios",
    label: "Synthetic scenarios",
    description: "Labeled synthetic fixtures (BLOCK, UNKNOWN, PASS); opens the Synthetic fixture tab",
    kind: "fixture",
  },
];

function buildComparisonRowsFromDetails(
  details: ModelDetailResponse[],
): RealEvidenceComparisonRow[] {
  return details.map((d) => {
    const cardClaim = d.claims.find((c) => c.asserted_by === "model_card");
    const ggufClaim = d.claims.find((c) => c.asserted_by === "gguf_header");
    const cardParents = d.ancestry_claims
      .filter((a) => a.asserted_by === "model_card")
      .map((a) => a.parent_repo_id);
    const ggufParents = d.ancestry_claims
      .filter((a) => a.asserted_by === "gguf_header")
      .map((a) => a.parent_repo_id);
    const discrepancy =
      cardClaim &&
      ggufClaim &&
      (cardClaim.value_normalized ?? cardClaim.value_raw) !==
        (ggufClaim.value_normalized ?? ggufClaim.value_raw)
        ? `CONFLICT: Model card claims ${cardClaim.value_raw} while GGUF header claims ${ggufClaim.value_raw}.`
        : null;

    return {
      revision_id: d.revision_id,
      repo_id: d.repo_id,
      revision_sha: d.revision_sha,
      card_license: cardClaim?.value_raw ?? null,
      gguf_license: ggufClaim?.value_raw ?? null,
      artifact_path: d.artifacts[0]?.path ?? null,
      card_parents: cardParents,
      gguf_base_models: ggufParents,
      discrepancy_note: discrepancy,
      missing_fields: d.gaps.map((g) => `${g.kind}: ${g.detail}`),
    };
  });
}

function errorMessage(err: unknown, fallback: string): string {
  if (err instanceof ModelVetoApiError) {
    if (err.status === 429 || err.status === 503) {
      return `${err.code}: The API is busy. Try again in a few seconds.`;
    }
    return `${err.code}: ${err.message}`;
  }
  return fallback;
}

function isBusy(err: unknown): err is ModelVetoApiError {
  return err instanceof ModelVetoApiError && (err.status === 429 || err.status === 503);
}


export type WorkspaceMode = "live" | "real-evidence" | "synthetic-fixture";

export interface WorkflowWorkspaceProps {
  apiClient?: ModelVetoApiClient;
  initialMode?: WorkspaceMode;
  /** Delays between backend health attempts on load (bounded). Tests shorten it. */
  connectRetryDelaysMs?: number[];
}

const MODES: Array<{ id: WorkspaceMode; label: string }> = [
  { id: "live", label: "Live API" },
  { id: "real-evidence", label: "Real evidence" },
  { id: "synthetic-fixture", label: "Synthetic fixture" },
];

const fieldClass =
  "h-10 w-full rounded-lg border border-line-strong bg-white px-3 text-[14px] text-ink transition-colors placeholder:text-ink-3 hover:border-ink/25 focus-visible:border-sky";
const labelClass = "mb-1.5 block text-xs text-ink-3";
const primaryBtn =
  "workspace-primary inline-flex h-10 items-center justify-center gap-2 rounded-lg px-4 text-[14px] font-semibold text-white transition-[background-color,transform] active:scale-[0.98] disabled:opacity-60";
const secondaryBtn =
  "inline-flex h-9 items-center justify-center gap-1.5 rounded-lg px-3 text-[13px] text-ink ring-1 ring-line-strong ring-inset transition-colors hover:bg-raised disabled:opacity-50";
const panel = "rounded-2xl border border-line bg-white";

const REQUIREMENT_LABELS: Record<string, string> = {
  "license-allowlist": "License",
  "ancestry-complete": "Ancestry",
  "traversal-bounds": "Bounds",
  "slot-fit": "Slot fit",
};

function CheckCell({ value }: { value: string | undefined }) {
  if (!value) return <span className="text-ink-3">–</span>;
  const props = { size: 18, strokeWidth: 1.5, "aria-hidden": true } as const;
  return (
    <span className="inline-flex" title={value}>
      {value === "PASS" ? (
        <CircleCheck {...props} className="text-pass" />
      ) : value === "BLOCK" ? (
        <CircleSlash {...props} className="text-block" />
      ) : (
        <CircleAlert {...props} className="text-unknown" />
      )}
      <span className="sr-only">{value}</span>
    </span>
  );
}

function EmptyState({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="workspace-empty">
      <p className="workspace-display text-xl font-bold text-ink">{title}</p>
      {children && <div className="mt-2 max-w-[52ch] text-[14px] leading-relaxed text-ink-2">{children}</div>}
      {action && <div className="mt-6">{action}</div>}
    </div>
  );
}

export function WorkflowWorkspace({
  apiClient,
  initialMode = "live",
  connectRetryDelaysMs,
}: WorkflowWorkspaceProps) {
  const client = useMemo(
    () =>
      apiClient ??
      new ModelVetoApiClient({
        baseUrl: import.meta.env.VITE_API_BASE_URL ?? "/api",
      }),
    [apiClient],
  );

  const [dataMode, setDataMode] = useState<WorkspaceMode>(initialMode);
  const [stage, setStage] = useState<WorkflowStage>(
    initialMode === "real-evidence" ? "EXPLAIN" : "AUDIT",
  );
  const [selectedRealCaseId, setSelectedRealCaseId] = useState<string>(
    REAL_EVIDENCE_CASES[0].id,
  );

  // Input & policy controls
  const [inputKind, setInputKind] = useState<"model" | "project">("project");
  const [repoInput, setRepoInput] = useState(
    "DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it-Q8_0-GGUF",
  );
  const [revisionInput, setRevisionInput] = useState(
    "a943905f9d0fe4bb21beaca5702b9e75cd9e16ba",
  );
  const [applicationInput, setApplicationInput] = useState("app:demo-local-assistant");
  const [selectedPolicyId, setSelectedPolicyId] = useState("policy:strict-permissive@1");

  const [selectedFixtureId, setSelectedFixtureId] = useState<string>(SYNTHETIC_SCENARIOS[0].id);

  // Live API state
  const [liveProjectAudit, setLiveProjectAudit] = useState<ProjectAuditResult | null>(null);
  const [selectedSlotId, setSelectedSlotId] = useState<string | null>(null);
  const [liveAudit, setLiveAudit] = useState<AuditResult | null>(null);
  const [liveReplacements, setLiveReplacements] = useState<ReplacementCandidate[]>([]);
  const [liveSimulation, setLiveSimulation] = useState<SimulationResult | null>(null);
  const [liveExport, setLiveExport] = useState<ExportCertificateResponse | null>(null);
  const [liveVerification, setLiveVerification] = useState<VerificationResult | null>(null);
  const [liveEvidence, setLiveEvidence] = useState<Record<string, EvidenceRecord>>({});
  const [liveClaims, setLiveClaims] = useState<Record<string, LicenseClaim[]>>({});
  const [liveFoundationClaims, setLiveFoundationClaims] = useState<Record<string, FoundationClaim[]>>({});
  const [liveComparisonRows, setLiveComparisonRows] = useState<RealEvidenceComparisonRow[]>([]);
  const [apiError, setApiError] = useState<string | null>(null);
  const [retryUntil, setRetryUntil] = useState<number | null>(null);
  const [replacementsError, setReplacementsError] = useState<string | null>(null);
  const [detailsMissing, setDetailsMissing] = useState(0);
  const [clock, setClock] = useState(0);
  const [loading, setLoading] = useState<null | "audit" | "simulate" | "export" | "verify">(null);
  const [simulatingId, setSimulatingId] = useState<string | null>(null);

  // Graph & reason selection
  const [userSelectedNodeId, setUserSelectedNodeId] = useState<string | null>(null);
  const [userHighlightedPath, setUserHighlightedPath] = useState<string[] | null>(null);
  const [bundlePathInput, setBundlePathInput] = useState("");
  const [visited, setVisited] = useState<Set<WorkflowStage>>(() => new Set(["AUDIT"]));
  const [editTarget, setEditTarget] = useState(false);

  const goToStage = useCallback((next: WorkflowStage) => {
    setStage(next);
    setVisited((prev) => (prev.has(next) ? prev : new Set(prev).add(next)));
  }, []);
  const resetVisited = useCallback((start: WorkflowStage) => {
    setStage(start);
    setVisited(new Set([start]));
  }, []);

  const activeFixture: SyntheticScenarioBundle = useMemo(
    () => SYNTHETIC_SCENARIOS.find((s) => s.id === selectedFixtureId) ?? SYNTHETIC_SCENARIOS[0],
    [selectedFixtureId],
  );

  const activeRealCase = useMemo(
    () => REAL_EVIDENCE_CASES.find((c) => c.id === selectedRealCaseId) ?? REAL_EVIDENCE_CASES[0],
    [selectedRealCaseId],
  );

  const provenance: DataProvenance =
    dataMode === "live"
      ? "live_backend"
      : dataMode === "real-evidence"
        ? "wasm_real_evidence"
        : "synthetic_fixture";


  // Backend connection: bounded health retries that cover a free-tier cold start.
  const conn = useBackendConnection(client, dataMode === "live", connectRetryDelaysMs);
  const backendState = conn.state;
  const health = conn.health;
  const livePolicies = conn.policies;
  const connectionError =
    dataMode === "live" && conn.state === "unavailable"
      ? errorMessage(conn.error, "FastAPI backend unavailable")
      : null;
  const shownError = apiError ?? connectionError;
  const policies = dataMode === "live" ? livePolicies : SYNTHETIC_POLICIES;

  // Retry-After cooldown for user actions. Nothing is retried automatically.
  useEffect(() => {
    if (retryUntil === null) return;
    const t = setInterval(() => {
      const n = Date.now();
      setClock(n);
      if (n >= retryUntil) setRetryUntil(null);
    }, 500);
    return () => clearInterval(t);
  }, [retryUntil]);
  const retryIn = retryUntil !== null ? Math.max(0, Math.ceil((retryUntil - clock) / 1000)) : 0;
  const coolingDown = retryIn > 0;

  const startCooldown = useCallback((err: unknown) => {
    if (isBusy(err)) {
      const now = Date.now();
      setClock(now);
      setRetryUntil(now + (err.retryAfterSeconds ?? 5) * 1000);
    }
  }, []);

  const reportActionError = useCallback(
    (err: unknown, fallback: string) => {
      setApiError(errorMessage(err, fallback));
      startCooldown(err);
    },
    [startCooldown],
  );

  const hydrateLineageDetails = useCallback(
    async (audit: AuditResult) => {
      const revIds = audit.lineage.nodes
        .filter((n) => n.label === "ModelRevision")
        .map((n) => n.id);
      if (revIds.length === 0) {
        setLiveEvidence({});
        setLiveClaims({});
        setLiveComparisonRows([]);
        return;
      }

      const settled = await Promise.allSettled(revIds.slice(0, 20).map((id) => client.getModel(id)));
      const details: ModelDetailResponse[] = [];
      const evMap: Record<string, EvidenceRecord> = {};
      const clMap: Record<string, LicenseClaim[]> = {};
      const fcMap: Record<string, FoundationClaim[]> = {};

      let missing = 0;
      for (const item of settled) {
        if (item.status === "rejected") {
          missing += 1;
          startCooldown(item.reason);
        }
        if (item.status === "fulfilled") {
          const d = item.value;
          details.push(d);
          clMap[d.revision_id] = d.claims;
          fcMap[d.revision_id] = d.foundation_claims;
          for (const ev of d.evidence) evMap[ev.id] = ev;
        }
      }

      setLiveEvidence(evMap);
      setLiveClaims(clMap);
      setLiveFoundationClaims(fcMap);
      setLiveComparisonRows(buildComparisonRowsFromDetails(details));
      setDetailsMissing(missing);
    },
    [client, startCooldown],
  );

  const loadReplacements = useCallback(
    async (applicationId: string, slotId: string) => {
      const slotName = slotId.split("/").pop() ?? "chat";
      setReplacementsError(null);
      try {
        const cands = await client.findReplacements({
          application_id: applicationId,
          slot: slotName,
          policy_id: selectedPolicyId,
        });
        setLiveReplacements(cands);
      } catch (err) {
        // Never show an empty list as if there were no candidates: say why and offer a retry.
        setLiveReplacements([]);
        setReplacementsError(errorMessage(err, "Could not load replacement candidates"));
        startCooldown(err);
      }
    },
    [client, selectedPolicyId, startCooldown],
  );

  const runLiveAudit = useCallback(
    async (override?: Partial<Pick<LiveQuickPreset, "kind" | "repo_id" | "revision" | "application_id">>) => {
      if (dataMode !== "live") return;
      const kind = override?.kind ?? inputKind;
      const repo = (override?.repo_id ?? repoInput).trim();
      const revision = (override?.revision ?? revisionInput).trim();
      const application = (override?.application_id ?? applicationInput).trim();

      setLoading("audit");
      setApiError(null);
      setUserSelectedNodeId(null);
      setUserHighlightedPath(null);
      setLiveSimulation(null);
      setLiveExport(null);
      setLiveVerification(null);
      // Clear the previous target's result so an error never sits next to another model's verdict.
      setLiveAudit(null);
      setLiveProjectAudit(null);
      setSelectedSlotId(null);
      setLiveReplacements([]);
      setReplacementsError(null);
      setLiveComparisonRows([]);
      setLiveEvidence({});
      setLiveClaims({});
      setLiveFoundationClaims({});
      setDetailsMissing(0);
      resetVisited("AUDIT");
      setEditTarget(false);

      try {
        if (kind === "model") {
          const res = await client.auditModel({
            repo_id: repo,
            revision: revision || undefined,
            policy_id: selectedPolicyId,
          });
          setLiveProjectAudit(null);
          setSelectedSlotId(null);
          setLiveAudit(res);
          setLiveReplacements([]);
          setReplacementsError(null);
          await hydrateLineageDetails(res);
        } else {
          const proj = await client.auditProject({
            application_id: application,
            policy_id: selectedPolicyId,
          });
          setLiveProjectAudit(proj);
          const firstSlot: SlotAuditResult | undefined = proj.slots[0];
          setSelectedSlotId(firstSlot?.slot_id ?? null);
          const slotAudit = firstSlot?.result ?? null;
          setLiveAudit(slotAudit);
          if (slotAudit) await hydrateLineageDetails(slotAudit);
          if (firstSlot) await loadReplacements(proj.application_id, firstSlot.slot_id);
        }
      } catch (err) {
        if (err instanceof ModelVetoApiError && err.code === "not_found") {
          setApiError(
            `not_found: ${err.message}. The live API audits the ${STORE_REPOS.length} revisions pinned in its store; new repositories are ingested offline, not fetched on request.`,
          );
        } else {
          reportActionError(err, "Failed to run audit against backend API");
        }
      } finally {
        setLoading(null);
      }
    },
    [applicationInput, client, dataMode, hydrateLineageDetails, inputKind, loadReplacements, repoInput, reportActionError, resetVisited, revisionInput, selectedPolicyId],
  );

  const runLiveSimulation = useCallback(
    async (candidateRevisionId: string) => {
      if (dataMode !== "live" || !liveAudit?.subject.application_id) return;
      setLoading("simulate");
      setSimulatingId(candidateRevisionId);
      setApiError(null);
      try {
        const slotName = liveAudit.subject.slot_id?.split("/").pop() ?? "chat";
        const sim = await client.simulateReplacement({
          application_id: liveAudit.subject.application_id,
          slot: slotName,
          candidate_revision_id: candidateRevisionId,
          policy_id: selectedPolicyId,
        });
        setLiveSimulation(sim);
        setLiveExport(null);
        setLiveVerification(null);
      } catch (err) {
        reportActionError(err, "Simulation request failed");
      } finally {
        setLoading(null);
        setSimulatingId(null);
      }
    },
    [client, dataMode, liveAudit, reportActionError, selectedPolicyId],
  );

  const exportableDecisionId = useMemo(() => {
    if (dataMode !== "live") return null;
    if (liveSimulation) {
      const simSlot = liveSimulation.candidate.slots.find((s) => s.slot_id === liveSimulation.slot_id);
      if (simSlot?.result.decision_id) return simSlot.result.decision_id;
    }
    return liveAudit?.decision_id ?? null;
  }, [dataMode, liveAudit, liveSimulation]);

  const runLiveExport = useCallback(async () => {
    if (dataMode !== "live" || !exportableDecisionId) return;
    setLoading("export");
    setApiError(null);
    try {
      const exp = await client.exportCertificate({ decision_id: exportableDecisionId });
      setLiveExport(exp);
      setBundlePathInput(exp.bundle_path);
      goToStage("VERIFY");
    } catch (err) {
      reportActionError(err, "Certificate export failed");
    } finally {
      setLoading(null);
    }
  }, [client, dataMode, exportableDecisionId, goToStage, reportActionError]);

  const runLiveVerify = useCallback(async () => {
    if (dataMode !== "live" || !bundlePathInput.trim()) return;
    setLoading("verify");
    setApiError(null);
    try {
      const res = await client.verifyCertificate({ bundle_path: bundlePathInput.trim() });
      setLiveVerification(res);
    } catch (err) {
      reportActionError(err, "Certificate verification request failed");
    } finally {
      setLoading(null);
    }
  }, [bundlePathInput, client, dataMode, reportActionError]);

  const switchMode = (mode: WorkspaceMode) => {
    setDataMode(mode);
    setUserSelectedNodeId(null);
    setUserHighlightedPath(null);
    // Real evidence has no verdicts, so its first useful view is the lineage.
    resetVisited(mode === "real-evidence" ? "EXPLAIN" : "AUDIT");
  };

  const activeAudit: AuditResult | null = dataMode === "synthetic-fixture" ? activeFixture.audit : dataMode === "live" ? liveAudit : null;
  const activeLineage: LineageGraph | null =
    dataMode === "real-evidence" ? activeRealCase.lineage : activeAudit?.lineage ?? null;
  const activeGaps: EvidenceGap[] = useMemo(
    () => (dataMode === "real-evidence" ? activeRealCase.gaps : activeAudit?.gaps ?? []),
    [activeAudit, activeRealCase, dataMode],
  );
  const activeReplacements: ReplacementCandidate[] =
    dataMode === "synthetic-fixture" ? activeFixture.replacements : dataMode === "live" ? liveReplacements : [];
  const activeSimulation: SimulationResult | null =
    dataMode === "synthetic-fixture" ? activeFixture.simulation : dataMode === "live" ? liveSimulation : null;
  const activeVerification: VerificationResult | null =
    dataMode === "synthetic-fixture" ? activeFixture.verification : dataMode === "live" ? liveVerification : null;
  const activeEvidenceMap =
    dataMode === "synthetic-fixture"
      ? activeFixture.evidenceById
      : dataMode === "real-evidence"
        ? activeRealCase.evidenceById
        : liveEvidence;
  const activeClaimsMap =
    dataMode === "synthetic-fixture"
      ? activeFixture.claimsBySubject
      : dataMode === "real-evidence"
        ? activeRealCase.claimsBySubject
        : liveClaims;
  const activeComparisonRows =
    dataMode === "real-evidence" ? activeRealCase.comparison_rows : dataMode === "live" ? liveComparisonRows : [];

  const selectedNodeId = useMemo(() => {
    if (!activeLineage) return null;
    if (userSelectedNodeId && activeLineage.nodes.some((n) => n.id === userSelectedNodeId)) {
      return userSelectedNodeId;
    }
    if (dataMode === "real-evidence") return activeRealCase.target_revision_id;
    return activeAudit?.subject.revision_id ?? null;
  }, [activeAudit, activeLineage, activeRealCase, dataMode, userSelectedNodeId]);

  const highlightedPath = useMemo(() => {
    if (!activeAudit) return [];
    const lead =
      activeAudit.reasons.find((r) => r.severity === activeAudit.verdict) ?? activeAudit.reasons[0];
    return userHighlightedPath ?? lead?.path ?? [];
  }, [activeAudit, userHighlightedPath]);

  const nodeById = useMemo(() => {
    const m = new Map<string, LineageNode>();
    for (const n of activeLineage?.nodes ?? []) m.set(n.id, n);
    return m;
  }, [activeLineage]);

  const selectedNode: LineageNode | null = selectedNodeId ? nodeById.get(selectedNodeId) ?? null : null;

  const selectedClaims: LicenseClaim[] = useMemo(
    () => (selectedNode ? activeClaimsMap[selectedNode.id] ?? [] : []),
    [activeClaimsMap, selectedNode],
  );

  const selectedFoundationClaims: FoundationClaim[] = useMemo(() => {
    if (!selectedNode || dataMode !== "live") return [];
    return liveFoundationClaims[selectedNode.id] ?? [];
  }, [dataMode, liveFoundationClaims, selectedNode]);

  const selectedGaps: EvidenceGap[] = useMemo(() => {
    if (!selectedNode) return [];
    return activeGaps.filter((g) => g.subject_id === selectedNode.id || g.id === selectedNode.id);
  }, [activeGaps, selectedNode]);

  const selectedEvidence: EvidenceRecord[] = useMemo(() => {
    if (!selectedNode) return [];
    const ids = new Set(selectedClaims.flatMap((c) => c.evidence_ids));
    const list: EvidenceRecord[] = [];
    for (const id of ids) {
      const rec = activeEvidenceMap[id];
      if (rec) list.push(rec);
    }
    return list;
  }, [activeEvidenceMap, selectedClaims, selectedNode]);

  const selectNodeAndExplain = useCallback(
    (id: string) => {
      setUserSelectedNodeId(id);
      goToStage("EXPLAIN");
    },
    [goToStage],
  );

  // A stage is done only when this session visited it and it holds a result.
  const stageDone: Record<WorkflowStage, boolean> = {
    AUDIT: Boolean(activeAudit),
    EXPLAIN: visited.has("EXPLAIN") && Boolean(activeLineage),
    REPLACE: visited.has("REPLACE") && Boolean(activeSimulation),
    VERIFY: visited.has("VERIFY") && activeVerification?.status === "VERIFIED",
  };

  const stageIndex = WORKFLOW_STAGES.findIndex((s) => s.id === stage);
  const nextStage = WORKFLOW_STAGES[stageIndex + 1];

  function openStage(next: WorkflowStage) {
    goToStage(next);
    if (window.scrollY > 0) window.scrollTo(0, 0);
  }

  const nextStageButton = (label: string) =>
    nextStage ? (
      <button type="button" onClick={() => openStage(nextStage.id)} className={secondaryBtn}>
        {label}
        <ArrowRight size={14} strokeWidth={1.5} aria-hidden="true" />
      </button>
    ) : null;

  const inspector = (
    <div className="space-y-3 lg:sticky lg:top-6">
      {dataMode === "live" && detailsMissing > 0 && (
        <p data-testid="details-incomplete" className="rounded-xl bg-unknown-soft px-4 py-3 text-[13px] text-ink">
          Evidence for {detailsMissing} lineage {detailsMissing === 1 ? "node" : "nodes"} did not load because the API
          was busy. Run the audit again to fill it in.
        </p>
      )}
      <EvidenceInspector
        selectedNode={selectedNode}
        claims={selectedClaims}
        foundationClaims={selectedFoundationClaims}
        gaps={selectedGaps}
        evidenceRecords={selectedEvidence}
      />
    </div>
  );

  const healthLine =
    dataMode === "live" && health ? (
      <span
        data-testid="backend-health-badge"
        className="workspace-health inline-flex items-start gap-2 text-xs text-ink-2"
        title={`engine ${health.engine_version}`}
      >
        <i
          aria-hidden="true"
          className={`mt-1 h-1.5 w-1.5 shrink-0 rounded-full ${health.corpus === "real" ? "bg-pass" : "bg-unknown"}`}
        />
        <span className="tabular">
          Relate {health.relate_version} · corpus: {health.corpus ?? "unknown"} ·{" "}
          {health.store_counts.revisions ?? 0} revisions
          {health.public_mode ? " · public" : ""}
          {health.working_copy ? " · working-copy" : ""}
        </span>
      </span>
    ) : null;

  // ---------------------------------------------------------------- header

  const header = (
    <header className="workspace-header">
      <div className="min-w-0">
        <a href="/" aria-label="ModelVeto home" className="workspace-brand">
          <span className="workspace-brand-tile">
            <img src="/brand/modelveto-mark-96.png" alt="" width={28} height={28} />
          </span>
          <span className="workspace-display font-extrabold">ModelVeto</span>
          <span className="workspace-brand-caption">Workspace</span>
        </a>
        {healthLine}
      </div>
      <div role="group" aria-label="Data source" className="workspace-sources">
        {MODES.map((m) => (
          <button key={m.id} type="button" onClick={() => switchMode(m.id)} aria-pressed={dataMode === m.id}>
            {m.label}
          </button>
        ))}
      </div>
    </header>
  );

  const stageNav = (
    <nav aria-label="Investigation workflow" className="workspace-stage-nav">
      <ol>
        {WORKFLOW_STAGES.map((item, idx) => {
          const active = stage === item.id;
          const done = stageDone[item.id];
          return (
            <li key={item.id}>
              <button type="button" onClick={() => openStage(item.id)} aria-current={active ? "step" : undefined}>
                <span className="workspace-step-index" aria-hidden="true">
                  {done && !active ? <Check size={14} strokeWidth={2} /> : String(idx + 1).padStart(2, "0")}
                </span>
                <span className="min-w-0">
                  <span className="workspace-step-label">{item.label}</span>
                  <span className="workspace-step-hint" aria-hidden="true">{item.hint}</span>
                </span>
              </button>
            </li>
          );
        })}
      </ol>
    </nav>
  );

  // ---------------------------------------------------------------- subject panel

  const policyHint = selectedPolicyId.includes("publisher-documented-origin")
    ? "Accepts reviewed publisher docs for foundation roots (publisher-declared, not independently verified)"
    : "Requires org-attested foundation roots; unattested public roots stay UNKNOWN";

  const policySelect = (
    <label className="block min-w-[220px] flex-1">
      <span className={labelClass}>Policy</span>
      <select
        aria-label="Policy profile"
        value={selectedPolicyId}
        onChange={(e) => setSelectedPolicyId(e.target.value)}
        className={fieldClass}
        title={policyHint}
      >
        {(policies.length > 0 ? policies : SYNTHETIC_POLICIES).map((p) => (
          <option key={p.id} value={p.id}>
            {p.name} · v{p.version}
            {isIllustrativePolicy(p) ? " · ILLUSTRATIVE (fictional ACME)" : ""}
          </option>
        ))}
      </select>
    </label>
  );

  const selectedPolicy = (policies.length > 0 ? policies : SYNTHETIC_POLICIES).find((p) => p.id === selectedPolicyId);
  const illustrativeSelected = isIllustrativePolicy(selectedPolicy, selectedPolicyId);
  const policyNotes = (
    <>
      {illustrativeSelected && <IllustrativeBanner policy={selectedPolicy} />}
      <PolicyComparison policies={policies} selectedId={selectedPolicyId} />
    </>
  );

  const actionsBlocked = coolingDown || backendState === "connecting";

  const livePanel = (
    <>
      {backendState === "connecting" && (
        <div
          role="status"
          data-testid="backend-connecting"
          className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-xl bg-sky-soft px-4 py-3"
        >
          <p className="flex items-center gap-2 text-[14px] text-ink">
            <Loader2 size={16} className="shrink-0 animate-spin text-sky-ink" aria-hidden="true" />
            Starting the backend
            <span className="text-ink-2">
              · free hosting can take up to a minute to wake · attempt {conn.attempt} of {conn.total}
            </span>
          </p>
          <button type="button" onClick={() => switchMode("real-evidence")} className={`${secondaryBtn} bg-white`}>
            Explore real evidence offline
          </button>
        </div>
      )}
      <div className="flex flex-wrap items-end gap-3">
        <div className="w-full sm:w-auto">
          <span className={labelClass}>Target</span>
          <div role="group" aria-label="Target kind" className="inline-flex h-10 rounded-lg bg-raised p-1">
            {(["project", "model"] as const).map((k) => (
              <button
                key={k}
                type="button"
                onClick={() => setInputKind(k)}
                aria-pressed={inputKind === k}
                className={`rounded-md px-3 text-[13px] transition-colors ${
                  inputKind === k ? "bg-white text-ink shadow-[0_1px_2px_rgba(16,24,40,0.08)]" : "text-ink-2 hover:text-ink"
                }`}
              >
                {k === "project" ? "Project Manifest" : "Model Revision"}
              </button>
            ))}
          </div>
        </div>

        {inputKind === "project" ? (
          <label className="block min-w-[240px] flex-[2]">
            <span className={labelClass}>Application</span>
            <input
              type="text"
              aria-label="Application ID"
              value={applicationInput}
              onChange={(e) => setApplicationInput(e.target.value)}
              placeholder="app:demo-local-assistant"
              className={`${fieldClass} font-mono text-[13px]`}
            />
          </label>
        ) : (
          <>
            <label className="block min-w-[240px] flex-[2]">
              <span className={labelClass}>
                Hugging Face repo · {STORE_REPOS.length} pinned in the demo store
              </span>
              <input
                type="text"
                aria-label="Hugging Face Repo ID"
                list="store-repos"
                value={repoInput}
                onChange={(e) => {
                  setRepoInput(e.target.value);
                  setRevisionInput(""); // a SHA belongs to one repo; never carry it to another
                }}
                placeholder="owner/model"
                className={`${fieldClass} font-mono text-[13px]`}
              />
              <datalist id="store-repos">
                {STORE_REPOS.map((r) => (
                  <option key={r} value={r} />
                ))}
              </datalist>
            </label>
            <label className="block min-w-[160px] flex-1">
              <span className={labelClass}>Commit SHA (optional)</span>
              <input
                type="text"
                aria-label="Commit SHA"
                value={revisionInput}
                onChange={(e) => setRevisionInput(e.target.value)}
                placeholder="40-hex"
                className={`${fieldClass} font-mono text-[13px]`}
              />
            </label>
          </>
        )}

        {policySelect}

        <button
          type="button"
          data-testid="run-audit-btn"
          disabled={loading === "audit" || actionsBlocked}
          onClick={() => void runLiveAudit()}
          className={`${primaryBtn} w-full sm:w-auto`}
        >
          {loading === "audit" ? (
            <Loader2 size={16} className="animate-spin" aria-hidden="true" />
          ) : (
            <Play size={16} strokeWidth={1.5} aria-hidden="true" />
          )}
          {loading === "audit"
            ? "Running"
            : coolingDown
              ? `Retry in ${retryIn}s`
              : backendState === "connecting"
                ? "Waiting for backend"
                : "Run audit"}
        </button>
      </div>

      <div className="workspace-examples mt-4 flex flex-wrap items-center gap-x-1 gap-y-1">
        <span className="mr-2 text-xs text-ink-3">Examples</span>
        {LIVE_QUICK_PRESETS.map((p) => (
          <button
            key={p.id}
            type="button"
            title={p.description}
            disabled={loading === "audit" || actionsBlocked}
            onClick={() => {
              if (p.kind === "fixture") {
                switchMode("synthetic-fixture");
                return;
              }
              setInputKind(p.kind);
              if (p.repo_id) setRepoInput(p.repo_id);
              setRevisionInput(p.revision ?? "");
              if (p.application_id) setApplicationInput(p.application_id);
              // Pass the preset's own SHA (or none): never fall back to the SHA of a different repo.
              void runLiveAudit({ ...p, revision: p.revision ?? "" });
            }}
            className="workspace-example rounded-md px-2.5 text-[13px] text-sky-ink disabled:opacity-50"
          >
            {p.label}
          </button>
        ))}
      </div>

      <p className="mt-3 text-xs text-ink-3">{policyHint}</p>

      {shownError && (
        <div
          role="alert"
          data-testid="api-error-banner"
          className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl bg-unknown-soft px-4 py-3"
        >
          <div className="min-w-0">
            <p className="text-[14px] text-ink">API Error: {shownError}</p>
            <p className="mt-0.5 text-xs text-ink-2">No verdict is shown without the backend. You can still explore offline data.</p>
          </div>
          <div className="flex flex-wrap gap-2">
            {backendState === "unavailable" && (
              <button
                type="button"
                onClick={() => {
                  setApiError(null);
                  conn.reconnect();
                }}
                className={secondaryBtn}
              >
                Reconnect
              </button>
            )}
            <button type="button" onClick={() => switchMode("real-evidence")} className={secondaryBtn}>
              Open real evidence
            </button>
            <button type="button" onClick={() => switchMode("synthetic-fixture")} className={secondaryBtn}>
              Open synthetic fixture
            </button>
          </div>
        </div>
      )}
    </>
  );

  const realPanel = (
    <div role="region" aria-label="Real evidence case selector" className="flex flex-wrap items-end gap-x-6 gap-y-3">
      <label className="block min-w-[min(100%,280px)] flex-[2]">
        <span className={labelClass}>Real case</span>
        <select
          aria-label="Select real evidence case"
          value={selectedRealCaseId}
          onChange={(e) => {
            setSelectedRealCaseId(e.target.value);
            setUserSelectedNodeId(null);
            setUserHighlightedPath(null);
          }}
          className={fieldClass}
        >
          {REAL_EVIDENCE_CASES.map((c) => (
            <option key={c.id} value={c.id}>
              {c.title}
            </option>
          ))}
        </select>
      </label>
      <div className="flex-[3] pb-1">
        <p className="text-[13px] leading-relaxed text-ink-2">{activeRealCase.summary}</p>
        <p className="mt-1 flex flex-wrap items-center gap-2 text-xs text-ink-3">
          <span className="text-ink">Real pinned evidence</span>
          <span
            data-testid="real-evidence-not-evaluated"
            className="rounded-md bg-raised px-1.5 py-0.5 text-ink-2"
          >
            Not evaluated · verdicts need the live API
          </span>
        </p>
      </div>
    </div>
  );

  const syntheticPanel = (
    <div role="region" aria-label="Synthetic fixture notice" className="flex flex-wrap items-end gap-x-6 gap-y-3">
      <label className="block min-w-[min(100%,280px)] flex-[2]">
        <span className={labelClass}>Scenario</span>
        <select
          aria-label="Select synthetic fixture scenario"
          value={selectedFixtureId}
          onChange={(e) => {
            setSelectedFixtureId(e.target.value);
            setUserSelectedNodeId(null);
            setUserHighlightedPath(null);
          }}
          className={fieldClass}
        >
          {SYNTHETIC_SCENARIOS.map((s) => (
            <option key={s.id} value={s.id}>
              {s.label.replace(/^SYNTHETIC FIXTURE:\s*/, "")}
            </option>
          ))}
        </select>
      </label>
      <p className="flex-[3] pb-2 text-[13px] text-ink-2">
        <span className="mr-2 rounded-md bg-unknown-soft px-1.5 py-0.5 text-xs text-unknown">Synthetic fixture</span>
        Illustrative data for offline inspection. Real verdicts are never fabricated.
      </p>
    </div>
  );

  const subjectPanel = (
    <section
      aria-label="Audit target"
      className="workspace-target rounded-xl border border-line bg-white p-4 sm:p-5"
    >
      {dataMode === "live" ? (
        liveAudit && !editTarget ? (
          <>
            {/* Mobile: after an audit the verdict is the priority, so the form folds to one line. */}
            <div className="flex items-center justify-between gap-3 sm:hidden">
              <div className="min-w-0">
                <p className="truncate font-mono text-[13px] text-ink">
                  {inputKind === "project" ? applicationInput : repoInput}
                </p>
                <p className="truncate text-xs text-ink-3">{selectedPolicyId.replace(/^policy:/, "")}</p>
              </div>
              <button type="button" onClick={() => setEditTarget(true)} className={secondaryBtn}>
                Edit
              </button>
            </div>
            <div className="hidden sm:block">{livePanel}</div>
          </>
        ) : (
          livePanel
        )
      ) : dataMode === "real-evidence" ? (
        realPanel
      ) : (
        syntheticPanel
      )}
    </section>
  );

  // ---------------------------------------------------------------- AUDIT

  const auditStage = (() => {
    if (!activeAudit) {
      if (dataMode === "real-evidence") {
        return (
          <EmptyState
            title="No verdict in this mode"
            action={
              <button type="button" onClick={() => goToStage("EXPLAIN")} className={secondaryBtn}>
                Open the lineage <ArrowRight size={14} strokeWidth={1.5} aria-hidden="true" />
              </button>
            }
          >
            The browser runs graph queries over captured evidence. PASS, BLOCK and UNKNOWN come only from the live API or a verified certificate.
          </EmptyState>
        );
      }
      return (
        <EmptyState title="No evaluation yet">
          {loading === "audit" ? "Evaluating…" : "Pick an example above or enter a target, then run the audit."}
        </EmptyState>
      );
    }

    const subject = parseRevision(activeAudit.subject.revision_id);
    const lead = activeAudit.reasons.find((r) => r.severity === activeAudit.verdict) ?? activeAudit.reasons[0];
    const path = highlightedPath;
    const others = activeAudit.reasons.filter((r) => r !== lead);

    return (
      <div>
      {illustrativeSelected && <IllustrativeBanner policy={selectedPolicy} />}
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_360px]">
        <section aria-label="Policy verdict" className={`${panel} workspace-result overflow-hidden`}>
          <div className="px-5 pt-5 pb-5 sm:px-8 sm:pt-7">
            <div className="workspace-result-heading">
              <div className="min-w-0">
                <h1 className="workspace-display workspace-model-name font-extrabold text-ink">
                  {subject.name}
                </h1>
                <p className="mt-1 font-mono text-xs text-ink-3">
                  {subject.owner} · @{shortSha(subject.sha, 12)}
                  {activeAudit.subject.slot_id ? ` · ${activeAudit.subject.slot_id}` : ""}
                </p>
                {dataMode === "live" && liveProjectAudit?.synthetic && !activeAudit.synthetic && (
                  <p className="mt-2 text-xs text-ink-2">Synthetic project wiring · real model evidence</p>
                )}
              </div>
              <div className="workspace-decision">
                <VerdictMark verdict={activeAudit.verdict} />
                <p className="mt-2 text-xs text-ink-3">
                  {activeAudit.synthetic || dataMode === "synthetic-fixture" ? (
                    <span className="mr-1 rounded-md bg-unknown-soft px-1.5 py-0.5 text-unknown">Synthetic</span>
                  ) : null}
                  {activeAudit.approved ? "Approved" : "Not approved"} · {activeAudit.policy_id.replace(/^policy:/, "")}
                </p>
              </div>
            </div>

            {lead && (
              <div className="mt-5">
                <p className="max-w-[72ch] text-[15px] leading-relaxed break-words text-ink">{prettifyIds(lead.message)}</p>
                <p className="mt-1.5 text-xs text-ink-3" title={lead.code}>
                  {humanizeCode(lead.code)}
                  {lead.evidence_ids.length > 0 && ` · ${lead.evidence_ids.length} evidence`}
                  {lead.gap_ids.length > 0 && ` · ${lead.gap_ids.length} gaps`}
                </p>
                <ReasonAnnotation reason={lead} />
              </div>
            )}

            <div className="mt-4 flex flex-wrap items-center gap-2">
              {nextStageButton("Explain the lineage")}
            </div>

            {path.length > 1 && (
              <ol aria-label="Traced path" className="trace mt-5 flex flex-col gap-y-0 sm:flex-row sm:flex-wrap sm:items-center sm:gap-y-2">
                {path.map((id, i) => {
                  const node = nodeById.get(id);
                  const isLast = i === path.length - 1;
                  return (
                    <li
                      key={`${id}-${i}`}
                      style={{ animationDelay: `${120 + i * 90}ms` }}
                      className="flex flex-col items-start sm:flex-row sm:items-center">
                      <button
                        type="button"
                        onClick={() => selectNodeAndExplain(id)}
                        title={id}
                        className={`inline-flex h-8 items-center gap-2 rounded-lg px-2.5 text-[13px] transition-colors ${
                          isLast ? "bg-sky-soft text-sky-ink" : "text-ink hover:bg-raised"
                        }`}
                      >
                        <i aria-hidden="true" className={`h-2 w-2 rounded-full ${isLast ? "bg-sky" : "ring-2 ring-sky ring-inset"}`} />
                        {nodeName(node, id)}
                      </button>
                      {!isLast && (
                        <span
                          aria-hidden="true"
                          className="ml-[13px] h-3 w-[2px] rounded-full bg-sky sm:mx-1 sm:h-[2px] sm:w-6"
                        />
                      )}
                    </li>
                  );
                })}
              </ol>
            )}

            {dataMode === "live" && liveProjectAudit && liveProjectAudit.slots.length > 1 && (
              <label className="mt-5 block max-w-sm">
                <span className={labelClass}>Slot</span>
                <select
                  aria-label="Select project slot"
                  value={selectedSlotId ?? ""}
                  onChange={(e) => {
                    const found = liveProjectAudit.slots.find((s) => s.slot_id === e.target.value);
                    if (found) {
                      setSelectedSlotId(found.slot_id);
                      setLiveAudit(found.result);
                      void hydrateLineageDetails(found.result);
                    }
                  }}
                  className={fieldClass}
                >
                  {liveProjectAudit.slots.map((s) => (
                    <option key={s.slot_id} value={s.slot_id}>
                      {s.slot_id} ({s.result.verdict})
                    </option>
                  ))}
                </select>
              </label>
            )}
          </div>

          <div className="border-t border-line">
            <h2 className="flex items-baseline justify-between px-6 pt-4 pb-2 text-[13px] text-ink-3 sm:px-8">
              {lead ? "Other reasons" : "Reasons"} <span className="tabular">{others.length}</span>
            </h2>
            {others.length === 0 ? (
              <p className="px-6 pb-6 text-[14px] text-ink-2 sm:px-8">
                {lead ? "No other reasons" : "All checks satisfied"}
              </p>
            ) : (
              <ul className="divide-y divide-line">
                {others.map((reason, idx) => {
                  const active = userHighlightedPath === reason.path;
                  return (
                    <li
                      key={`${reason.code}-${reason.subject_id}-${idx}`}
                      className={`grid grid-cols-[auto_minmax(0,1fr)] items-start gap-x-4 gap-y-2 px-6 py-4 sm:grid-cols-[88px_minmax(0,1fr)_auto] sm:px-8 ${active ? "bg-sky-soft/60" : ""}`}
                    >
                      <StatusBadge verdict={reason.severity} size="sm" />
                      <div className="min-w-0">
                        <p className="text-[14px] leading-snug break-words text-ink">{prettifyIds(reason.message)}</p>
                        <p className="mt-1 text-xs text-ink-3" title={reason.code}>
                          {humanizeCode(reason.code)}
                          {reason.evidence_ids.length > 0 && ` · ${reason.evidence_ids.length} evidence`}
                          {reason.gap_ids.length > 0 && ` · ${reason.gap_ids.length} gaps`}
                        </p>
                        <ReasonAnnotation reason={reason} />
                      </div>
                      <button
                        type="button"
                        onClick={() => {
                          setUserHighlightedPath(reason.path);
                          selectNodeAndExplain(reason.subject_id);
                        }}
                        className="col-start-2 inline-flex h-8 items-center gap-1 justify-self-start rounded-lg px-2 text-[13px] whitespace-nowrap text-sky-ink transition-colors hover:bg-sky-soft sm:col-start-auto sm:justify-self-end"
                      >
                        Trace {reason.path.length} {reason.path.length === 1 ? "hop" : "hops"}
                        <ArrowRight size={14} strokeWidth={1.5} aria-hidden="true" />
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line bg-raised/50 px-6 py-3 sm:px-8">
            <p className="text-xs text-ink-3">
              Deterministic policy evaluation, not legal advice{activeAudit.synthetic ? " · synthetic data" : ""}
            </p>
          </div>
        </section>
        {inspector}
      </div>
      <div className="mt-6">
        <PolicyComparison policies={policies} selectedId={selectedPolicyId} />
      </div>
      </div>
    );
  })();

  // ---------------------------------------------------------------- EXPLAIN

  const explainReasons = (activeAudit?.reasons ?? []).filter(
    (r) => r.code === "UNDECLARED_ROOT" || r.code === "FOUNDATION_ROOT_EVIDENCED",
  );

  const explainStage = !activeLineage ? (
    <EmptyState title="No lineage yet">Run an audit first, or open Real evidence to explore captured lineage offline.</EmptyState>
  ) : (
    <div>
    {explainReasons.length > 0 && (
      <ul aria-label="Foundation evidence notes" className="mb-5 space-y-2 rounded-xl border border-line bg-white px-4 py-3">
        {explainReasons.map((r, i) => (
          <li key={`${r.code}-${r.subject_id}-${i}`}>
            <p className="text-[13px] text-ink">{prettifyIds(r.message)}</p>
            <ReasonAnnotation reason={r} />
          </li>
        ))}
      </ul>
    )}
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_360px]">
      <div className="min-w-0 space-y-6">
        <section aria-label="Lineage graph" className={`${panel} h-[430px] overflow-hidden sm:h-[520px] lg:h-[min(560px,66vh)]`}>
          <LineageGraphCanvas
            graph={activeLineage}
            selectedNodeId={selectedNodeId}
            highlightedPath={highlightedPath}
            onSelectNode={selectNodeAndExplain}
          />
        </section>
        {activeComparisonRows.length > 0 && (
          <EvidenceComparisonPanel
            rows={activeComparisonRows}
            selectedRevisionId={selectedNodeId}
            onSelectRevision={selectNodeAndExplain}
          />
        )}
        {dataMode === "real-evidence" && (
          <WasmWorkbenchPanel
            snapshot={activeRealCase.wasmSnapshot}
            targetRevisionId={activeRealCase.target_revision_id}
          />
        )}
        {dataMode !== "real-evidence" && (
          <div className="flex justify-end">
            {nextStageButton("Find a replacement")}
          </div>
        )}
      </div>
      {inspector}
    </div>
    </div>
  );

  // ---------------------------------------------------------------- REPLACE

  const requirementKeys = Array.from(
    new Set(activeReplacements.flatMap((c) => Object.keys(c.requirement_checks))),
  );

  // Slot-level verdicts on both sides, so the figure compares like with like.
  const simSlotBefore = activeSimulation
    ? activeSimulation.original.slots.find((s) => s.slot_id === activeSimulation.slot_id)?.result.verdict ??
      activeSimulation.original.verdict
    : null;

  const simSlotAfter = activeSimulation
    ? activeSimulation.candidate.slots.find((s) => s.slot_id === activeSimulation.slot_id)?.result.verdict ??
      activeSimulation.candidate.verdict
    : null;

  const candidatesTarget =
    dataMode === "live" && liveAudit?.subject.application_id && liveAudit.subject.slot_id
      ? { app: liveAudit.subject.application_id, slot: liveAudit.subject.slot_id }
      : null;

  const replaceStage =
    activeReplacements.length === 0 && replacementsError && candidatesTarget ? (
      <EmptyState
        title="Candidates did not load"
        action={
          <button
            type="button"
            data-testid="load-candidates-btn"
            disabled={coolingDown}
            onClick={() => void loadReplacements(candidatesTarget.app, candidatesTarget.slot)}
            className={secondaryBtn}
          >
            <RotateCcw size={14} strokeWidth={1.5} aria-hidden="true" />
            {coolingDown ? `Retry in ${retryIn}s` : "Load candidates"}
          </button>
        }
      >
        {replacementsError}
      </EmptyState>
    ) : activeReplacements.length === 0 ? (
      <EmptyState title="No candidates yet">
        {dataMode === "real-evidence"
          ? "Candidate ranking and simulation need the live API."
          : "Audit a project manifest to rank replacements for its slot."}
      </EmptyState>
    ) : (
      <div className="space-y-6">
        {policyNotes}
        <section aria-label="Replacement candidates" className={`${panel} overflow-hidden`}>
          <div className="flex flex-wrap items-baseline justify-between gap-2 px-6 pt-5 pb-3">
            <h2 className="text-[17px] font-medium text-ink">Candidates for this slot</h2>
            <p className="text-xs text-ink-3">Simulated in a native Relate transaction, always rolled back</p>
          </div>
          <CandidateGroups
            candidates={activeReplacements}
            parseName={parseRevision}
            requirementKeys={requirementKeys}
            requirementLabel={(k) => REQUIREMENT_LABELS[k] ?? humanizeCode(k.replace(/-/g, "_"))}
            renderCheck={(v) => <CheckCell value={v} />}
            isSimulated={(c) => activeSimulation?.candidate_revision_id === c.revision_id}
            renderAction={(cand) => (
              <button
                type="button"
                data-testid={`simulate-btn-${cand.rank}`}
                disabled={loading === "simulate" || coolingDown}
                onClick={() => {
                  if (dataMode === "live") void runLiveSimulation(cand.revision_id);
                }}
                className={secondaryBtn}
              >
                {simulatingId === cand.revision_id ? (
                  <Loader2 size={14} className="animate-spin" aria-hidden="true" />
                ) : (
                  <RotateCcw size={14} strokeWidth={1.5} aria-hidden="true" />
                )}
                Simulate
              </button>
            )}
          />
        </section>

        {activeSimulation && simSlotAfter && (
          <section
            data-testid="simulation-rollback-card"
            aria-label="Simulation rollback check"
            className={`${panel} stage-enter grid gap-6 p-6 sm:p-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]`}
          >
            <div>
              <h2 className="text-[13px] text-ink-3">Simulation rollback check</h2>
              <div className="mt-4 flex flex-wrap items-center gap-5">
                <span data-testid="simulation-before-verdict">
                  <VerdictMark verdict={simSlotBefore ?? activeSimulation.original.verdict} size="md" />
                </span>
                <ArrowRight size={24} strokeWidth={1.5} className="text-ink-3" aria-hidden="true" />
                {/* The animation replays whatever the API returned for the slot; nothing is assumed. */}
                <span data-testid="simulation-after-verdict">
                  <VerdictMark verdict={simSlotAfter} animate />
                </span>
              </div>
              {simSlotBefore === simSlotAfter && (
                <p className="mt-3 text-[13px] text-ink-3">Verdict unchanged by this replacement</p>
              )}
              <p className="mt-4 text-[14px] text-ink-2">
                {parseRevision(activeSimulation.original_revision_id).name}
                <span className="text-ink-3"> → </span>
                {parseRevision(activeSimulation.candidate_revision_id).name}
              </p>
            </div>
            <div className="lg:border-l lg:border-line lg:pl-8">
              <p className="flex items-center gap-2 text-[15px] text-ink">
                <Check size={18} strokeWidth={2} className={activeSimulation.rollback.restored ? "text-pass" : "text-ink-3"} aria-hidden="true" />
                {activeSimulation.rollback.restored ? "Graph restored after rollback" : "Rollback did not restore the graph"}
              </p>
              {(() => {
                const rb = activeSimulation.rollback;
                const match = rb.before_sha256 === rb.after_sha256;
                const steps: Array<[string, string, boolean]> = [
                  ["Before", rb.before_sha256, match],
                  ["During", rb.during_sha256, false],
                  ["After", rb.after_sha256, match],
                ];
                return (
                  <figure className="mt-5">
                    <ol className="grid grid-cols-[1fr_auto_1fr_auto_1fr] items-center gap-2">
                      {steps.map(([label, hash, same], i) => (
                        <li key={label} className="contents">
                          <div
                            className={`min-w-0 rounded-xl px-3 py-2.5 ${same ? "bg-sky-soft ring-1 ring-sky/30 ring-inset" : "bg-raised"}`}
                            title={hash}
                          >
                            <p className="text-xs text-ink-3">{label}</p>
                            <p className="mt-0.5 truncate font-mono text-[13px] text-ink">{hash.slice(0, 10)}</p>
                          </div>
                          {i < steps.length - 1 && (
                            <ArrowRight size={14} strokeWidth={1.5} className="text-ink-3" aria-hidden="true" />
                          )}
                        </li>
                      ))}
                    </ol>
                    <figcaption className="mt-2 text-xs text-ink-3">
                      {match
                        ? "Store hash before and after match; it changed only inside the transaction"
                        : "Store hash before and after differ"}
                    </figcaption>
                  </figure>
                );
              })()}
              <p className="mt-3 text-[13px] text-ink-2">
                {activeSimulation.persisted_changes ? "Changes persisted to the store" : "Nothing persisted to the store"}
              </p>
              <div className="mt-5">
                {nextStageButton("Certify this decision")}
              </div>
            </div>
          </section>
        )}
      </div>
    );

  // ---------------------------------------------------------------- VERIFY

  const verifyStage = (
    <div>
    {illustrativeSelected && <IllustrativeBanner policy={selectedPolicy} />}
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
      <section aria-label="Certificate" className={`${panel} p-6 sm:p-8`}>
        <h2 className="text-[17px] font-medium text-ink">Certificate</h2>
        <p className="mt-1 text-[14px] text-ink-2">
          A portable bundle whose verdict is recomputed offline, with no LLM and no network.
        </p>

        {dataMode === "live" ? (
          <div className="mt-6 space-y-5">
            {exportableDecisionId ? (
              <div>
                <button
                  type="button"
                  data-testid="export-cert-btn"
                  disabled={loading === "export" || coolingDown}
                  onClick={() => void runLiveExport()}
                  className={primaryBtn}
                >
                  {loading === "export" ? (
                    <Loader2 size={16} className="animate-spin" aria-hidden="true" />
                  ) : (
                    <FileCheck2 size={16} strokeWidth={1.5} aria-hidden="true" />
                  )}
                  Export certificate
                </button>
                <p className="mt-2 font-mono text-[11px] text-ink-3">
                  decision {exportableDecisionId.slice(0, 24)}…{liveSimulation ? " (simulated replacement)" : ""}
                </p>
              </div>
            ) : (
              <p className="text-[14px] text-ink-3">Run an audit to get an exportable decision.</p>
            )}

            {liveExport && (
              <dl
                data-testid="export-cert-result"
                className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 rounded-xl bg-raised px-4 py-3 font-mono text-xs"
              >
                <dt className="text-ink-3">bundle</dt>
                <dd className="break-all text-ink">{liveExport.bundle_path}</dd>
                <dt className="text-ink-3">sha256</dt>
                <dd className="break-all text-ink">{liveExport.bundle_sha256}</dd>
              </dl>
            )}

            <div>
              <span className={labelClass}>Bundle path</span>
              <div className="flex gap-2">
                <input
                  type="text"
                  aria-label="Certificate bundle directory path"
                  value={bundlePathInput}
                  onChange={(e) => setBundlePathInput(e.target.value)}
                  placeholder="Export first, or paste a bundle path"
                  className={`${fieldClass} font-mono text-[13px]`}
                />
                <button
                  type="button"
                  data-testid="verify-cert-btn"
                  disabled={loading === "verify" || coolingDown || !bundlePathInput.trim()}
                  onClick={() => void runLiveVerify()}
                  className={`${secondaryBtn} h-10 shrink-0`}
                >
                  {loading === "verify" && <Loader2 size={14} className="animate-spin" aria-hidden="true" />}
                  Verify offline
                </button>
              </div>
            </div>
          </div>
        ) : (
          <p className="mt-6 text-[14px] text-ink-3">
            {dataMode === "synthetic-fixture"
              ? "Showing the fixture's recorded verification result."
              : "Certificates need the live API."}
          </p>
        )}
      </section>

      <section aria-label="Verification result" className={`${panel} p-6 sm:p-8`}>
        {activeVerification ? (
          <div data-testid="verification-result-card" className="stage-enter">
            <div className="flex items-center justify-between gap-4">
              <h2 className="text-[13px] text-ink-3">Offline replay</h2>
              <VerificationBadge status={activeVerification.status} />
            </div>
            <dl className="mt-6 grid grid-cols-[1fr_auto_1fr] items-end gap-4">
              <div>
                <dt className="text-xs text-ink-3">Claimed</dt>
                <dd className="mt-2">
                  <span className="sr-only">claimed: {activeVerification.claimed_verdict ?? "none"}</span>
                  {activeVerification.claimed_verdict ? (
                    <span aria-hidden="true"><VerdictMark verdict={activeVerification.claimed_verdict} size="md" /></span>
                  ) : (
                    <span className="text-[28px] text-ink-3">—</span>
                  )}
                </dd>
              </div>
              <span aria-hidden="true" className="pb-1 text-[28px] leading-none text-ink-3">
                {activeVerification.claimed_verdict === activeVerification.recomputed_verdict ? "=" : "≠"}
              </span>
              <div>
                <dt className="text-xs text-ink-3">Recomputed</dt>
                <dd className="mt-2">
                  <span className="sr-only">recomputed: {activeVerification.recomputed_verdict ?? "none"}</span>
                  {activeVerification.recomputed_verdict ? (
                    <span aria-hidden="true"><VerdictMark verdict={activeVerification.recomputed_verdict} size="md" /></span>
                  ) : (
                    <span className="text-[28px] text-ink-3">—</span>
                  )}
                </dd>
              </div>
            </dl>
            <dl className="mt-6 flex flex-wrap gap-px overflow-hidden rounded-xl border border-line bg-line">
              {Object.entries(activeVerification.checked).map(([k, v]) => (
                <div key={k} className="flex min-w-[128px] flex-1 basis-[30%] flex-col-reverse bg-white px-4 py-3">
                  <dt className="mt-1.5 text-xs text-ink-3">
                    {humanizeCode(k.replace(/\[(.*)\]/, "_$1"))}
                  </dt>
                  <dd className="tabular text-[22px] leading-none font-medium text-ink">{v}</dd>
                </div>
              ))}
            </dl>
            {activeVerification.problems.length > 0 && (
              <ul className="mt-4 space-y-1 text-[13px] text-block">
                {activeVerification.problems.map((p) => (
                  <li key={p}>{p}</li>
                ))}
              </ul>
            )}
            <p className="mt-4 text-xs leading-relaxed text-ink-3">
              {activeVerification.note.replace(/`/g, "").replace(/\s*\(use --refetch\)/g, "")}
            </p>
          </div>
        ) : (
          <div className="flex h-full min-h-[240px] items-center justify-center text-center">
            <p className="text-[14px] text-ink-3">No certificate verified yet</p>
          </div>
        )}
      </section>
    </div>
    </div>
  );

  const stageView =
    stage === "AUDIT" ? auditStage : stage === "EXPLAIN" ? explainStage : stage === "REPLACE" ? replaceStage : verifyStage;

  return (
    <div className="workspace-shell min-h-screen text-ink" data-provenance={provenance}>
      <div className="workspace-wrap">
        {header}
        {stageNav}
        <div className="pt-4 sm:pt-5">{subjectPanel}</div>
        <main
          key={`${stage}-${dataMode}`}
          aria-busy={loading !== null}
          className={`stage-enter pt-5 pb-16 transition-opacity sm:pt-8 ${loading === "audit" ? "opacity-60" : ""}`}
        >
          {stageView}
        </main>
      </div>
    </div>
  );
}
