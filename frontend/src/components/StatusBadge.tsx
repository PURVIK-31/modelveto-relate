import {
  CircleAlert,
  CircleCheck,
  CircleSlash,
  Info,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import type {
  Severity,
  Verdict,
  VerificationStatus,
} from "../contracts/models";

type Tone = Verdict | Severity;

const VERDICT_TONE: Record<
  Tone,
  { text: string; soft: string; ring: string; description: string }
> = {
  PASS: {
    text: "text-pass",
    soft: "bg-pass-soft",
    ring: "ring-pass/20",
    description: "Evidence satisfies all declared policy checks",
  },
  BLOCK: {
    text: "text-block",
    soft: "bg-block-soft",
    ring: "ring-block/20",
    description: "Policy conflict established by evidence",
  },
  UNKNOWN: {
    text: "text-unknown",
    soft: "bg-unknown-soft",
    ring: "ring-unknown/25",
    description: "Missing, contradictory, or unresolvable evidence",
  },
  INFO: {
    text: "text-ink-2",
    soft: "bg-raised",
    ring: "ring-line-strong",
    description: "Informational notice (does not alter verdict)",
  },
};

function ToneIcon({ verdict, size }: { verdict: Tone; size: number }) {
  const props = { size, strokeWidth: 1.5, "aria-hidden": true } as const;
  if (verdict === "PASS") return <CircleCheck {...props} />;
  if (verdict === "BLOCK") return <CircleSlash {...props} />;
  if (verdict === "UNKNOWN") return <CircleAlert {...props} />;
  return <Info {...props} />;
}

interface VerdictBadgeProps {
  verdict: Tone;
  size?: "sm" | "md";
}

export function StatusBadge({ verdict, size = "md" }: VerdictBadgeProps) {
  const tone = VERDICT_TONE[verdict];
  const sizing =
    size === "sm" ? "h-6 gap-1 px-2 text-xs" : "h-7 gap-1.5 px-2.5 text-[13px]";

  return (
    <span
      role="status"
      aria-label={`${verdict}: ${tone.description}`}
      title={tone.description}
      className={`inline-flex shrink-0 items-center rounded-md font-medium ring-1 ring-inset ${sizing} ${tone.soft} ${tone.text} ${tone.ring}`}
    >
      <ToneIcon verdict={verdict} size={size === "sm" ? 14 : 16} />
      <span>{verdict}</span>
    </span>
  );
}

/** The large verdict word used as the headline of a decision. */
export function VerdictMark({
  verdict,
  animate = false,
  size = "lg",
}: {
  verdict: Verdict;
  animate?: boolean;
  size?: "md" | "lg";
}) {
  const tone = VERDICT_TONE[verdict];
  return (
    <span
      role="status"
      aria-label={`${verdict}: ${tone.description}`}
      className={`inline-flex items-center gap-3 ${tone.text}`}
    >
      <ToneIcon verdict={verdict} size={size === "lg" ? 36 : 22} />
      <span
        key={animate ? verdict : undefined}
        className={`${size === "lg" ? "text-[56px] tracking-[-0.03em]" : "text-[28px] tracking-[-0.01em]"} leading-none font-medium ${animate ? "cascade" : ""}`}
      >
        {animate
          ? verdict.split("").map((ch, i) => (
              <span key={i} style={{ animationDelay: `${i * 45}ms` }}>
                {ch}
              </span>
            ))
          : verdict}
      </span>
    </span>
  );
}

interface VerificationBadgeProps {
  status: VerificationStatus;
}

export function VerificationBadge({ status }: VerificationBadgeProps) {
  const ok = status === "VERIFIED";
  return (
    <span
      role="status"
      aria-label={`Certificate verification status: ${status}`}
      className={`inline-flex h-7 items-center gap-1.5 rounded-md px-2.5 text-[13px] font-medium ring-1 ring-inset ${
        ok
          ? "bg-pass-soft text-pass ring-pass/20"
          : "bg-block-soft text-block ring-block/20"
      }`}
    >
      {ok ? (
        <ShieldCheck size={16} strokeWidth={1.5} aria-hidden="true" />
      ) : (
        <ShieldAlert size={16} strokeWidth={1.5} aria-hidden="true" />
      )}
      <span>{status}</span>
    </span>
  );
}
