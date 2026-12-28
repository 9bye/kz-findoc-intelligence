import { AlertTriangle, Check, Clock, ShieldAlert, XCircle } from "lucide-react";
import type { DocumentDetail } from "@/lib/api";

type StageState = "neutral" | "warn" | "danger" | "info";

interface PipelineStage {
  label: string;
  detail: string;
  state: StageState;
}

const NODE_STYLE: Record<StageState, string> = {
  neutral: "border-[var(--border-strong)] bg-[var(--bg)] text-[var(--ink-secondary)]",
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

export function PipelineRibbon({ doc }: { doc: DocumentDetail }) {
  const totalPii = Object.values(doc.pii_counts || {}).reduce((acc, n) => acc + n, 0);
  const currentRun =
    doc.extraction_runs.find((r) => r.is_current) ??
    doc.extraction_runs[doc.extraction_runs.length - 1] ??
    null;

  const docTypeLabel = doc.document_type ? doc.document_type : "untyped";

  const ingestStage: PipelineStage = {
    label: "Ingest",
    detail: `${doc.page_count}p ${docTypeLabel}${doc.ocr_applied ? " OCR" : ""}`,
    state: doc.is_scanned_likely && !doc.ocr_applied ? "info" : "neutral",
  };

  const guardStage: PipelineStage =
    doc.guardrail.is_safe === true
      ? { label: "Guardrail", detail: "Safe", state: "neutral" }
      : doc.guardrail.is_safe === false
        ? {
            label: "Guardrail",
            detail: doc.guardrail.risk_level
              ? `Quarantined (${doc.guardrail.risk_level})`
              : "Quarantined",
            state: "warn",
          }
        : { label: "Guardrail", detail: "Not run", state: "neutral" };

  const piiStage: PipelineStage = {
    label: "PII shield",
    detail: totalPii > 0 ? `${totalPii} redacted` : "None found",
    state: "neutral",
  };

  let extractState: StageState = "neutral";
  let extractDetail = "Skipped";
  if (doc.status === "failed") {
    extractState = "danger";
    extractDetail = "Failed";
  } else if (doc.status === "processing" || doc.status === "pending") {
    extractState = "info";
    extractDetail = "In progress";
  } else if (doc.status === "scanned_needs_ocr") {
    extractState = "info";
    extractDetail = "Needs OCR";
  } else if (doc.status === "quarantined") {
    extractState = "warn";
    extractDetail = "Blocked";
  } else if (currentRun) {
    extractState = "neutral";
    extractDetail = `${currentRun.model} (${(currentRun.latency_ms / 1000).toFixed(1)}s)`;
  }

  let auditState: StageState = "neutral";
  let auditDetail = "Pending";
  if (doc.validation_summary) {
    if (doc.validation_summary.is_valid) {
      auditState = "neutral";
      auditDetail = "0 issues";
    } else {
      auditState = "danger";
      const n = doc.validation_summary.discrepancy_count;
      auditDetail = `${n} ${n === 1 ? "issue" : "issues"}`;
    }
  } else if (doc.status === "quarantined") {
    auditState = "warn";
    auditDetail = "Held";
  } else if (doc.status === "failed") {
    auditState = "danger";
    auditDetail = "Not run";
  }

  const stages: PipelineStage[] = [
    ingestStage,
    guardStage,
    piiStage,
    { label: "Extraction", detail: extractDetail, state: extractState },
    { label: "KZ audit", detail: auditDetail, state: auditState },
  ];

  return (
    <div
      className="border-b border-[var(--border)] bg-[var(--bg-subtle)] px-5 py-3 sm:px-6"
      aria-label="Document processing pipeline stages"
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
              <div className="truncate text-[12px] font-medium leading-4 text-[var(--ink)]">
                {stage.label}
              </div>
              <div
                className={`truncate font-mono text-[11px] leading-4 tabular-nums ${DETAIL_STYLE[stage.state]}`}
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
