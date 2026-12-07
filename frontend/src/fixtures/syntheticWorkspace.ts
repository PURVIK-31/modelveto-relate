import type {
  AuditResult,
  EvidenceRecord,
  LicenseClaim,
  PolicySummary,
  ReplacementCandidate,
  SimulationResult,
  VerificationResult,
} from "../contracts/models";

export interface SyntheticScenarioBundle {
  id: string;
  label: string;
  isSyntheticFixture: true;
  inputType: "model" | "project";
  subjectLabel: string;
  audit: AuditResult;
  evidenceById: Record<string, EvidenceRecord>;
  claimsBySubject: Record<string, LicenseClaim[]>;
  replacements: ReplacementCandidate[];
  simulation: SimulationResult | null;
  verification: VerificationResult;
  certificateSummary: {
    bundle_path: string;
    bundle_sha256: string;
    format: "mv-cert/0.1";
    evidence_count: number;
    gap_count: number;
  };
}

export const SYNTHETIC_POLICIES: PolicySummary[] = [
  {
    id: "policy:strict-permissive@1",
    name: "strict-permissive",
    version: 1,
    sha256: "a1b2c3d4e5f60718293a4b5c6d7e8f90123456789abcdef0123456789abcdef0",
    description:
      "SYNTHETIC FIXTURE — Only selected permissive licenses (apache-2.0, mit, bsd-3-clause) anywhere in lineage.",
  },
  {
    id: "policy:internal-research@1",
    name: "internal-research",
    version: 1,
    sha256: "f0e1d2c3b4a5968778695a4b3c2d1e0f123456789abcdef0123456789abcdef1",
    description:
      "SYNTHETIC FIXTURE — Allows permissive and research-only non-commercial weights for offline evaluation.",
  },
];

const EV_CARD_LEAF =
  "ev:1111111111111111111111111111111111111111111111111111111111111111";
const EV_GGUF_LEAF =
  "ev:2222222222222222222222222222222222222222222222222222222222222222";
const EV_CARD_ROOT =
  "ev:3333333333333333333333333333333333333333333333333333333333333333";
const EV_CARD_ALT =
  "ev:4444444444444444444444444444444444444444444444444444444444444444";

const REV_LEAF =
  "hf:synthetic-org/chat-quant-gguf@9217f5db79a29953eb74d5343926648285ec7e67";
const REV_MID =
  "hf:synthetic-org/chat-instruct@7717f5db79a29953eb74d5343926648285ec7e67";
const REV_ROOT_BLOCK =
  "hf:synthetic-lab/base-noncommercial@5517f5db79a29953eb74d5343926648285ec7e67";
const REV_ALT_PASS =
  "hf:synthetic-org/permissive-chat-gguf@aa17f5db79a29953eb74d5343926648285ec7e67";
const REV_ALT_ROOT =
  "hf:synthetic-org/permissive-base@bb17f5db79a29953eb74d5343926648285ec7e67";
const REV_UNKNOWN_MODEL =
  "hf:synthetic-org/ambiguous-merge@cc17f5db79a29953eb74d5343926648285ec7e67";

