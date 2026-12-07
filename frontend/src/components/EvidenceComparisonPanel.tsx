import type { RealEvidenceComparisonRow } from "../data/realEvidenceCases";
import { parseRevision, shortSha } from "../lib/format";

interface EvidenceComparisonPanelProps {
  rows: RealEvidenceComparisonRow[];
  selectedRevisionId?: string | null;
  onSelectRevision?: (revisionId: string) => void;
}

function License({ value, conflict }: { value: string | null; conflict?: boolean }) {
  if (!value) return <span className="text-ink-3">missing</span>;
  return <span className={`font-mono text-[13px] whitespace-nowrap ${conflict ? "text-block" : "text-ink"}`}>{value}</span>;
}

export function EvidenceComparisonPanel({
  rows,
  selectedRevisionId,
  onSelectRevision,
}: EvidenceComparisonPanelProps) {
  if (rows.length === 0) return null;

  return (
    <section
      aria-label="Card vs GGUF evidence comparison"
      className="rounded-2xl border border-line bg-white"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-2 px-5 pt-4 pb-3">
        <h2 className="text-[15px] font-medium text-ink">Model card vs GGUF header</h2>
        <p className="text-xs text-ink-3">Pinned revisions · no source is privileged</p>
      </div>

      <div className="relative overflow-x-auto">
        <table className="w-full min-w-[720px] border-collapse text-left text-[13px]">
          <thead>
            <tr className="border-y border-line bg-raised/60 text-xs text-ink-3">
              <th scope="col" className="px-5 py-2 font-normal">Revision</th>
              <th scope="col" className="px-3 py-2 font-normal">Card license</th>
              <th scope="col" className="px-3 py-2 font-normal">Header license</th>
              <th scope="col" className="px-3 py-2 font-normal">Declared parents</th>
              <th scope="col" className="px-5 py-2 font-normal">Findings</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {rows.map((row) => {
              const conflict = Boolean(
                row.card_license && row.gguf_license && row.card_license !== row.gguf_license,
              );
              const rev = parseRevision(row.repo_id);
              const selected = row.revision_id === selectedRevisionId;
              return (
                <tr
                  key={row.revision_id}
                  className={`align-top transition-colors ${selected ? "bg-sky-soft" : "hover:bg-raised/60"}`}
                >
                  <td className="px-5 py-3">
                    <button
                      type="button"
                      onClick={() => onSelectRevision?.(row.revision_id)}
                      className="text-left text-ink hover:text-sky-ink"
                      title={row.repo_id}
                    >
                      <span className="block font-medium">{rev.name}</span>
                      <span className="block font-mono text-[11px] text-ink-3">
                        {rev.owner} @{shortSha(row.revision_sha)}
                      </span>
                    </button>
                    <span className="sr-only">{row.repo_id}</span>
                  </td>
                  <td className="px-3 py-3"><License value={row.card_license} /></td>
                  <td className="px-3 py-3">
                    {row.gguf_license ? (
                      <License value={row.gguf_license} conflict={conflict} />
                    ) : (
                      <span className="text-ink-3">absent</span>
                    )}
                  </td>
                  <td className="px-3 py-3 text-xs leading-relaxed text-ink-2">
                    <div><span className="text-ink-3">card </span>{row.card_parents.length ? row.card_parents.join(", ") : "none"}</div>
                    <div><span className="text-ink-3">gguf </span>{row.gguf_base_models.length ? row.gguf_base_models.join(", ") : "none"}</div>
                  </td>
                  <td className="max-w-[320px] px-5 py-3 text-xs leading-relaxed">
                    {row.discrepancy_note && <p className="text-block">{row.discrepancy_note}</p>}
                    {row.missing_fields.map((f) => (
                      <p key={f} className="text-unknown">{f}</p>
                    ))}
                    {!row.discrepancy_note && row.missing_fields.length === 0 && (
                      <span className="text-ink-3">None</span>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
