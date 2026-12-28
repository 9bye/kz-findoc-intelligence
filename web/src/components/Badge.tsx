type Tone = "ok" | "warn" | "danger" | "info" | "neutral";

const TONE_CLASSES: Record<Tone, string> = {
  ok: "bg-[var(--ok-bg)] text-[var(--ok-ink)] border-[var(--ok-border)]",
  warn: "bg-[var(--warn-bg)] text-[var(--warn-ink)] border-[var(--warn-border)]",
  danger: "bg-[var(--danger-bg)] text-[var(--danger-ink)] border-[var(--danger-border)]",
  info: "bg-[var(--info-bg)] text-[var(--info-ink)] border-[var(--info-border)]",
  neutral: "bg-[var(--neutral-bg)] text-[var(--neutral-ink)] border-[var(--neutral-border)]",
};

const DOT_CLASSES: Record<Tone, string> = {
  ok: "bg-[var(--ok-ink)]",
  warn: "bg-[var(--warn-ink)]",
  danger: "bg-[var(--danger-ink)]",
  info: "bg-[var(--info-ink)]",
  neutral: "bg-[var(--neutral-ink)]",
};

const META: Record<string, { label: string; tone: Tone }> = {
  processed: { label: "Processed", tone: "ok" },
  auto_accepted: { label: "Auto-Accepted", tone: "ok" },
  approved: { label: "Approved", tone: "ok" },
  grounded: { label: "Grounded", tone: "ok" },
  valid: { label: "Valid", tone: "ok" },
  verified: { label: "Verified", tone: "ok" },
  edited: { label: "Edited", tone: "info" },
  scanned_needs_ocr: { label: "Needs OCR", tone: "info" },
  processing: { label: "Processing", tone: "info" },
  hybrid_pgvector: { label: "Hybrid pgvector", tone: "info" },
  hybrid_sqlite: { label: "Hybrid Lexical", tone: "info" },
  lexical_only: { label: "Lexical Only", tone: "neutral" },
  needs_review: { label: "Needs Review", tone: "warn" },
  ambiguous: { label: "Ambiguous", tone: "warn" },
  quarantined: { label: "Quarantined", tone: "warn" },
  refused: { label: "Refused (No Evidence)", tone: "warn" },
  failed: { label: "Failed", tone: "danger" },
  rejected: { label: "Rejected", tone: "danger" },
  pending: { label: "Pending", tone: "neutral" },
  missing: { label: "Missing", tone: "neutral" },
  invoice: { label: "Invoice", tone: "neutral" },
  contract: { label: "Contract", tone: "neutral" },
  act: { label: "Act", tone: "neutral" },
};

function formatFallback(raw: string): string {
  return raw
    .replaceAll("_", " ")
    .replace(/\b\w/g, (ch) => ch.toUpperCase());
}

export function StatusBadge({
  value,
  prefix,
  displayText,
  toneOverride,
}: {
  value: string | null | undefined;
  prefix?: string;
  displayText?: string;
  toneOverride?: Tone;
}) {
  const key = (value || "").toLowerCase();
  const meta = META[key];
  const tone = toneOverride ?? meta?.tone ?? "neutral";
  const text = displayText ?? meta?.label ?? (value ? formatFallback(value) : "—");

  return (
    <span
      className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border px-2 py-0.5 text-[11px] font-medium leading-4 ${TONE_CLASSES[tone]}`}
    >
      <span className={`h-1.5 w-1.5 shrink-0 rounded-full ${DOT_CLASSES[tone]}`} aria-hidden />
      {prefix ? <span className="opacity-75">{prefix}</span> : null}
      <span>{text}</span>
    </span>
  );
}

export function Badge({ value, label }: { value: string | null | undefined; label?: string }) {
  return <StatusBadge value={value} prefix={label ? `${label}:` : undefined} />;
}
