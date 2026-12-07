import { ChevronRight } from "lucide-react";
import type {
  EvidenceGap,
  EvidenceRecord,
  FoundationClaim,
  LicenseClaim,
  LineageNode,
} from "../contracts/models";
import { nodeName, parseRevision, shortSha } from "../lib/format";

interface EvidenceInspectorProps {
  selectedNode: LineageNode | null;
  claims: LicenseClaim[];
  foundationClaims?: FoundationClaim[];
  gaps: EvidenceGap[];
  evidenceRecords: EvidenceRecord[];
}

function SectionTitle({ children, count }: { children: string; count?: number }) {
  return (
    <h3 className="mb-2 flex items-baseline justify-between text-[13px] font-medium text-ink">
      {children}
      {count !== undefined && <span className="tabular text-xs font-normal text-ink-3">{count}</span>}
    </h3>
  );
}

export function EvidenceInspector({
  selectedNode,
  claims,
  foundationClaims = [],
  gaps,
  evidenceRecords,
}: EvidenceInspectorProps) {
  const hasConflict =
    claims.length > 1 &&
    new Set(claims.map((c) => c.value_normalized ?? c.value_raw)).size > 1;
  const rev = selectedNode ? parseRevision(String(selectedNode.props.repo_id ?? selectedNode.id)) : null;

  return (
    <aside
      aria-label="Evidence inspector"
      className="rounded-2xl border border-line bg-white"
    >
      <div className="rounded-t-2xl border-b border-line bg-raised px-5 py-4">
        {selectedNode ? (
          <>
            <p className="mb-1 text-xs font-medium text-sky-ink">Selected evidence</p>
            <h2 className="workspace-display text-[15px] leading-snug font-bold break-words text-ink">
              {nodeName(selectedNode, selectedNode.id)}
            </h2>
            <p className="mt-1 font-mono text-xs break-all text-ink-3">
              {selectedNode.label === "ModelRevision"
                ? `${rev?.owner ?? ""}${rev?.owner ? " · " : ""}@${shortSha(String(selectedNode.props.revision_sha ?? ""), 12)}`
                : selectedNode.label}
            </p>
          </>
        ) : (
          <>
            <h2 className="workspace-display text-[15px] font-bold text-ink">Evidence</h2>
            <p className="mt-1 text-[13px] text-ink-2">Select a node to see its claims and sources</p>
          </>
        )}
      </div>

      {selectedNode && (
        <div className="space-y-6 px-5 py-5">
          <section aria-label="License claims">
            <div className="mb-2 flex items-center justify-between">
              <h3 className="text-[13px] font-medium text-ink">License claims</h3>
              {hasConflict ? (
                <span className="rounded-md bg-block-soft px-1.5 py-0.5 text-xs text-block">Conflict</span>
              ) : (
                <span className="tabular text-xs text-ink-3">{claims.length}</span>
              )}
            </div>
            {claims.length === 0 ? (
              <p className="text-[13px] text-ink-3">None recorded on this node</p>
            ) : (
              <ul className="divide-y divide-line rounded-xl border border-line">
                {claims.map((claim) => (
                  <li key={claim.id} className="flex items-center justify-between gap-3 px-3 py-2.5">
                    <div className="min-w-0">
                      <p className="text-[13px] text-ink">{claim.asserted_by.replace(/_/g, " ")}</p>
                      <p className="truncate font-mono text-[11px] text-ink-3" title={claim.value_raw}>
                        raw {claim.value_raw}
                      </p>
                    </div>
                    <span
                      className={`shrink-0 font-mono text-[13px] ${hasConflict ? "text-block" : "text-ink"}`}
                    >
                      {claim.value_normalized ?? "unrecognized"}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </section>

          {foundationClaims.length > 0 && (
            <section aria-label="Foundation origin claims">
              <SectionTitle count={foundationClaims.length}>Foundation claims</SectionTitle>
              <ul className="space-y-2">
                {foundationClaims.map((fc) => (
                  <li key={fc.id} className="rounded-xl border border-line px-3 py-2.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[13px] text-ink">{fc.asserted_by.replace(/_/g, " ")}</span>
                      <span className="font-mono text-[11px] text-ink-3">
                        {fc.assertion} · {fc.binding}
                      </span>
                    </div>
                    <p className="mt-1 text-xs leading-relaxed text-ink-2">{fc.basis}</p>
                    {fc.asserted_by === "publisher_documentation" && (
                      <p className="mt-1 text-xs text-unknown">Publisher-declared, not independently verified</p>
                    )}
                  </li>
                ))}
              </ul>
            </section>
          )}

          <section aria-label="Evidence gaps">
            <SectionTitle count={gaps.length}>Evidence gaps</SectionTitle>
            {gaps.length === 0 ? (
              <p className="text-[13px] text-ink-3">No gaps on this node</p>
            ) : (
              <ul className="space-y-2">
                {gaps.map((gap) => (
                  <li key={gap.id} className="rounded-xl bg-unknown-soft px-3 py-2.5">
                    <p className="font-mono text-[11px] text-unknown">{gap.kind}</p>
                    <p className="mt-0.5 text-[13px] leading-snug text-ink">{gap.detail}</p>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section aria-label="Source evidence records">
            <SectionTitle count={evidenceRecords.length}>Sources</SectionTitle>
            {evidenceRecords.length === 0 ? (
              <p className="text-[13px] text-ink-3">No source records linked</p>
            ) : (
              <ul className="space-y-1">
                {evidenceRecords.map((ev) => (
                  <li key={ev.id}>
                    <details className="group rounded-xl border border-line">
                      <summary className="flex cursor-pointer list-none items-center gap-2 px-3 py-2.5 [&::-webkit-details-marker]:hidden">
                        <ChevronRight
                          size={14}
                          strokeWidth={1.5}
                          className="shrink-0 text-ink-3 transition-transform group-open:rotate-90"
                          aria-hidden="true"
                        />
                        <span className="min-w-0 flex-1 truncate text-[13px] text-ink">
                          {ev.source_kind.replace(/_/g, " ")} · {ev.field}
                        </span>
                        <span className="shrink-0 font-mono text-[11px] text-ink-3">{ev.status}</span>
                      </summary>
                      <div className="space-y-2 border-t border-line px-3 py-3">
                        <p className="rounded-lg bg-raised px-2 py-1.5 font-mono text-xs break-all text-ink">
                          {ev.raw_value ?? "(empty)"}
                        </p>
                        <p className="font-mono text-[11px] break-all text-ink-3">{ev.url}</p>
                        <p className="font-mono text-[11px] text-ink-3">
                          {ev.parser}@{ev.parser_version} · sha256 {ev.content_sha256?.slice(0, 12) ?? "none"}
                        </p>
                      </div>
                    </details>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      )}
    </aside>
  );
}
