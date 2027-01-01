import { AlertTriangle, Check, Clock, ShieldAlert, XCircle } from "lucide-react";
import type { DocumentDetail } from "@/lib/api";
import { MESSAGES, type Locale } from "@/lib/i18n";

type StageState = "neutral" | "warn" | "danger" | "info";

interface PipelineStage {
  label: string;
  detail: string;
  state: StageState;
}

const NODE_STYLE: Record<StageState, string> = {
  neutral:
    "border-[var(--accent)]/35 bg-[var(--accent-wash)] text-[var(--accent-ink)]",
  info: "border-[var(--info-border)] bg-[var(--info-bg)] text-[var(--info-ink)]",
  warn: "border-[var(--warn-border)] bg-[var(--warn-bg)] text-[var(--warn-ink)]",
  danger: "border-[var(--danger-border)] bg-[var(--danger-bg)] text-[var(--danger-ink)]",
};

const DETAIL_STYLE: Record<StageState, string> = {
  neutral: "text-[var(--ink-secondary)]",
  info: "text-[var(--info-ink)]",
  warn: "text-[var(--warn-ink)]",
  danger: "text-[var(--danger-ink)]",
};

function StageIcon({ state }: { state: StageState }) {
  if (state === "danger") return <XCircle className="h-3.5 w-3.5" strokeWidth={1.75} />;
  if (state === "warn") return <ShieldAlert className="h-3.5 w-3.5" strokeWidth={1.75} />;
  if (state === "info") return <Clock className="h-3.5 w-3.5" strokeWidth={1.75} />;
  return <Check className="h-3.5 w-3.5" strokeWidth={1.75} />;
}

export function PipelineRibbon({
  doc,
  locale = "ru",
}: {
  doc: DocumentDetail;
  locale?: Locale;
}) {
  const t = MESSAGES[locale].pipeline;
  const badges = MESSAGES[locale].badges.labels;
  const totalPii = Object.values(doc.pii_counts || {}).reduce((acc, n) => acc + n, 0);
  const currentRun =
    doc.extraction_runs.find((r) => r.is_current) ??
    doc.extraction_runs[doc.extraction_runs.length - 1] ??
    null;

  const docTypeLabel = doc.document_type ? (badges[doc.document_type] ?? doc.document_type) : t.untyped;

  const ingestStage: PipelineStage = {
    label: t.ingest,
    detail: `${t.pageShort(doc.page_count)} ${docTypeLabel}${doc.ocr_applied ? " OCR" : ""}`,
    state: doc.is_scanned_likely && !doc.ocr_applied ? "info" : "neutral",
  };

  const guardStage: PipelineStage =
    doc.guardrail.is_safe === true
      ? { label: t.guardrail, detail: t.safe, state: "neutral" }
      : doc.guardrail.is_safe === false
        ? {
            label: t.guardrail,
            detail: doc.guardrail.risk_level
              ? t.quarantinedWithRisk(doc.guardrail.risk_level)
              : t.quarantined,
            state: "warn",
          }
        : { label: t.guardrail, detail: t.notRun, state: "neutral" };

  const piiStage: PipelineStage = {
    label: t.piiShield,
    detail: totalPii > 0 ? t.redacted(totalPii) : t.noneFound,
    state: "neutral",
  };

  let extractState: StageState = "neutral";
  let extractDetail = t.skipped;
  if (doc.status === "failed") {
    extractState = "danger";
    extractDetail = t.failed;
  } else if (doc.status === "processing" || doc.status === "pending") {
    extractState = "info";
    extractDetail = t.inProgress;
  } else if (doc.status === "scanned_needs_ocr") {
    extractState = "info";
    extractDetail = t.needsOcr;
  } else if (doc.status === "quarantined") {
    extractState = "warn";
    extractDetail = t.blocked;
  } else if (currentRun) {
    extractState = "neutral";
    extractDetail = `${currentRun.model} (${(currentRun.latency_ms / 1000).toFixed(1)}s)`;
  }

  let auditState: StageState = "neutral";
  let auditDetail = t.pending;
  if (doc.validation_summary) {
    if (doc.validation_summary.is_valid) {
      auditState = "neutral";
      auditDetail = t.zeroIssues;
    } else {
      auditState = "danger";
      auditDetail = t.issuesCount(doc.validation_summary.discrepancy_count);
    }
  } else if (doc.status === "quarantined") {
    auditState = "warn";
    auditDetail = t.held;
  } else if (doc.status === "failed") {
    auditState = "danger";
    auditDetail = t.notRun;
  }

  const stages: PipelineStage[] = [
    ingestStage,
    guardStage,
    piiStage,
    { label: t.extraction, detail: extractDetail, state: extractState },
    { label: t.kzAudit, detail: auditDetail, state: auditState },
  ];

  return (
    <div
      className="border-b border-[var(--border)] bg-[var(--bg-subtle)] px-5 py-3 sm:px-6"
      aria-label={t.ariaLabel}
    >
      <ol className="grid grid-cols-2 gap-x-4 gap-y-2.5 sm:grid-cols-5 sm:gap-x-0">
        {stages.map((stage, idx) => (
          <li key={stage.label} className="flex items-center gap-2.5">
            <span
              className={`inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-md border ${NODE_STYLE[stage.state]}`}
              aria-hidden
            >
              {stage.state === "warn" && idx === 4 ? (
                <AlertTriangle className="h-3.5 w-3.5" strokeWidth={1.75} />
              ) : (
                <StageIcon state={stage.state} />
              )}
            </span>
            <div className="min-w-0 flex-1">
              <div className="truncate text-[13.5px] font-medium leading-5 text-[var(--ink)]">
                {stage.label}
              </div>
              <div
                className={`truncate font-mono text-[12.5px] leading-5 tabular-nums ${DETAIL_STYLE[stage.state]}`}
                title={stage.detail}
              >
                {stage.detail}
              </div>
            </div>
            {idx < stages.length - 1 ? (
              <span
                className="mx-2 hidden h-px w-4 shrink-0 bg-[var(--border-strong)] sm:block"
                aria-hidden
              />
            ) : null}
          </li>
        ))}
      </ol>
    </div>
  );
}
