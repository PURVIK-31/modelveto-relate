import type {
  EvidenceGap,
  EvidenceRecord,
  LicenseClaim,
  LineageGraph,
} from "../contracts/models";
import type { DeterministicGraphSnapshot } from "../wasm/types";

/**
 * Real pinned Hugging Face evidence captured in data/evidence/feasibility-targeted-2026-12-06.json
 * and documented in FEASIBILITY_FINDINGS.md.
 *
 * IMPORTANT HONESTY RULE:
 * - No policy verdict is fabricated here. Policy evaluation requires MV-019 (FastAPI) or an
 *   offline-verified certificate bundle.
 * - Multi-hop ancestry queries run live in @relate/relate-wasm inside a Web Worker over this
 *   exact pinned snapshot.
 */

export interface RealEvidenceComparisonRow {
  revision_id: string;
  repo_id: string;
  revision_sha: string;
  card_license: string | null;
  gguf_license: string | null;
  artifact_path: string | null;
  card_parents: string[];
  gguf_base_models: string[];
  discrepancy_note: string | null;
  missing_fields: string[];
}

export interface RealEvidenceCase {
  id: string;
  title: string;
  summary: string;
  target_revision_id: string;
  target_repo_id: string;
  target_sha: string;
  comparison_rows: RealEvidenceComparisonRow[];
  lineage: LineageGraph;
  claimsBySubject: Record<string, LicenseClaim[]>;
  evidenceById: Record<string, EvidenceRecord>;
  gaps: EvidenceGap[];
  wasmSnapshot: DeterministicGraphSnapshot;
}

const ONELLM_LEAF =
  "hf:DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it-Q8_0-GGUF@a943905f9d0fe4bb21beaca5702b9e75cd9e16ba";
const ONELLM_MID =
  "hf:DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it@74f1e86e74e2f2d23176df07281d66eb5ba2b16a";
const ONELLM_ROOT =
  "hf:meta-llama/Llama-3.2-1B-Instruct@9213176726f574b556790deb65791e0c5aa438b6";

const DS_LLAMA_LEAF =
  "hf:unsloth/DeepSeek-R1-Distill-Llama-8B-GGUF@615f8936e16dfde29dcc00be71145d4d5ce8ed53";
const DS_LLAMA_MID =
  "hf:deepseek-ai/DeepSeek-R1-Distill-Llama-8B@6a6f4aa4197940add57724a7707d069478df56b1";

const DS_QWEN_LEAF =
  "hf:unsloth/DeepSeek-R1-Distill-Qwen-1.5B-GGUF@3cb4d15544a2a5e07439592b9a0965b6445fbd34";
const DS_QWEN_MID =
  "hf:deepseek-ai/DeepSeek-R1-Distill-Qwen-1.5B@530ca3e1ad39d440e182c2e4317aa40f012512fa";

const GEMMA_LEAF =
  "hf:lemuralabs/Gemma-2B-Uncensored-GGUF@6fa789156dcfa02b12afa823dbce86c740a7558f";
const GEMMA_MID =
  "hf:google/gemma-2-2b-it@299a8560bedf22ed1c72a8a11e7dce4a7f9f51f8";
const GEMMA_ROOT =
  "hf:google/gemma-2-2b@c5ebcd40d208330abc697524c919956e692655cf";

function ev(
  id: string,
  source_kind: EvidenceRecord["source_kind"],
  url: string,
  revision_sha: string,
  subject_id: string,
  field: string,
  raw_value: string | null,
  parser: string,
  parser_version: string,
  status: EvidenceRecord["status"] = "ok",
): EvidenceRecord {
  return {
    id,
    source_kind,
    url,
    revision_sha,
    subject_id,
    field,
    raw_value,
    raw_truncated: false,
    normalized_value: raw_value,
    content_sha256: null,
    retrieved_at: "2026-12-06T09:42:00Z",
    parser,
    parser_version,
    status,
    bytes_read: null,
    synthetic: false,
  };
}

