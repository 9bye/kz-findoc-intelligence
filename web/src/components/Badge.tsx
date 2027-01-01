import { MESSAGES, type Locale } from "@/lib/i18n";

type Tone = "ok" | "warn" | "danger" | "info" | "neutral";

const TONE_CLASSES: Record<Tone, string> = {
  ok: "bg-[var(--ok-bg)] text-[var(--ok-ink)] border-[var(--ok-border)]",
  warn: "bg-[var(--warn-bg)] text-[var(--warn-ink)] border-[var(--warn-border)]",
  danger: "bg-[var(--danger-bg)] text-[var(--danger-ink)] border-[var(--danger-border)]",
  info: "bg-[var(--info-bg)] text-[var(--info-ink)] border-[var(--info-border)]",
  neutral: "bg-[var(--neutral-bg)] text-[var(--neutral-ink)] border-[var(--neutral-border)]",
};

const TONES: Record<string, Tone> = {
  processed: "ok",
  auto_accepted: "ok",
  approved: "ok",
  grounded: "ok",
  valid: "ok",
  verified: "ok",
  edited: "info",
  scanned_needs_ocr: "info",
  processing: "info",
  hybrid_pgvector: "neutral",
  hybrid_sqlite: "neutral",
  lexical_only: "neutral",
  needs_review: "warn",
  ambiguous: "warn",
  quarantined: "warn",
  refused: "warn",
  failed: "danger",
  rejected: "danger",
  discrepancy: "danger",
  pending: "neutral",
  missing: "neutral",
  invoice: "neutral",
  contract: "neutral",
  act: "neutral",
};

function formatFallback(raw: string): string {
  const spaced = raw.replaceAll("_", " ");
  return spaced.charAt(0).toUpperCase() + spaced.slice(1);
}

export function StatusBadge({
  value,
  prefix,
  displayText,
  toneOverride,
  locale = "ru",
}: {
  value: string | null | undefined;
  prefix?: string;
  displayText?: string;
  toneOverride?: Tone;
  locale?: Locale;
}) {
  const key = (value || "").toLowerCase();
  const tone = toneOverride ?? TONES[key] ?? "neutral";
  const translated = MESSAGES[locale].badges.labels[key];
  const text = displayText ?? translated ?? (value ? formatFallback(value) : "—");

  return (
    <span
      className={`inline-flex items-center gap-1 whitespace-nowrap rounded-full border px-2 py-0.5 text-[12.5px] font-medium leading-5 ${TONE_CLASSES[tone]}`}
    >
      {prefix ? <span className="opacity-75">{prefix}</span> : null}
      <span>{text}</span>
    </span>
  );
}

export function Badge({
  value,
  label,
  locale = "ru",
}: {
  value: string | null | undefined;
  label?: string;
  locale?: Locale;
}) {
  return <StatusBadge value={value} prefix={label ? `${label}:` : undefined} locale={locale} />;
}
