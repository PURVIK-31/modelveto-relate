import type { LineageNode } from "../contracts/models";

export interface ParsedRevision {
  owner: string | null;
  name: string;
  sha: string | null;
}

/** Split `hf:owner/name@sha` (or `owner/name@sha`) into readable parts. */
export function parseRevision(id: string): ParsedRevision {
  const withoutScheme = id.replace(/^hf:/, "");
  const [repo, sha] = withoutScheme.split("@");
  const slash = repo.indexOf("/");
  return {
    owner: slash >= 0 ? repo.slice(0, slash) : null,
    name: slash >= 0 ? repo.slice(slash + 1) : repo,
    sha: sha ?? null,
  };
}

export function shortSha(sha: string | null | undefined, n = 7): string {
  return sha ? sha.slice(0, n) : "";
}

/** A short human name for any lineage node. */
export function nodeName(node: LineageNode | undefined, fallbackId: string): string {
  if (!node) return parseRevision(fallbackId).name;
  if (node.label === "Application") return String(node.props.name ?? node.id);
  if (node.label === "DependencySlot") return `slot ${String(node.props.name ?? node.id)}`;
  if (node.label === "EvidenceGap") return `Gap: ${humanizeCode(String(node.props.kind ?? "unknown")).toLowerCase()}`;
  if (node.label === "ModelRevision") {
    const repo = String(node.props.repo_id ?? node.id);
    return parseRevision(repo).name;
  }
  return node.id;
}

export function humanizeCode(code: string): string {
  const lower = code.toLowerCase().replace(/_/g, " ");
  return lower.charAt(0).toUpperCase() + lower.slice(1);
}

/** Shorten `hf:owner/name@<40-hex>` mentions inside prose to `owner/name@abc1234`. */
export function prettifyIds(text: string): string {
  return text.replace(
    /(?:hf:)?([\w.-]+\/[\w.-]+)@([0-9a-f]{7,40})\b/g,
    (_m, repo: string, sha: string) => `${repo}@${sha.slice(0, 7)}`,
  );
}