export const REAL_EVIDENCE_CASES: RealEvidenceCase[] = [
  {
    id: "real-onellm-v1",
    title:
      "DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it-Q8_0-GGUF (2-hop ancestry to Meta Llama 3.2)",
    summary:
      "Lead demo case from FEASIBILITY_FINDINGS.md. Both the pinned GGUF card and GGUF header advertise apache-2.0, while 2-hop card ancestry and the GGUF base_model key point to meta-llama/Llama-3.2-1B-Instruct (llama3.2).",
    target_revision_id: ONELLM_LEAF,
    target_repo_id: "DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it-Q8_0-GGUF",
    target_sha: "a943905f9d0fe4bb21beaca5702b9e75cd9e16ba",
    comparison_rows: [
      {
        revision_id: ONELLM_LEAF,
        repo_id: "DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it-Q8_0-GGUF",
        revision_sha: "a943905f9d0fe4bb21beaca5702b9e75cd9e16ba",
        card_license: "apache-2.0",
        gguf_license: "apache-2.0",
        artifact_path: "onellm-doey-v1-llama-3.2-1b-it-q8_0.gguf",
        card_parents: ["DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it"],
        gguf_base_models: [
          "https://huggingface.co/meta-llama/Llama-3.2-1B-Instruct",
        ],
        discrepancy_note:
          "Card declares immediate fine-tune parent; GGUF header embeds upstream Meta base_model directly.",
        missing_fields: [],
      },
      {
        revision_id: ONELLM_MID,
        repo_id: "DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it",
        revision_sha: "74f1e86e74e2f2d23176df07281d66eb5ba2b16a",
        card_license: "apache-2.0",
        gguf_license: null,
        artifact_path: null,
        card_parents: ["meta-llama/Llama-3.2-1B-Instruct"],
        gguf_base_models: [],
        discrepancy_note: null,
        missing_fields: ["No GGUF artifact at intermediate fine-tune"],
      },
      {
        revision_id: ONELLM_ROOT,
        repo_id: "meta-llama/Llama-3.2-1B-Instruct",
        revision_sha: "9213176726f574b556790deb65791e0c5aa438b6",
        card_license: "llama3.2",
        gguf_license: null,
        artifact_path: null,
        card_parents: [],
        gguf_base_models: [],
        discrepancy_note:
          "Upstream foundation terms (llama3.2) differ from child apache-2.0 declarations.",
        missing_fields: ["config.json (401/403 gated)"],
      },
    ],
    lineage: {
      truncated: false,
      nodes: [
        {
          id: ONELLM_LEAF,
          label: "ModelRevision",
          props: {
            repo_id: "DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it-Q8_0-GGUF",
            revision_sha: "a943905f9d0fe4bb21beaca5702b9e75cd9e16ba",
            card_license: "apache-2.0",
            gguf_license: "apache-2.0",
          },
        },
        {
          id: ONELLM_MID,
          label: "ModelRevision",
          props: {
            repo_id: "DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it",
            revision_sha: "74f1e86e74e2f2d23176df07281d66eb5ba2b16a",
            card_license: "apache-2.0",
          },
        },
        {
          id: ONELLM_ROOT,
          label: "ModelRevision",
          props: {
            repo_id: "meta-llama/Llama-3.2-1B-Instruct",
            revision_sha: "9213176726f574b556790deb65791e0c5aa438b6",
            card_license: "llama3.2",
          },
        },
        {
          id: "gap:onellm-meta-config",
          label: "EvidenceGap",
          props: { kind: "unavailable_source" },
        },
      ],
      edges: [
        {
          source: ONELLM_LEAF,
          target: ONELLM_MID,
          type: "DERIVED_FROM",
          props: { relation: "quantized", source: "model_card" },
        },
        {
          source: ONELLM_MID,
          target: ONELLM_ROOT,
          type: "DERIVED_FROM",
          props: { relation: "finetune", source: "model_card" },
        },
        {
          source: ONELLM_LEAF,
          target: ONELLM_ROOT,
          type: "DERIVED_FROM",
          props: { relation: "unknown", source: "gguf_header" },
        },
        {
          source: ONELLM_ROOT,
          target: "gap:onellm-meta-config",
          type: "HAS_GAP",
          props: {},
        },
      ],
    },
    evidenceById: {
      "ev:real-onellm-leaf-card": ev(
        "ev:real-onellm-leaf-card",
        "model_card",
        "https://huggingface.co/DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it-Q8_0-GGUF/resolve/a943905f9d0fe4bb21beaca5702b9e75cd9e16ba/README.md",
        "a943905f9d0fe4bb21beaca5702b9e75cd9e16ba",
        ONELLM_LEAF,
        "cardData.license",
        "apache-2.0",
        "hub-crawler",
        "0.1.0",
      ),
      "ev:real-onellm-leaf-gguf": ev(
        "ev:real-onellm-leaf-gguf",
        "gguf_header",
        "https://huggingface.co/DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it-Q8_0-GGUF/resolve/a943905f9d0fe4bb21beaca5702b9e75cd9e16ba/onellm-doey-v1-llama-3.2-1b-it-q8_0.gguf",
        "a943905f9d0fe4bb21beaca5702b9e75cd9e16ba",
        ONELLM_LEAF,
        "general.license",
        "apache-2.0",
        "@huggingface/gguf",
        "0.4.6",
      ),
      "ev:real-onellm-mid-card": ev(
        "ev:real-onellm-mid-card",
        "model_card",
        "https://huggingface.co/DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it/resolve/74f1e86e74e2f2d23176df07281d66eb5ba2b16a/README.md",
        "74f1e86e74e2f2d23176df07281d66eb5ba2b16a",
        ONELLM_MID,
        "cardData.license",
        "apache-2.0",
        "hub-crawler",
        "0.1.0",
      ),
      "ev:real-onellm-root-card": ev(
        "ev:real-onellm-root-card",
        "model_card",
        "https://huggingface.co/meta-llama/Llama-3.2-1B-Instruct/resolve/9213176726f574b556790deb65791e0c5aa438b6/README.md",
        "9213176726f574b556790deb65791e0c5aa438b6",
        ONELLM_ROOT,
        "cardData.license",
        "llama3.2",
        "hub-crawler",
        "0.1.0",
      ),
    },
    claimsBySubject: {
      [ONELLM_LEAF]: [
        {
          id: "lc:real-onellm-leaf-card",
          subject_id: ONELLM_LEAF,
          asserted_by: "model_card",
          value_raw: "apache-2.0",
          value_normalized: "apache-2.0",
          recognized: true,
          status: "ok",
          evidence_ids: ["ev:real-onellm-leaf-card"],
        },
        {
          id: "lc:real-onellm-leaf-gguf",
          subject_id: ONELLM_LEAF,
          asserted_by: "gguf_header",
          value_raw: "apache-2.0",
          value_normalized: "apache-2.0",
          recognized: true,
          status: "ok",
          evidence_ids: ["ev:real-onellm-leaf-gguf"],
        },
      ],
      [ONELLM_MID]: [
        {
          id: "lc:real-onellm-mid-card",
          subject_id: ONELLM_MID,
          asserted_by: "model_card",
          value_raw: "apache-2.0",
          value_normalized: "apache-2.0",
          recognized: true,
          status: "ok",
          evidence_ids: ["ev:real-onellm-mid-card"],
        },
      ],
      [ONELLM_ROOT]: [
        {
          id: "lc:real-onellm-root-card",
          subject_id: ONELLM_ROOT,
          asserted_by: "model_card",
          value_raw: "llama3.2",
          value_normalized: "llama3.2",
          recognized: true,
          status: "ok",
          evidence_ids: ["ev:real-onellm-root-card"],
        },
      ],
    },
    gaps: [
      {
        id: "gap:onellm-meta-config",
        subject_id: ONELLM_ROOT,
        kind: "unavailable_source",
        detail:
          "meta-llama/Llama-3.2-1B-Instruct config.json returned 401/403 (gated); public README.md and LICENSE.txt were readable.",
      },
    ],
    wasmSnapshot: {
      schemaVersion: "mv-graph/0.2",
      synthetic: true,
      statements: [
        {
          cypher:
            "CREATE CONSTRAINT rev_id IF NOT EXISTS FOR (n:ModelRevision) REQUIRE n.id IS UNIQUE",
        },
        {
          cypher:
            "CREATE (leaf:ModelRevision {id: $leafId, repo_id: $leafRepo, card_license: 'apache-2.0', gguf_license: 'apache-2.0'}) " +
            "CREATE (mid:ModelRevision {id: $midId, repo_id: $midRepo, card_license: 'apache-2.0'}) " +
            "CREATE (root:ModelRevision {id: $rootId, repo_id: $rootRepo, card_license: 'llama3.2'}) " +
            "CREATE (leaf)-[:DERIVED_FROM {relation: 'quantized', source: 'model_card'}]->(mid) " +
            "CREATE (mid)-[:DERIVED_FROM {relation: 'finetune', source: 'model_card'}]->(root) " +
            "CREATE (leaf)-[:DERIVED_FROM {relation: 'unknown', source: 'gguf_header'}]->(root)",
          params: {
            leafId: ONELLM_LEAF,
            leafRepo: "DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it-Q8_0-GGUF",
            midId: ONELLM_MID,
            midRepo: "DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it",
            rootId: ONELLM_ROOT,
            rootRepo: "meta-llama/Llama-3.2-1B-Instruct",
          },
        },
      ],
    },
  },
  {
    id: "real-deepseek-llama-discrepancy",
    title:
      "unsloth/DeepSeek-R1-Distill-Llama-8B-GGUF (Card llama3.1 vs GGUF mit discrepancy)",
    summary:
      "Reproduced card-versus-GGUF license disagreement: pinned README declares llama3.1 while DeepSeek-R1-Distill-Llama-8B-Q4_K_M.gguf general.license declares mit.",
    target_revision_id: DS_LLAMA_LEAF,
    target_repo_id: "unsloth/DeepSeek-R1-Distill-Llama-8B-GGUF",
    target_sha: "615f8936e16dfde29dcc00be71145d4d5ce8ed53",
    comparison_rows: [
      {
        revision_id: DS_LLAMA_LEAF,
        repo_id: "unsloth/DeepSeek-R1-Distill-Llama-8B-GGUF",
        revision_sha: "615f8936e16dfde29dcc00be71145d4d5ce8ed53",
        card_license: "llama3.1",
        gguf_license: "mit",
        artifact_path: "DeepSeek-R1-Distill-Llama-8B-Q4_K_M.gguf",
        card_parents: ["deepseek-ai/DeepSeek-R1-Distill-Llama-8B"],
        gguf_base_models: [
          "https://huggingface.co/deepseek-ai/DeepSeek-R1-Distill-Llama-8B",
        ],
        discrepancy_note:
          "CONFLICT: Model card claims llama3.1 while GGUF header general.license claims mit.",
        missing_fields: [],
      },
      {
        revision_id: DS_LLAMA_MID,
        repo_id: "deepseek-ai/DeepSeek-R1-Distill-Llama-8B",
        revision_sha: "6a6f4aa4197940add57724a7707d069478df56b1",
        card_license: "mit",
        gguf_license: null,
        artifact_path: null,
        card_parents: [],
        gguf_base_models: [],
        discrepancy_note:
          "Pinned card omits structured base_model front matter (describes Llama 3.1 base in prose only).",
        missing_fields: ["cardData.base_model (missing structured parent)"],
      },
    ],
    lineage: {
      truncated: false,
      nodes: [
        {
          id: DS_LLAMA_LEAF,
          label: "ModelRevision",
          props: {
            repo_id: "unsloth/DeepSeek-R1-Distill-Llama-8B-GGUF",
            revision_sha: "615f8936e16dfde29dcc00be71145d4d5ce8ed53",
            card_license: "llama3.1",
            gguf_license: "mit",
          },
        },
        {
          id: DS_LLAMA_MID,
          label: "ModelRevision",
          props: {
            repo_id: "deepseek-ai/DeepSeek-R1-Distill-Llama-8B",
            revision_sha: "6a6f4aa4197940add57724a7707d069478df56b1",
            card_license: "mit",
          },
        },
        {
          id: "gap:ds-llama-no-structured-parent",
          label: "EvidenceGap",
          props: { kind: "missing_parent_declaration" },
        },
      ],
      edges: [
        {
          source: DS_LLAMA_LEAF,
          target: DS_LLAMA_MID,
          type: "DERIVED_FROM",
          props: { relation: "quantized", source: "model_card + gguf_header" },
        },
        {
          source: DS_LLAMA_LEAF,
          target: DS_LLAMA_LEAF,
          type: "CONFLICTS_WITH",
          props: { reason: "model_card (llama3.1) vs gguf_header (mit)" },
        },
        {
          source: DS_LLAMA_MID,
          target: "gap:ds-llama-no-structured-parent",
          type: "HAS_GAP",
          props: {},
        },
      ],
    },
    evidenceById: {
      "ev:real-ds-llama-card": ev(
        "ev:real-ds-llama-card",
        "model_card",
        "https://huggingface.co/unsloth/DeepSeek-R1-Distill-Llama-8B-GGUF/resolve/615f8936e16dfde29dcc00be71145d4d5ce8ed53/README.md",
        "615f8936e16dfde29dcc00be71145d4d5ce8ed53",
        DS_LLAMA_LEAF,
        "cardData.license",
        "llama3.1",
        "hub-crawler",
        "0.1.0",
      ),
      "ev:real-ds-llama-gguf": ev(
        "ev:real-ds-llama-gguf",
        "gguf_header",
        "https://huggingface.co/unsloth/DeepSeek-R1-Distill-Llama-8B-GGUF/resolve/615f8936e16dfde29dcc00be71145d4d5ce8ed53/DeepSeek-R1-Distill-Llama-8B-Q4_K_M.gguf",
        "615f8936e16dfde29dcc00be71145d4d5ce8ed53",
        DS_LLAMA_LEAF,
        "general.license",
        "mit",
        "@huggingface/gguf",
        "0.4.6",
      ),
      "ev:real-ds-llama-mid-card": ev(
        "ev:real-ds-llama-mid-card",
        "model_card",
        "https://huggingface.co/deepseek-ai/DeepSeek-R1-Distill-Llama-8B/resolve/6a6f4aa4197940add57724a7707d069478df56b1/README.md",
        "6a6f4aa4197940add57724a7707d069478df56b1",
        DS_LLAMA_MID,
        "cardData.license",
        "mit",
        "hub-crawler",
        "0.1.0",
      ),
    },
    claimsBySubject: {
      [DS_LLAMA_LEAF]: [
        {
          id: "lc:real-ds-llama-card",
          subject_id: DS_LLAMA_LEAF,
          asserted_by: "model_card",
          value_raw: "llama3.1",
          value_normalized: "llama3.1",
          recognized: true,
          status: "ok",
          evidence_ids: ["ev:real-ds-llama-card"],
        },
        {
          id: "lc:real-ds-llama-gguf",
          subject_id: DS_LLAMA_LEAF,
          asserted_by: "gguf_header",
          value_raw: "mit",
          value_normalized: "mit",
          recognized: true,
          status: "ok",
          evidence_ids: ["ev:real-ds-llama-gguf"],
        },
      ],
      [DS_LLAMA_MID]: [
        {
          id: "lc:real-ds-llama-mid-card",
          subject_id: DS_LLAMA_MID,
          asserted_by: "model_card",
          value_raw: "mit",
          value_normalized: "mit",
          recognized: true,
          status: "ok",
          evidence_ids: ["ev:real-ds-llama-mid-card"],
        },
      ],
    },
    gaps: [
      {
        id: "gap:ds-llama-no-structured-parent",
        subject_id: DS_LLAMA_MID,
        kind: "missing_parent_declaration",
        detail:
          "deepseek-ai/DeepSeek-R1-Distill-Llama-8B omits structured cardData.base_model in YAML front matter.",
      },
    ],
    wasmSnapshot: {
      schemaVersion: "mv-graph/0.2",
      synthetic: true,
      statements: [
        {
          cypher:
            "CREATE CONSTRAINT rev_id IF NOT EXISTS FOR (n:ModelRevision) REQUIRE n.id IS UNIQUE",
        },
        {
          cypher:
            "CREATE (leaf:ModelRevision {id: $leafId, repo_id: $leafRepo, card_license: 'llama3.1', gguf_license: 'mit'}) " +
            "CREATE (mid:ModelRevision {id: $midId, repo_id: $midRepo, card_license: 'mit'}) " +
            "CREATE (leaf)-[:DERIVED_FROM {relation: 'quantized', source: 'model_card'}]->(mid)",
          params: {
            leafId: DS_LLAMA_LEAF,
            leafRepo: "unsloth/DeepSeek-R1-Distill-Llama-8B-GGUF",
            midId: DS_LLAMA_MID,
            midRepo: "deepseek-ai/DeepSeek-R1-Distill-Llama-8B",
          },
        },
      ],
    },
  },
  {
    id: "real-deepseek-qwen-discrepancy",
    title:
      "unsloth/DeepSeek-R1-Distill-Qwen-1.5B-GGUF (Card apache-2.0 vs GGUF mit discrepancy)",
    summary:
      "Reproduced card-versus-GGUF license disagreement: pinned README declares apache-2.0 while DeepSeek-R1-Distill-Qwen-1.5B-Q4_K_M.gguf general.license declares mit.",
    target_revision_id: DS_QWEN_LEAF,
    target_repo_id: "unsloth/DeepSeek-R1-Distill-Qwen-1.5B-GGUF",
    target_sha: "3cb4d15544a2a5e07439592b9a0965b6445fbd34",
    comparison_rows: [
      {
        revision_id: DS_QWEN_LEAF,
        repo_id: "unsloth/DeepSeek-R1-Distill-Qwen-1.5B-GGUF",
        revision_sha: "3cb4d15544a2a5e07439592b9a0965b6445fbd34",
        card_license: "apache-2.0",
        gguf_license: "mit",
        artifact_path: "DeepSeek-R1-Distill-Qwen-1.5B-Q4_K_M.gguf",
        card_parents: ["deepseek-ai/DeepSeek-R1-Distill-Qwen-1.5B"],
        gguf_base_models: [
          "https://huggingface.co/deepseek-ai/DeepSeek-R1-Distill-Qwen-1.5B",
        ],
        discrepancy_note:
          "CONFLICT: Model card claims apache-2.0 while GGUF header general.license claims mit.",
        missing_fields: [],
      },
    ],
    lineage: {
      truncated: false,
      nodes: [
        {
          id: DS_QWEN_LEAF,
          label: "ModelRevision",
          props: {
            repo_id: "unsloth/DeepSeek-R1-Distill-Qwen-1.5B-GGUF",
            revision_sha: "3cb4d15544a2a5e07439592b9a0965b6445fbd34",
            card_license: "apache-2.0",
            gguf_license: "mit",
          },
        },
        {
          id: DS_QWEN_MID,
          label: "ModelRevision",
          props: {
            repo_id: "deepseek-ai/DeepSeek-R1-Distill-Qwen-1.5B",
            revision_sha: "530ca3e1ad39d440e182c2e4317aa40f012512fa",
          },
        },
      ],
      edges: [
        {
          source: DS_QWEN_LEAF,
          target: DS_QWEN_MID,
          type: "DERIVED_FROM",
          props: { relation: "quantized", source: "model_card + gguf_header" },
        },
        {
          source: DS_QWEN_LEAF,
          target: DS_QWEN_LEAF,
          type: "CONFLICTS_WITH",
          props: { reason: "model_card (apache-2.0) vs gguf_header (mit)" },
        },
      ],
    },
    evidenceById: {
      "ev:real-ds-qwen-card": ev(
        "ev:real-ds-qwen-card",
        "model_card",
        "https://huggingface.co/unsloth/DeepSeek-R1-Distill-Qwen-1.5B-GGUF/resolve/3cb4d15544a2a5e07439592b9a0965b6445fbd34/README.md",
        "3cb4d15544a2a5e07439592b9a0965b6445fbd34",
        DS_QWEN_LEAF,
        "cardData.license",
        "apache-2.0",
        "hub-crawler",
        "0.1.0",
      ),
      "ev:real-ds-qwen-gguf": ev(
        "ev:real-ds-qwen-gguf",
        "gguf_header",
        "https://huggingface.co/unsloth/DeepSeek-R1-Distill-Qwen-1.5B-GGUF/resolve/3cb4d15544a2a5e07439592b9a0965b6445fbd34/DeepSeek-R1-Distill-Qwen-1.5B-Q4_K_M.gguf",
        "3cb4d15544a2a5e07439592b9a0965b6445fbd34",
        DS_QWEN_LEAF,
        "general.license",
        "mit",
        "@huggingface/gguf",
        "0.4.6",
      ),
    },
    claimsBySubject: {
      [DS_QWEN_LEAF]: [
        {
          id: "lc:real-ds-qwen-card",
          subject_id: DS_QWEN_LEAF,
          asserted_by: "model_card",
          value_raw: "apache-2.0",
          value_normalized: "apache-2.0",
          recognized: true,
          status: "ok",
          evidence_ids: ["ev:real-ds-qwen-card"],
        },
        {
          id: "lc:real-ds-qwen-gguf",
          subject_id: DS_QWEN_LEAF,
          asserted_by: "gguf_header",
          value_raw: "mit",
          value_normalized: "mit",
          recognized: true,
          status: "ok",
          evidence_ids: ["ev:real-ds-qwen-gguf"],
        },
      ],
    },
    gaps: [],
    wasmSnapshot: {
      schemaVersion: "mv-graph/0.2",
      synthetic: true,
      statements: [
        {
          cypher:
            "CREATE CONSTRAINT rev_id IF NOT EXISTS FOR (n:ModelRevision) REQUIRE n.id IS UNIQUE",
        },
        {
          cypher:
            "CREATE (leaf:ModelRevision {id: $leafId, repo_id: $leafRepo, card_license: 'apache-2.0', gguf_license: 'mit'}) " +
            "CREATE (mid:ModelRevision {id: $midId, repo_id: $midRepo}) " +
            "CREATE (leaf)-[:DERIVED_FROM {relation: 'quantized', source: 'model_card'}]->(mid)",
          params: {
            leafId: DS_QWEN_LEAF,
            leafRepo: "unsloth/DeepSeek-R1-Distill-Qwen-1.5B-GGUF",
            midId: DS_QWEN_MID,
            midRepo: "deepseek-ai/DeepSeek-R1-Distill-Qwen-1.5B",
          },
        },
      ],
    },
  },
  {
    id: "real-gemma-uncensored",
    title:
      "lemuralabs/Gemma-2B-Uncensored-GGUF (Apache-2.0 card, 2-hop Gemma root, missing GGUF keys)",
    summary:
      "Card declares apache-2.0 and 2-hop ancestry to google/gemma-2-2b (gemma); inspected GGUF omits general.license and base_model keys.",
    target_revision_id: GEMMA_LEAF,
    target_repo_id: "lemuralabs/Gemma-2B-Uncensored-GGUF",
    target_sha: "6fa789156dcfa02b12afa823dbce86c740a7558f",
    comparison_rows: [
      {
        revision_id: GEMMA_LEAF,
        repo_id: "lemuralabs/Gemma-2B-Uncensored-GGUF",
        revision_sha: "6fa789156dcfa02b12afa823dbce86c740a7558f",
        card_license: "apache-2.0",
        gguf_license: null,
        artifact_path: "Gemma-2B-Uncensored-Q4_K_M.gguf",
        card_parents: ["google/gemma-2-2b-it"],
        gguf_base_models: [],
        discrepancy_note: null,
        missing_fields: ["GGUF general.license", "GGUF general.base_model.*"],
      },
      {
        revision_id: GEMMA_MID,
        repo_id: "google/gemma-2-2b-it",
        revision_sha: "299a8560bedf22ed1c72a8a11e7dce4a7f9f51f8",
        card_license: "gemma",
        gguf_license: null,
        artifact_path: null,
        card_parents: ["google/gemma-2-2b"],
        gguf_base_models: [],
        discrepancy_note: null,
        missing_fields: ["config.json (401/403 gated)"],
      },
      {
        revision_id: GEMMA_ROOT,
        repo_id: "google/gemma-2-2b",
        revision_sha: "c5ebcd40d208330abc697524c919956e692655cf",
        card_license: "gemma",
        gguf_license: null,
        artifact_path: null,
        card_parents: [],
        gguf_base_models: [],
        discrepancy_note: null,
        missing_fields: ["config.json (401/403 gated)"],
      },
    ],
    lineage: {
      truncated: false,
      nodes: [
        {
          id: GEMMA_LEAF,
          label: "ModelRevision",
          props: {
            repo_id: "lemuralabs/Gemma-2B-Uncensored-GGUF",
            revision_sha: "6fa789156dcfa02b12afa823dbce86c740a7558f",
            card_license: "apache-2.0",
          },
        },
        {
          id: GEMMA_MID,
          label: "ModelRevision",
          props: {
            repo_id: "google/gemma-2-2b-it",
            revision_sha: "299a8560bedf22ed1c72a8a11e7dce4a7f9f51f8",
            card_license: "gemma",
          },
        },
        {
          id: GEMMA_ROOT,
          label: "ModelRevision",
          props: {
            repo_id: "google/gemma-2-2b",
            revision_sha: "c5ebcd40d208330abc697524c919956e692655cf",
            card_license: "gemma",
          },
        },
      ],
      edges: [
        {
          source: GEMMA_LEAF,
          target: GEMMA_MID,
          type: "DERIVED_FROM",
          props: { relation: "quantized", source: "model_card" },
        },
        {
          source: GEMMA_MID,
          target: GEMMA_ROOT,
          type: "DERIVED_FROM",
          props: { relation: "finetune", source: "model_card" },
        },
      ],
    },
    evidenceById: {
      "ev:real-gemma-leaf-card": ev(
        "ev:real-gemma-leaf-card",
        "model_card",
        "https://huggingface.co/lemuralabs/Gemma-2B-Uncensored-GGUF/resolve/6fa789156dcfa02b12afa823dbce86c740a7558f/README.md",
        "6fa789156dcfa02b12afa823dbce86c740a7558f",
        GEMMA_LEAF,
        "cardData.license",
        "apache-2.0",
        "hub-crawler",
        "0.1.0",
      ),
      "ev:real-gemma-root-card": ev(
        "ev:real-gemma-root-card",
        "model_card",
        "https://huggingface.co/google/gemma-2-2b/resolve/c5ebcd40d208330abc697524c919956e692655cf/README.md",
        "c5ebcd40d208330abc697524c919956e692655cf",
        GEMMA_ROOT,
        "cardData.license",
        "gemma",
        "hub-crawler",
        "0.1.0",
      ),
    },
    claimsBySubject: {
      [GEMMA_LEAF]: [
        {
          id: "lc:real-gemma-leaf-card",
          subject_id: GEMMA_LEAF,
          asserted_by: "model_card",
          value_raw: "apache-2.0",
          value_normalized: "apache-2.0",
          recognized: true,
          status: "ok",
          evidence_ids: ["ev:real-gemma-leaf-card"],
        },
      ],
      [GEMMA_ROOT]: [
        {
          id: "lc:real-gemma-root-card",
          subject_id: GEMMA_ROOT,
          asserted_by: "model_card",
          value_raw: "gemma",
          value_normalized: "gemma",
          recognized: true,
          status: "ok",
          evidence_ids: ["ev:real-gemma-root-card"],
        },
      ],
    },
    gaps: [],
    wasmSnapshot: {
      schemaVersion: "mv-graph/0.2",
      synthetic: true,
      statements: [
        {
          cypher:
            "CREATE CONSTRAINT rev_id IF NOT EXISTS FOR (n:ModelRevision) REQUIRE n.id IS UNIQUE",
        },
        {
          cypher:
            "CREATE (leaf:ModelRevision {id: $leafId, repo_id: $leafRepo, card_license: 'apache-2.0'}) " +
            "CREATE (mid:ModelRevision {id: $midId, repo_id: $midRepo, card_license: 'gemma'}) " +
            "CREATE (root:ModelRevision {id: $rootId, repo_id: $rootRepo, card_license: 'gemma'}) " +
            "CREATE (leaf)-[:DERIVED_FROM {relation: 'quantized', source: 'model_card'}]->(mid) " +
            "CREATE (mid)-[:DERIVED_FROM {relation: 'finetune', source: 'model_card'}]->(root)",
          params: {
            leafId: GEMMA_LEAF,
            leafRepo: "lemuralabs/Gemma-2B-Uncensored-GGUF",
            midId: GEMMA_MID,
            midRepo: "google/gemma-2-2b-it",
            rootId: GEMMA_ROOT,
            rootRepo: "google/gemma-2-2b",
          },
        },
      ],
    },
  },
];