const SHARED_EVIDENCE: Record<string, EvidenceRecord> = {
  [EV_CARD_LEAF]: {
    id: EV_CARD_LEAF,
    source_kind: "model_card",
    url: "https://huggingface.co/synthetic-org/chat-quant-gguf/resolve/9217f5db79a29953eb74d5343926648285ec7e67/README.md",
    revision_sha: "9217f5db79a29953eb74d5343926648285ec7e67",
    subject_id: REV_LEAF,
    field: "cardData.license",
    raw_value: "apache-2.0",
    raw_truncated: false,
    normalized_value: "apache-2.0",
    content_sha256:
      "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    retrieved_at: "2026-12-06T09:00:00Z",
    parser: "modelveto-card",
    parser_version: "0.1.0",
    status: "ok",
    bytes_read: 1420,
    synthetic: true,
  },
  [EV_GGUF_LEAF]: {
    id: EV_GGUF_LEAF,
    source_kind: "gguf_header",
    url: "https://huggingface.co/synthetic-org/chat-quant-gguf/resolve/9217f5db79a29953eb74d5343926648285ec7e67/model-q4.gguf",
    revision_sha: "9217f5db79a29953eb74d5343926648285ec7e67",
    subject_id: REV_LEAF,
    field: "general.license",
    raw_value: "cc-by-nc-4.0",
    raw_truncated: false,
    normalized_value: "cc-by-nc-4.0",
    content_sha256:
      "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
    retrieved_at: "2026-12-06T09:00:02Z",
    parser: "@huggingface/gguf",
    parser_version: "0.4.6",
    status: "ok",
    bytes_read: 4000000,
    synthetic: true,
  },
  [EV_CARD_ROOT]: {
    id: EV_CARD_ROOT,
    source_kind: "license_file",
    url: "https://huggingface.co/synthetic-lab/base-noncommercial/resolve/5517f5db79a29953eb74d5343926648285ec7e67/LICENSE",
    revision_sha: "5517f5db79a29953eb74d5343926648285ec7e67",
    subject_id: REV_ROOT_BLOCK,
    field: "license_file.header",
    raw_value: "Creative Commons Attribution-NonCommercial 4.0 International",
    raw_truncated: false,
    normalized_value: "cc-by-nc-4.0",
    content_sha256:
      "cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc",
    retrieved_at: "2026-12-06T09:00:05Z",
    parser: "modelveto-license",
    parser_version: "0.1.0",
    status: "ok",
    bytes_read: 2048,
    synthetic: true,
  },
  [EV_CARD_ALT]: {
    id: EV_CARD_ALT,
    source_kind: "model_card",
    url: "https://huggingface.co/synthetic-org/permissive-chat-gguf/resolve/aa17f5db79a29953eb74d5343926648285ec7e67/README.md",
    revision_sha: "aa17f5db79a29953eb74d5343926648285ec7e67",
    subject_id: REV_ALT_PASS,
    field: "cardData.license",
    raw_value: "apache-2.0",
    raw_truncated: false,
    normalized_value: "apache-2.0",
    content_sha256:
      "dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd",
    retrieved_at: "2026-12-06T09:00:10Z",
    parser: "modelveto-card",
    parser_version: "0.1.0",
    status: "ok",
    bytes_read: 1180,
    synthetic: true,
  },
};

