import {
  AlertTriangle,
  Check,
  Clock,
  Cpu,
  FileText,
  Scale,
  ShieldAlert,
  ShieldCheck,
  ShieldOff,
  XCircle,
} from "lucide-react";
import type { DocumentDetail } from "@/lib/api";

type StageState = "ok" | "warn" | "danger" | "info" | "neutral";

interface PipelineStage {
  label: string;
  detail: string;
  state: StageState;
  icon: "ingest" | "guard" | "pii" | "extract" | "audit";
}

const STATE_RING: Record<StageState, string> = {
  ok: "bg-[var(--ok-bg)] text-[var(--ok-ink)] border-[var(--ok-border)]",
  warn: "bg-[var(--warn-bg)] text-[var(--warn-ink)] border-[var(--warn-border)]",
  danger: "bg-[var(--danger-bg)] text-[var(--danger-ink)] border-[var(--danger-border)]",
  info: "bg-[var(--info-bg)] text-[var(--info-ink)] border-[var(--info-border)]",
  neutral: "bg-[var(--neutral-bg)] text-[var(--neutral-ink)] border-[var(--neutral-border)]",
};

const STATE_TEXT: Record<StageState, string> = {
  ok: "text-[var(--ok-ink)]",
  warn: "text-[var(--warn-ink)]",
  danger: "text-[var(--danger-ink)]",
  info: "text-[var(--info-ink)]",
  neutral: "text-[var(--ink-muted)]",
};

function StageGlyph({ stage }: { stage: PipelineStage }) {
  const cls = "h-3.5 w-3.5";
  if (stage.state === "danger") return <XCircle className={cls} strokeWidth={1.75} />;
  if (stage.state === "warn") {
    return stage.icon === "guard" ? (
      <ShieldAlert className={cls} strokeWidth={1.75} />
    ) : (
      <AlertTriangle className={cls} strokeWidth={1.75} />
    );
  }
  switch (stage.icon) {
    case "ingest":
      return <FileText className={cls} strokeWidth={1.75} />;
    case "guard":
      return <ShieldCheck className={cls} strokeWidth={1.75} />;
    case "pii":
      return stage.state === "ok" ? (
        <ShieldCheck className={cls} strokeWidth={1.75} />
      ) : (
        <ShieldOff className={cls} strokeWidth={1.75} />
      );
    case "extract":
      return stage.state === "ok" ? (
        <Cpu className={cls} strokeWidth={1.75} />
      ) : (
        <Clock className={cls} strokeWidth={1.75} />
      );
    case "audit":
      return stage.state === "ok" ? (
        <Check className={cls} strokeWidth={2} />
      ) : (
        <Scale className={cls} strokeWidth={1.75} />
      );
  }
}

export function PipelineRibbon({ doc }: { doc: DocumentDetail }) {
  const totalPii = Object.values(doc.pii_counts || {}).reduce((acc, n) => acc + n, 0);
  const currentRun =
    doc.extraction_runs.find((r) => r.is_current) ??
    doc.extraction_runs[doc.extraction_runs.length - 1] ??
    null;

  const docTypeLabel = doc.document_type ? doc.document_type : "untyped";

  const ingestStage: PipelineStage = {
    label: "Ingest & Route",
    detail: `${doc.page_count}p · ${docTypeLabel}${doc.ocr_applied ? " · OCR" : ""}`,
    state: doc.is_scanned_likely && !doc.ocr_applied ? "info" : "ok",
    icon: "ingest",
  };

  const guardStage: PipelineStage = {
    label: "Guardrail",
    detail: doc.guardrail.is_safe
      ? `Safe · ${doc.guardrail.risk_level}`
      : `Quarantined · ${doc.guardrail.risk_level}`,
    state: doc.guardrail.is_safe ? "ok" : "warn",
    icon: "guard",
  };

  const piiStage: PipelineStage = {
    label: "PII Shield",
    detail: totalPii > 0 ? `${totalPii} redacted` : "No PII detected",
    state: totalPii > 0 ? "ok" : "neutral",
    icon: "pii",
  };

  let extractState: StageState = "neutral";
  let extractDetail = "Skipped";
  if (doc.status === "failed") {
    extractState = "danger";
    extractDetail = "Extraction failed";
  } else if (doc.status === "scanned_needs_ocr") {
    extractState = "info";
    extractDetail = "Awaiting OCR";
  } else if (doc.status === "quarantined") {
    extractState = "warn";
    extractDetail = "Blocked by guardrail";
  } else if (currentRun) {
    extractState = "ok";
    const sec = (currentRun.latency_ms / 1000).toFixed(1);
    extractDetail = `${currentRun.model} · ${sec}s`;
  }

  const extractStage: PipelineStage = {
    label: "Extraction",
    detail: extractDetail,
    state: extractState,
    icon: "extract",
  };

  let auditState: StageState = "neutral";
  let auditDetail = "Pending";
  if (doc.validation_summary) {
    if (doc.validation_summary.is_valid) {
      auditState = "ok";
      auditDetail = "0 issues";
    } else {
      auditState = "danger";
      const n = doc.validation_summary.discrepancy_count;
      auditDetail = `${n} ${n === 1 ? "issue" : "issues"}`;
    }
  } else if (doc.status === "quarantined") {
    auditState = "warn";
    auditDetail = "Held for review";
  } else if (doc.status === "failed") {
    auditState = "danger";
    auditDetail = "Not run";
  }

  const auditStage: PipelineStage = {
    label: "KZ Audit",
    detail: auditDetail,
    state: auditState,
    icon: "audit",
  };

  const stages: PipelineStage[] = [ingestStage, guardStage, piiStage, extractStage, auditStage];

  return (
    <div
      className="border-b border-[var(--border)] bg-[var(--surface-subtle)] px-5 py-3 sm:px-6"
      aria-label="Document processing pipeline stages"
    >
      <ol className="grid grid-cols-2 gap-x-4 gap-y-2.5 sm:grid-cols-5 sm:gap-x-0">
        {stages.map((stage, idx) => (
          <li
            key={stage.label}
            className={`relative flex items-center gap-2.5 ${
              idx < stages.length - 1 ? "sm:pr-3" : ""
            }`}
          >
            <span
              className={`inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-full border ${STATE_RING[stage.state]}`}
              aria-hidden
            >
              <StageGlyph stage={stage} />
            </span>
            <div className="min-w-0 flex-1">
              <div className="truncate text-[11px] font-semibold text-[var(--ink)]">
                {stage.label}
              </div>
              <div
                className={`truncate font-mono text-[11px] tabular-nums ${STATE_TEXT[stage.state]}`}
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