export const SYNTHETIC_SCENARIOS: SyntheticScenarioBundle[] = [
  {
    id: "synthetic-block-lineage",
    label: "SYNTHETIC FIXTURE: Support Bot (BLOCK — Upstream Non-Commercial + Claim Conflict)",
    isSyntheticFixture: true,
    inputType: "project",
    subjectLabel: "app:support-bot / slot:support-bot/chat",
    audit: {
      decision_id: "dec:synthetic_block_001",
      verdict: "BLOCK",
      approved: false,
      subject: {
        revision_id: REV_LEAF,
        application_id: "app:support-bot",
        slot_id: "slot:support-bot/chat",
        artifact_ids: [
          "art:synthetic-org/chat-quant-gguf@9217f5db79a29953eb74d5343926648285ec7e67/model-q4.gguf",
        ],
      },
      policy_id: "policy:strict-permissive@1",
      reasons: [
        {
          code: "LICENSE_NOT_ALLOWED",
          severity: "BLOCK",
          rule_id: "rule:strict-permissive@1/license-allowlist",
          subject_id: REV_ROOT_BLOCK,
          evidence_ids: [EV_CARD_ROOT],
          gap_ids: [],
          path: [REV_LEAF, REV_MID, REV_ROOT_BLOCK],
          message:
            "SYNTHETIC FIXTURE: Ancestor synthetic-lab/base-noncommercial declares cc-by-nc-4.0, which is outside strict-permissive allowlist.",
        },
        {
          code: "CONTRADICTORY_LICENSE_EVIDENCE",
          severity: "UNKNOWN",
          rule_id: "rule:strict-permissive@1/license-allowlist",
          subject_id: REV_LEAF,
          evidence_ids: [EV_CARD_LEAF, EV_GGUF_LEAF],
          gap_ids: [],
          path: [REV_LEAF],
          message:
            "SYNTHETIC FIXTURE: Model card claims apache-2.0 while GGUF header general.license declares cc-by-nc-4.0.",
        },
        {
          code: "PARENT_REVISION_NOT_PINNED_BY_SOURCE",
          severity: "INFO",
          rule_id: "rule:strict-permissive@1/ancestry-complete",
          subject_id: REV_MID,
          evidence_ids: [],
          gap_ids: ["gap:synthetic_missing_header"],
          path: [REV_LEAF, REV_MID],
          message:
            "SYNTHETIC FIXTURE: Parent base_model declared by repo name only (resolved to head at fetch time).",
        },
      ],
      gaps: [
        {
          id: "gap:synthetic_missing_header",
          subject_id: REV_MID,
          kind: "missing_license",
          detail:
            "SYNTHETIC FIXTURE: No LICENSE file found at pinned revision 7717f5db.",
        },
      ],
      lineage: {
        truncated: false,
        nodes: [
          {
            id: "app:support-bot",
            label: "Application",
            props: { name: "Support Bot (SYNTHETIC FIXTURE)", synthetic: true },
          },
          {
            id: "slot:support-bot/chat",
            label: "DependencySlot",
            props: { name: "chat", task: "text-generation" },
          },
          {
            id: REV_LEAF,
            label: "ModelRevision",
            props: {
              repo_id: "synthetic-org/chat-quant-gguf",
              revision_sha: "9217f5db79a29953eb74d5343926648285ec7e67",
              verdict: "UNKNOWN",
            },
          },
          {
            id: REV_MID,
            label: "ModelRevision",
            props: {
              repo_id: "synthetic-org/chat-instruct",
              revision_sha: "7717f5db79a29953eb74d5343926648285ec7e67",
              verdict: "UNKNOWN",
            },
          },
          {
            id: REV_ROOT_BLOCK,
            label: "ModelRevision",
            props: {
              repo_id: "synthetic-lab/base-noncommercial",
              revision_sha: "5517f5db79a29953eb74d5343926648285ec7e67",
              verdict: "BLOCK",
            },
          },
          {
            id: "gap:synthetic_missing_header",
            label: "EvidenceGap",
            props: { kind: "missing_license" },
          },
        ],
        edges: [
          {
            source: "app:support-bot",
            target: "slot:support-bot/chat",
            type: "HAS_SLOT",
            props: {},
          },
          {
            source: "slot:support-bot/chat",
            target: REV_LEAF,
            type: "USES",
            props: {},
          },
          {
            source: REV_LEAF,
            target: REV_MID,
            type: "DERIVED_FROM",
            props: { relation: "quantized", parent_basis: "pinned_by_source" },
          },
          {
            source: REV_MID,
            target: REV_ROOT_BLOCK,
            type: "DERIVED_FROM",
            props: { relation: "finetune", parent_basis: "declared_repo_only" },
          },
          {
            source: REV_MID,
            target: "gap:synthetic_missing_header",
            type: "HAS_GAP",
            props: {},
          },
          {
            source: REV_LEAF,
            target: REV_LEAF,
            type: "CONFLICTS_WITH",
            props: { reason: "model_card (apache-2.0) vs gguf_header (cc-by-nc-4.0)" },
          },
        ],
      },
      evidence_ids: [EV_CARD_LEAF, EV_GGUF_LEAF, EV_CARD_ROOT],
      engine_version: "0.1.0-synthetic",
      evidence_set_sha256:
        "eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee",
      synthetic: true,
    },
    evidenceById: SHARED_EVIDENCE,
    claimsBySubject: {
      [REV_LEAF]: [
        {
          id: "lc:synthetic_leaf_card",
          subject_id: REV_LEAF,
          asserted_by: "model_card",
          value_raw: "apache-2.0",
          value_normalized: "apache-2.0",
          recognized: true,
          status: "ok",
          evidence_ids: [EV_CARD_LEAF],
        },
        {
          id: "lc:synthetic_leaf_gguf",
          subject_id: REV_LEAF,
          asserted_by: "gguf_header",
          value_raw: "cc-by-nc-4.0",
          value_normalized: "cc-by-nc-4.0",
          recognized: true,
          status: "ok",
          evidence_ids: [EV_GGUF_LEAF],
        },
      ],
      [REV_ROOT_BLOCK]: [
        {
          id: "lc:synthetic_root_license",
          subject_id: REV_ROOT_BLOCK,
          asserted_by: "license_file",
          value_raw: "Creative Commons Attribution-NonCommercial 4.0 International",
          value_normalized: "cc-by-nc-4.0",
          recognized: true,
          status: "ok",
          evidence_ids: [EV_CARD_ROOT],
        },
      ],
    },
    replacements: [
      {
        revision_id: REV_ALT_PASS,
        rank: 1,
        verdict: "PASS",
        requirement_checks: {
          task: "PASS",
          max_params: "PASS",
          allowed_formats: "PASS",
        },
        reasons: [],
        compatibility_note:
          "SYNTHETIC FIXTURE — Policy and declared-requirement fit only; functional equivalence is not tested.",
      },
      {
        revision_id: REV_UNKNOWN_MODEL,
        rank: 2,
        verdict: "UNKNOWN",
        requirement_checks: {
          task: "PASS",
          max_params: "UNKNOWN",
          allowed_formats: "PASS",
        },
        reasons: [
          {
            code: "UNRESOLVED_PARENT",
            severity: "UNKNOWN",
            rule_id: "rule:strict-permissive@1/ancestry-complete",
            subject_id: REV_UNKNOWN_MODEL,
            evidence_ids: [],
            gap_ids: ["gap:synthetic_unresolved"],
            path: [REV_UNKNOWN_MODEL],
            message:
              "SYNTHETIC FIXTURE: One merge parent is gated and could not be resolved.",
          },
        ],
        compatibility_note:
          "SYNTHETIC FIXTURE — Policy and declared-requirement fit only; functional equivalence is not tested.",
      },
    ],
    simulation: {
      application_id: "app:support-bot",
      slot_id: "slot:support-bot/chat",
      original_revision_id: REV_LEAF,
      candidate_revision_id: REV_ALT_PASS,
      candidate_artifact_id:
        "art:synthetic-org/permissive-chat-gguf@aa17f5db79a29953eb74d5343926648285ec7e67/model-q4.gguf",
      original: {
        application_id: "app:support-bot",
        synthetic: true,
        verdict: "BLOCK",
        approved: false,
        slots: [],
        policy_id: "policy:strict-permissive@1",
        engine_version: "0.1.0-synthetic",
      },
      candidate: {
        application_id: "app:support-bot",
        synthetic: true,
        verdict: "PASS",
        approved: true,
        slots: [],
        policy_id: "policy:strict-permissive@1",
        engine_version: "0.1.0-synthetic",
      },
      rollback: {
        before_sha256:
          "1010101010101010101010101010101010101010101010101010101010101010",
        during_sha256:
          "2020202020202020202020202020202020202020202020202020202020202020",
        after_sha256:
          "1010101010101010101010101010101010101010101010101010101010101010",
        intermediate_differed: true,
        restored: true,
      },
      persisted_changes: false,
    },
    verification: {
      status: "VERIFIED",
      claimed_verdict: "BLOCK",
      recomputed_verdict: "BLOCK",
      problems: [],
      checked: { evidence_files: 3, claims: 3, gaps: 1, nodes: 6 },
      modes: { offline: true },
      refetch: null,
      note: "SYNTHETIC FIXTURE — Integrity and recomputation only; does not authenticate the bundle creator or upstream claims.",
    },
    certificateSummary: {
      bundle_path: "data/certificates/synthetic-support-bot-block",
      bundle_sha256:
        "9f8e7d6c5b4a39281706f5e4d3c2b1a09f8e7d6c5b4a39281706f5e4d3c2b1a0",
      format: "mv-cert/0.1",
      evidence_count: 3,
      gap_count: 1,
    },
  },
  {
    id: "synthetic-unknown-unresolved",
    label: "SYNTHETIC FIXTURE: Ambiguous Merge (UNKNOWN — Unresolved Parent)",
    isSyntheticFixture: true,
    inputType: "model",
    subjectLabel: "synthetic-org/ambiguous-merge",
    audit: {
      decision_id: "dec:synthetic_unknown_002",
      verdict: "UNKNOWN",
      approved: false,
      subject: {
        revision_id: REV_UNKNOWN_MODEL,
        application_id: null,
        slot_id: null,
        artifact_ids: [],
      },
      policy_id: "policy:strict-permissive@1",
      reasons: [
        {
          code: "UNRESOLVED_PARENT",
          severity: "UNKNOWN",
          rule_id: "rule:strict-permissive@1/ancestry-complete",
          subject_id: REV_UNKNOWN_MODEL,
          evidence_ids: [],
          gap_ids: ["gap:synthetic_unresolved"],
          path: [REV_UNKNOWN_MODEL],
          message:
            "SYNTHETIC FIXTURE: Declared merge parent synthetic-gated/private-base is gated and unresolved.",
        },
      ],
      gaps: [
        {
          id: "gap:synthetic_unresolved",
          subject_id: REV_UNKNOWN_MODEL,
          kind: "unresolved_parent",
          detail:
            "SYNTHETIC FIXTURE: Parent repo returned gated/401; ModelVeto never bypasses gating.",
        },
      ],
      lineage: {
        truncated: false,
        nodes: [
          {
            id: REV_UNKNOWN_MODEL,
            label: "ModelRevision",
            props: {
              repo_id: "synthetic-org/ambiguous-merge",
              revision_sha: "cc17f5db79a29953eb74d5343926648285ec7e67",
              verdict: "UNKNOWN",
            },
          },
          {
            id: "gap:synthetic_unresolved",
            label: "EvidenceGap",
            props: { kind: "unresolved_parent" },
          },
        ],
        edges: [
          {
            source: REV_UNKNOWN_MODEL,
            target: "gap:synthetic_unresolved",
            type: "HAS_GAP",
            props: {},
          },
        ],
      },
      evidence_ids: [],
      engine_version: "0.1.0-synthetic",
      evidence_set_sha256:
        "ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff",
      synthetic: true,
    },
    evidenceById: SHARED_EVIDENCE,
    claimsBySubject: {},
    replacements: [],
    simulation: null,
    verification: {
      status: "VERIFIED",
      claimed_verdict: "UNKNOWN",
      recomputed_verdict: "UNKNOWN",
      problems: [],
      checked: { evidence_files: 0, claims: 0, gaps: 1, nodes: 2 },
      modes: { offline: true },
      refetch: null,
      note: "SYNTHETIC FIXTURE — Integrity and recomputation only; does not authenticate the bundle creator or upstream claims.",
    },
    certificateSummary: {
      bundle_path: "data/certificates/synthetic-ambiguous-merge-unknown",
      bundle_sha256:
        "1234567890abcdef1234567890abcdef1234567890abcdef1234567890abcdef",
      format: "mv-cert/0.1",
      evidence_count: 0,
      gap_count: 1,
    },
  },
  {
    id: "synthetic-pass-permissive",
    label: "SYNTHETIC FIXTURE: Permissive Chat GGUF (PASS)",
    isSyntheticFixture: true,
    inputType: "model",
    subjectLabel: "synthetic-org/permissive-chat-gguf",
    audit: {
      decision_id: "dec:synthetic_pass_003",
      verdict: "PASS",
      approved: true,
      subject: {
        revision_id: REV_ALT_PASS,
        application_id: null,
        slot_id: null,
        artifact_ids: [],
      },
      policy_id: "policy:strict-permissive@1",
      reasons: [],
      gaps: [],
      lineage: {
        truncated: false,
        nodes: [
          {
            id: REV_ALT_PASS,
            label: "ModelRevision",
            props: {
              repo_id: "synthetic-org/permissive-chat-gguf",
              revision_sha: "aa17f5db79a29953eb74d5343926648285ec7e67",
              verdict: "PASS",
            },
          },
          {
            id: REV_ALT_ROOT,
            label: "ModelRevision",
            props: {
              repo_id: "synthetic-org/permissive-base",
              revision_sha: "bb17f5db79a29953eb74d5343926648285ec7e67",
              verdict: "PASS",
            },
          },
        ],
        edges: [
          {
            source: REV_ALT_PASS,
            target: REV_ALT_ROOT,
            type: "DERIVED_FROM",
            props: { relation: "quantized", parent_basis: "pinned_by_source" },
          },
        ],
      },
      evidence_ids: [EV_CARD_ALT],
      engine_version: "0.1.0-synthetic",
      evidence_set_sha256:
        "9999999999999999999999999999999999999999999999999999999999999999",
      synthetic: true,
    },
    evidenceById: SHARED_EVIDENCE,
    claimsBySubject: {
      [REV_ALT_PASS]: [
        {
          id: "lc:synthetic_alt_card",
          subject_id: REV_ALT_PASS,
          asserted_by: "model_card",
          value_raw: "apache-2.0",
          value_normalized: "apache-2.0",
          recognized: true,
          status: "ok",
          evidence_ids: [EV_CARD_ALT],
        },
      ],
    },
    replacements: [],
    simulation: null,
    verification: {
      status: "VERIFIED",
      claimed_verdict: "PASS",
      recomputed_verdict: "PASS",
      problems: [],
      checked: { evidence_files: 1, claims: 1, gaps: 0, nodes: 2 },
      modes: { offline: true },
      refetch: null,
      note: "SYNTHETIC FIXTURE — Integrity and recomputation only; does not authenticate the bundle creator or upstream claims.",
    },
    certificateSummary: {
      bundle_path: "data/certificates/synthetic-permissive-pass",
      bundle_sha256:
        "abcdef1234567890abcdef1234567890abcdef1234567890abcdef1234567890",
      format: "mv-cert/0.1",
      evidence_count: 1,
      gap_count: 0,
    },
  },
];
