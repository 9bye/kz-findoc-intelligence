"use client";

import { useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  CornerDownLeft,
  ShieldAlert,
  Trash2,
} from "lucide-react";
import {
  askDocumentQA,
  deleteDocument,
  submitReview,
  type ContractQAResponse,
  type DocumentDetail,
} from "@/lib/api";
import { StatusBadge } from "./Badge";
import { PipelineRibbon } from "./PipelineRibbon";
import {
  explainDiscrepancy,
  explainGuardrail,
  explainProcessingIssue,
  parseDiscrepanciesFromHumanReadable,
} from "@/lib/explanations";
import { MESSAGES, type Locale } from "@/lib/i18n";

export type InspectorTab = "audit" | "review" | "qa";

function formatMoney(value: unknown, currency?: unknown): string {
  if (value === null || value === undefined || value === "") return "—";
  const raw = String(value).replace(/\s+/g, "").replace(",", ".");
  const num = Number(raw);
  if (!Number.isFinite(num)) return String(value);
  const spaced = num
    .toLocaleString("en-US", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    })
    .replace(/,/g, "\u00a0");
  return currency ? `${spaced} ${String(currency)}` : spaced;
}

function formatVatMode(raw: unknown, locale: Locale): string {
  if (raw === null || raw === undefined || raw === "") return "—";
  const key = String(raw).toLowerCase();
  return MESSAGES[locale].inspector.vatModes[key] ?? String(raw);
}

function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return iso;
  return dt.toISOString().slice(0, 16).replace("T", " ") + " UTC";
}

function extractParty(obj: unknown): {
  name: string | null;
  bin: string | null;
  iban: string | null;
} {
  if (!obj || typeof obj !== "object") return { name: null, bin: null, iban: null };
  const rec = obj as Record<string, unknown>;
  return {
    name: typeof rec.name === "string" ? rec.name : null,
    bin: typeof rec.bin_iin === "string" ? rec.bin_iin : null,
    iban: typeof rec.iban === "string" ? rec.iban : null,
  };
}

export function DocumentInspector({
  doc,
  activeTab,
  onTabChange,
  onUpdated,
  onDeleted,
  onRequestUpload,
  retryBusy,
  locale = "ru",
}: {
  doc: DocumentDetail;
  activeTab: InspectorTab;
  onTabChange: (tab: InspectorTab) => void;
  onUpdated: (updated: DocumentDetail) => void;
  onDeleted?: (documentId: string, filename: string) => void;
  onRequestUpload: () => void;
  retryBusy: boolean;
  locale?: Locale;
}) {
  const t = MESSAGES[locale].inspector;
  const badges = MESSAGES[locale].badges;
  const [decision, setDecision] = useState<"approved" | "edited" | "rejected">("approved");
  const [reviewer, setReviewer] = useState("auditor@demo.kz");
  const [notes, setNotes] = useState("");
  const [totalOverride, setTotalOverride] = useState("");
  const [reviewMsg, setReviewMsg] = useState<{ kind: "ok" | "err"; text: string } | null>(null);
  const [reviewBusy, setReviewBusy] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleteBusy, setDeleteBusy] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const [question, setQuestion] = useState("");
  const [qaBusy, setQaBusy] = useState(false);
  const [qaError, setQaError] = useState<string | null>(null);
  const [qaHistory, setQaHistory] = useState<ContractQAResponse[]>([]);
  const activeDocIdRef = useRef(doc.document_id);
  const qaAbortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    activeDocIdRef.current = doc.document_id;
    qaAbortRef.current?.abort();
    qaAbortRef.current = null;
    setQaHistory([]);
    setQaError(null);
    setQaBusy(false);
    setQuestion("");
    setReviewMsg(null);
    setTotalOverride("");
    setNotes("");
    setConfirmDelete(false);
    setDeleteError(null);
    if (doc.human_review_decision === "rejected") {
      setDecision("rejected");
    } else if (doc.human_review_decision === "edited") {
      setDecision("edited");
    } else {
      setDecision("approved");
    }
  }, [doc.document_id, doc.human_review_decision]);

  useEffect(() => {
    return () => {
      qaAbortRef.current?.abort();
    };
  }, []);

  async function handleConfirmDelete() {
    setDeleteBusy(true);
    setDeleteError(null);
    try {
      await deleteDocument(doc.document_id);
      setConfirmDelete(false);
      onDeleted?.(doc.document_id, doc.filename);
    } catch (err) {
      setDeleteError(err instanceof Error ? err.message : t.deleteFailed);
    } finally {
      setDeleteBusy(false);
    }
  }

  const extracted = doc.extracted ?? {};
  const overridesMap = doc.human_overrides ?? {};
  const effective: Record<string, unknown> = { ...extracted };
  for (const field of [
    "invoice_number",
    "invoice_date",
    "currency",
    "total_amount",
    "vat_mode",
    "vat_amount",
  ]) {
    if (overridesMap[field] !== undefined && overridesMap[field] !== null) {
      effective[field] = overridesMap[field];
    }
  }
  const currency = effective.currency;
  const rawSupplier = extractParty(extracted.supplier ?? extracted.contractor);
  const rawBuyer = extractParty(extracted.buyer ?? extracted.customer);
  const supplier = {
    name:
      typeof overridesMap.supplier_name === "string"
        ? overridesMap.supplier_name
        : rawSupplier.name,
    bin:
      typeof overridesMap.supplier_bin_iin === "string"
        ? overridesMap.supplier_bin_iin
        : rawSupplier.bin,
    iban: rawSupplier.iban,
  };
  const buyer = {
    name:
      typeof overridesMap.buyer_name === "string" ? overridesMap.buyer_name : rawBuyer.name,
    bin:
      typeof overridesMap.buyer_bin_iin === "string"
        ? overridesMap.buyer_bin_iin
        : rawBuyer.bin,
    iban: rawBuyer.iban,
  };
  const hasTotalOverride =
    overridesMap.total_amount !== undefined && overridesMap.total_amount !== null;
  const lineItems = Array.isArray(extracted.line_items)
    ? (extracted.line_items as Array<Record<string, unknown>>)
    : [];
  const piiEntries = Object.entries(doc.pii_counts || {}).filter(([, count]) => count > 0);
  const evidenceEntries =
    doc.evidence && typeof doc.evidence === "object"
      ? Object.entries(doc.evidence as Record<string, Record<string, unknown>>)
      : [];

  const needsRetry = doc.status === "failed" || doc.status === "processing";
  const showStatusNotice = needsRetry || doc.status === "scanned_needs_ocr";
  const processingInfo = showStatusNotice
    ? explainProcessingIssue(doc.status, doc.error_message, locale)
    : null;
  const guardrailInfo =
    doc.guardrail.is_safe === false ? explainGuardrail(doc.guardrail, locale) : null;
  const currencyCode = typeof currency === "string" ? currency : null;
  const resolvedDiscrepancies =
    doc.validation_summary &&
    (doc.validation_summary.discrepancy_count > 0 || !doc.validation_summary.is_valid)
      ? doc.validation_summary.discrepancies && doc.validation_summary.discrepancies.length > 0
        ? doc.validation_summary.discrepancies
        : parseDiscrepanciesFromHumanReadable(doc.validation_summary.human_readable)
      : [];
  const hasWarningsOnly = Boolean(
    doc.validation_summary?.is_valid && resolvedDiscrepancies.length > 0,
  );

  async function handleReviewSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (decision === "edited" && !totalOverride.trim()) {
      setReviewMsg({
        kind: "err",
        text: t.overrideRequiredError,
      });
      return;
    }
    const targetDocId = doc.document_id;
    setReviewBusy(true);
    setReviewMsg(null);
    try {
      const overrides: Record<string, string | null> = {};
      if (decision === "edited" && totalOverride.trim()) {
        overrides.total_amount = totalOverride.trim();
      }
      const updated = await submitReview(targetDocId, {
        decision,
        reviewer: reviewer.trim() || "auditor@demo.kz",
        notes: notes.trim() || undefined,
        overrides: Object.keys(overrides).length > 0 ? overrides : undefined,
      });
      if (activeDocIdRef.current !== targetDocId) return;
      onUpdated(updated);
      setReviewMsg({
        kind: "ok",
        text: t.savedDecision(badges.labels[decision] ?? decision),
      });
    } catch (err) {
      if (activeDocIdRef.current !== targetDocId) return;
      setReviewMsg({
        kind: "err",
        text: err instanceof Error ? err.message : t.saveDecisionError,
      });
    } finally {
      if (activeDocIdRef.current === targetDocId) {
        setReviewBusy(false);
      }
    }
  }

  async function handleAsk(promptText?: string) {
    const q = (promptText ?? question).trim();
    if (q.length < 3) {
      setQaError(t.qaMinLengthError);
      return;
    }
    const targetDocId = doc.document_id;
    qaAbortRef.current?.abort();
    const controller = new AbortController();
    qaAbortRef.current = controller;
    setQaBusy(true);
    setQaError(null);
    try {
      const res = await askDocumentQA(targetDocId, q, 5, controller.signal);
      if (
        controller.signal.aborted ||
        activeDocIdRef.current !== targetDocId ||
        res.document_id !== targetDocId
      ) {
        return;
      }
      setQaHistory((prev) => [res, ...prev]);
      if (!promptText) setQuestion("");
    } catch (err) {
      if (
        controller.signal.aborted ||
        activeDocIdRef.current !== targetDocId ||
        (err instanceof DOMException && err.name === "AbortError") ||
        (err instanceof Error && err.name === "AbortError")
      ) {
        return;
      }
      setQaError(err instanceof Error ? err.message : t.qaFailedError);
    } finally {
      if (!controller.signal.aborted && activeDocIdRef.current === targetDocId) {
        setQaBusy(false);
      }
    }
  }

  return (
    <article className="flex h-full flex-col bg-[var(--bg)]">
      {/* Masthead */}
      <header className="border-b border-[var(--border)] px-5 pb-4 pt-5 sm:px-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0 flex-1">
            <h2 className="truncate text-[18px] font-semibold tracking-[-0.02em] text-[var(--ink)] sm:text-[20px]">
              {doc.filename}
            </h2>
            <div className="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1 font-mono text-[11px] text-[var(--ink-muted)] tabular-nums">
              <span>ID {doc.document_id.slice(0, 8)}</span>
              <span>{t.pagesCount(doc.page_count)}</span>
              <span>SHA-256 {doc.content_sha256.slice(0, 12)}</span>
              <span>{formatDateTime(doc.created_at)}</span>
            </div>
          </div>

          <div className="flex shrink-0 flex-wrap items-center gap-1.5">
            <StatusBadge value={doc.status} locale={locale} />
            {doc.status === "processed" &&
            doc.review_status &&
            doc.review_status !== "auto_accepted" ? (
              <StatusBadge value={doc.review_status} prefix={badges.gatePrefix} locale={locale} />
            ) : null}
            {doc.human_review_decision ? (
              <StatusBadge
                value={doc.human_review_decision}
                prefix={badges.auditPrefix}
                locale={locale}
              />
            ) : null}
            {confirmDelete ? (
              <div className="ml-1 inline-flex items-center gap-1">
                <button
                  type="button"
                  onClick={() => void handleConfirmDelete()}
                  disabled={deleteBusy}
                  className="inline-flex h-7 items-center rounded-md border border-[var(--danger-border)] bg-[var(--danger-bg)] px-2.5 text-[11px] font-medium text-[var(--danger-ink)] transition-colors duration-150 hover:opacity-90 disabled:opacity-55"
                >
                  {deleteBusy ? t.deleting : t.confirmDelete}
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setConfirmDelete(false);
                    setDeleteError(null);
                  }}
                  disabled={deleteBusy}
                  className="inline-flex h-7 items-center rounded-md border border-[var(--border-strong)] bg-[var(--bg)] px-2 text-[11px] font-medium text-[var(--ink-secondary)] transition-colors duration-150 hover:bg-[var(--bg-subtle)]"
                >
                  {t.cancel}
                </button>
              </div>
            ) : (
              <button
                type="button"
                onClick={() => setConfirmDelete(true)}
                aria-label={t.deleteDoc}
                title={t.deleteDoc}
                className="ml-1 inline-flex h-7 w-7 items-center justify-center rounded-md border border-[var(--border)] bg-[var(--bg)] text-[var(--ink-muted)] transition-colors duration-150 hover:border-[var(--danger-border)] hover:bg-[var(--danger-bg)] hover:text-[var(--danger-ink)]"
              >
                <Trash2 className="h-3.5 w-3.5" strokeWidth={1.75} />
              </button>
            )}
          </div>
        </div>
        {deleteError ? (
          <p className="mt-2 text-[12px] font-medium text-[var(--danger-ink)]" role="alert">
            {deleteError}
          </p>
        ) : null}
      </header>

      {/* Monochrome Pipeline Stepper */}
      <PipelineRibbon doc={doc} locale={locale} />

      {/* Underline Tab Bar */}
      <nav
        role="tablist"
        aria-label={t.tabsAria}
        className="flex items-center gap-6 border-b border-[var(--border)] px-5 sm:px-6"
      >
        {(
          [
            { id: "audit", label: t.tabAudit, keyHint: "1" },
            { id: "review", label: t.tabReview, keyHint: "2" },
            { id: "qa", label: t.tabQa, keyHint: "3" },
          ] as Array<{ id: InspectorTab; label: string; keyHint: string }>
        ).map(({ id, label, keyHint }) => {
          const active = activeTab === id;
          return (
            <button
              key={id}
              role="tab"
              type="button"
              aria-selected={active}
              onClick={() => onTabChange(id)}
              className={`relative -mb-px inline-flex items-center gap-2 border-b-2 py-3 text-[13px] font-medium transition-colors duration-150 ${
                active
                  ? "border-[var(--accent)] text-[var(--ink)]"
                  : "border-transparent text-[var(--ink-muted)] hover:text-[var(--ink)]"
              }`}
            >
              <span>{label}</span>
              {id === "review" && doc.extraction_runs.length > 0 ? (
                <span className="font-mono text-[11px] text-[var(--ink-muted)] tabular-nums">
                  {doc.extraction_runs.length}
                </span>
              ) : null}
              <kbd className="hidden sm:inline-flex">{keyHint}</kbd>
            </button>
          );
        })}
      </nav>

      {/* Tab Body */}
      <div className="flex-1 overflow-y-auto px-5 py-5 sm:px-6">
        {activeTab === "audit" && (
          <div className="space-y-6">
            {/* Inline Actionable Recovery / Scan Notice Strip */}
            {processingInfo && (
              <section
                className={`flex flex-wrap items-start justify-between gap-3 rounded-md border px-4 py-3 text-[13px] ${
                  doc.status === "failed"
                    ? "border-[var(--danger-border)] bg-[var(--danger-bg)] text-[var(--danger-ink)]"
                    : "border-[var(--info-border)] bg-[var(--info-bg)] text-[var(--info-ink)]"
                }`}
                role="alert"
              >
                <div className="min-w-0 flex-1 space-y-1">
                  <p className="font-semibold">{processingInfo.title}</p>
                  <p className="text-[12px] leading-relaxed">{processingInfo.summary}</p>
                  <p className="text-[12px] leading-relaxed opacity-90">
                    <span className="font-medium">{t.recommendedAction}</span>{" "}
                    {processingInfo.action}
                  </p>
                  {processingInfo.technicalDetail ? (
                    <details className="pt-1 text-[11px] opacity-80">
                      <summary className="cursor-pointer font-medium hover:opacity-100">
                        {t.technicalDetails}
                      </summary>
                      <pre className="mt-1 whitespace-pre-wrap font-mono">
                        {processingInfo.technicalDetail}
                      </pre>
                    </details>
                  ) : null}
                </div>
                {needsRetry && (
                  <button
                    type="button"
                    onClick={onRequestUpload}
                    disabled={retryBusy}
                    className="inline-flex shrink-0 items-center gap-1.5 rounded-md border border-[var(--border-strong)] bg-[var(--bg)] px-3 py-1.5 text-[12px] font-medium text-[var(--ink)] transition-colors duration-150 hover:bg-[var(--bg-subtle)] disabled:opacity-55"
                  >
                    {t.uploadToRetry}
                  </button>
                )}
              </section>
            )}

            {/* Guardrail Quarantine */}
            {guardrailInfo && (
              <section
                className="rounded-md border border-[var(--warn-border)] bg-[var(--warn-bg)] px-4 py-3.5 text-[13px] text-[var(--warn-ink)]"
                role="alert"
              >
                <div className="flex flex-wrap items-center justify-between gap-2 font-semibold">
                  <span className="inline-flex items-center gap-2">
                    <ShieldAlert className="h-4 w-4 shrink-0" strokeWidth={1.75} />
                    <span>{guardrailInfo.headline}</span>
                  </span>
                  <span className="rounded border border-[var(--warn-border)] px-2 py-0.5 font-mono text-[11px]">
                    {guardrailInfo.riskLabel}
                  </span>
                </div>
                <p className="mt-1.5 text-[12px] leading-relaxed">{guardrailInfo.summary}</p>
                {guardrailInfo.items.length > 0 ? (
                  <ul className="mt-3 space-y-2 border-t border-[var(--warn-border)] pt-2.5 text-[12px]">
                    {guardrailInfo.items.map((item, i) => (
                      <li key={i} className="leading-relaxed">
                        <span className="font-semibold">{item.title}:</span> {item.description}
                      </li>
                    ))}
                  </ul>
                ) : null}
                <p className="mt-3 text-[12px] leading-relaxed opacity-90">
                  <span className="font-medium">{t.recommendedAction}</span> {guardrailInfo.action}
                </p>
                {doc.guardrail.findings.length > 0 ? (
                  <details className="mt-2.5 text-[11px] opacity-80">
                    <summary className="cursor-pointer font-medium hover:opacity-100">
                      {t.technicalRuleIds}
                    </summary>
                    <p className="mt-1 font-mono">{doc.guardrail.findings.join(", ")}</p>
                  </details>
                ) : null}
              </section>
            )}

            {/* KZ Compliance Verdict */}
            {doc.validation_summary && (
              <section
                className={`rounded-md border px-4 py-3.5 ${
                  !doc.validation_summary.is_valid
                    ? "border-[var(--danger-border)] bg-[var(--danger-bg)] text-[var(--danger-ink)]"
                    : hasWarningsOnly
                      ? "border-[var(--warn-border)] bg-[var(--warn-bg)] text-[var(--warn-ink)]"
                      : "border-[var(--ok-border)] bg-[var(--ok-bg)] text-[var(--ok-ink)]"
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2 text-[13px] font-semibold">
                  <span className="inline-flex items-center gap-2">
                    {!doc.validation_summary.is_valid || hasWarningsOnly ? (
                      <AlertCircle className="h-4 w-4 shrink-0" strokeWidth={1.75} />
                    ) : (
                      <CheckCircle2 className="h-4 w-4 shrink-0" strokeWidth={1.75} />
                    )}
                    <span>
                      {!doc.validation_summary.is_valid
                        ? t.discrepanciesFound
                        : hasWarningsOnly
                          ? t.warningsFound
                          : t.allChecksPassed}
                    </span>
                  </span>
                  <span className="font-mono text-[11px] tabular-nums">
                    {t.issuesCount(doc.validation_summary.discrepancy_count)}
                  </span>
                </div>

                {doc.validation_summary.is_valid && !hasWarningsOnly ? (
                  <p className="mt-1.5 text-[12px] leading-relaxed">{t.allChecksPassedBody}</p>
                ) : resolvedDiscrepancies.length > 0 ? (
                  <ul
                    className={`mt-3 space-y-3 border-t pt-3 ${
                      hasWarningsOnly
                        ? "border-[var(--warn-border)]"
                        : "border-[var(--danger-border)]"
                    }`}
                  >
                    {resolvedDiscrepancies.map((raw, idx) => {
                      const info = explainDiscrepancy(raw, currencyCode, locale);
                      return (
                        <li key={idx} className="text-[12px] leading-relaxed">
                          <div className="font-semibold text-[13px]">{info.title}</div>
                          <p className="mt-0.5">{info.summary}</p>
                          {(info.expectedLabel || info.actualLabel || info.diffLabel) && (
                            <div
                              className={`mt-2 flex flex-wrap gap-x-5 gap-y-1 rounded border bg-[var(--bg)]/50 px-3 py-2 font-mono text-[11px] tabular-nums ${
                                hasWarningsOnly
                                  ? "border-[var(--warn-border)]"
                                  : "border-[var(--danger-border)]"
                              }`}
                            >
                              {info.expectedLabel ? (
                                <span>
                                  <span className="opacity-70">{t.expectedLabel}</span>{" "}
                                  <strong>{info.expectedLabel}</strong>
                                </span>
                              ) : null}
                              {info.actualLabel ? (
                                <span>
                                  <span className="opacity-70">{t.inDocumentLabel}</span>{" "}
                                  <strong>{info.actualLabel}</strong>
                                </span>
                              ) : null}
                              {info.diffLabel ? (
                                <span>
                                  <span className="opacity-70">{t.differenceLabel}</span>{" "}
                                  <strong>{info.diffLabel}</strong>
                                </span>
                              ) : null}
                            </div>
                          )}
                          <p className="mt-1.5 opacity-90">
                            <span className="font-medium">{t.actionLabel}</span> {info.action}
                          </p>
                        </li>
                      );
                    })}
                  </ul>
                ) : (
                  <p className="mt-1.5 text-[12px] leading-relaxed">
                    {t.fallbackDiscrepancyHint}
                  </p>
                )}

                <details className="mt-3 text-[11px] opacity-80">
                  <summary className="cursor-pointer font-medium hover:opacity-100">
                    {t.technicalDetails}
                  </summary>
                  <pre className="mt-1.5 whitespace-pre-wrap font-mono leading-relaxed">
                    {doc.validation_summary.human_readable}
                  </pre>
                </details>
              </section>
            )}

            {/* Extracted Financial Record */}
            {doc.extracted && (
              <section className="space-y-4">
                <div className="surface-card overflow-hidden rounded-xl">
                  <div
                    className="h-[2px] w-full"
                    style={{
                      background:
                        "linear-gradient(90deg, var(--accent-strong) 0%, var(--accent) 60%, var(--gold) 100%)",
                    }}
                    aria-hidden
                  />
                  <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border)] bg-[var(--bg-subtle)]/60 px-4 py-3">
                    <div>
                      <h3 className="text-[12px] font-medium text-[var(--ink-muted)]">
                        {t.extractedRecord}
                      </h3>
                      {effective.vat_mode ? (
                        <span className="mt-1 inline-flex items-center rounded-md border border-[var(--gold-border)] bg-[var(--gold-bg)] px-2 py-0.5 font-mono text-[11px] font-semibold text-[var(--gold-ink)]">
                          {formatVatMode(effective.vat_mode, locale)}
                        </span>
                      ) : null}
                    </div>
                    {effective.total_amount !== undefined && effective.total_amount !== null ? (
                      <div className="flex flex-col items-end gap-1">
                        <div className="text-accent-gradient font-mono text-[24px] font-semibold tracking-[-0.03em] tabular-nums sm:text-[28px]">
                          {formatMoney(effective.total_amount, currency)}
                        </div>
                        {hasTotalOverride ? (
                          <StatusBadge value="edited" prefix={badges.auditPrefix} locale={locale} />
                        ) : null}
                      </div>
                    ) : null}
                  </div>

                  <dl className="grid grid-cols-2 divide-x divide-y divide-[var(--border)] sm:grid-cols-4">
                    {[
                      [t.docNumber, String(effective.invoice_number ?? effective.document_number ?? "—"), true],
                      [t.date, String(effective.invoice_date ?? effective.document_date ?? "—"), true],
                      ...(effective.delivery_date
                        ? [[t.deliveryDate, String(effective.delivery_date), true] as [string, string, boolean]]
                        : []),
                      ...(effective.due_date
                        ? [[t.dueDate, String(effective.due_date), true] as [string, string, boolean]]
                        : []),
                      [t.currency, String(currency ?? "—"), true],
                      [t.subtotal, formatMoney(effective.subtotal), true],
                      [t.vatMode, formatVatMode(effective.vat_mode, locale), false],
                      [t.vatAmount, formatMoney(effective.vat_amount), true],
                    ].map(([label, val, isMono]) => (
                      <div key={String(label)} className="px-4 py-3">
                        <dt className="text-[11px] text-[var(--ink-muted)]">{String(label)}</dt>
                        <dd
                          className={`mt-1 truncate text-[13px] font-semibold text-[var(--ink)] ${
                            isMono ? "font-mono tabular-nums" : ""
                          }`}
                          title={String(val)}
                        >
                          {String(val)}
                        </dd>
                      </div>
                    ))}
                  </dl>
                </div>

                {(supplier.name || buyer.name) && (
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div className="surface-card rounded-xl p-4">
                      <div className="text-[11px] font-medium uppercase tracking-wide text-[var(--ink-muted)]">
                        {t.supplier}
                      </div>
                      <div className="mt-1 text-[14px] font-semibold text-[var(--ink)]">
                        {supplier.name ?? "—"}
                      </div>
                      {(supplier.bin || supplier.iban) && (
                        <div className="mt-2.5 flex flex-wrap gap-2 font-mono text-[11px] tabular-nums">
                          {supplier.bin ? (
                            <span className="rounded-md border border-[var(--border)] bg-[var(--bg-subtle)] px-2 py-0.5 text-[var(--ink-secondary)]">
                              {t.binIin} {supplier.bin}
                            </span>
                          ) : null}
                          {supplier.iban ? (
                            <span className="rounded-md border border-[var(--border)] bg-[var(--bg-subtle)] px-2 py-0.5 text-[var(--ink-secondary)]">
                              {t.iban} {supplier.iban}
                            </span>
                          ) : null}
                        </div>
                      )}
                    </div>
                    <div className="surface-card rounded-xl p-4">
                      <div className="text-[11px] font-medium uppercase tracking-wide text-[var(--ink-muted)]">
                        {t.buyer}
                      </div>
                      <div className="mt-1 text-[14px] font-semibold text-[var(--ink)]">
                        {buyer.name ?? "—"}
                      </div>
                      {(buyer.bin || buyer.iban) && (
                        <div className="mt-2.5 flex flex-wrap gap-2 font-mono text-[11px] tabular-nums">
                          {buyer.bin ? (
                            <span className="rounded-md border border-[var(--border)] bg-[var(--bg-subtle)] px-2 py-0.5 text-[var(--ink-secondary)]">
                              {t.binIin} {buyer.bin}
                            </span>
                          ) : null}
                          {buyer.iban ? (
                            <span className="rounded-md border border-[var(--border)] bg-[var(--bg-subtle)] px-2 py-0.5 text-[var(--ink-secondary)]">
                              {t.iban} {buyer.iban}
                            </span>
                          ) : null}
                        </div>
                      )}
                    </div>
                  </div>
                )}
              </section>
            )}

            {/* Line Items Table */}
            {lineItems.length > 0 && (
              <section>
                <h3 className="mb-2 text-[13px] font-semibold text-[var(--ink)]">
                  {t.lineItemsTitle(lineItems.length)}
                </h3>
                <div className="overflow-x-auto border-y border-[var(--border)]">
                  <table className="w-full text-left text-[13px]">
                    <thead className="border-b border-[var(--border)] bg-[var(--bg-subtle)] text-[12px] font-medium text-[var(--ink-secondary)]">
                      <tr>
                        <th className="py-2 pr-4 pl-2">{t.colDescription}</th>
                        <th className="px-3 py-2 text-right">{t.colQty}</th>
                        <th className="px-3 py-2 text-right">{t.colUnitPrice}</th>
                        <th className="py-2 pl-3 pr-2 text-right">{t.colLineTotal}</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--border)]">
                      {lineItems.map((item, idx) => (
                        <tr key={idx} className="hover:bg-[var(--bg-subtle)]">
                          <td className="py-2.5 pr-4 pl-2 text-[var(--ink)]">
                            {String(item.description ?? "—")}
                          </td>
                          <td className="px-3 py-2.5 text-right font-mono text-[12px] text-[var(--ink-secondary)] tabular-nums">
                            {String(item.quantity ?? "—")}
                          </td>
                          <td className="px-3 py-2.5 text-right font-mono text-[12px] text-[var(--ink-secondary)] tabular-nums">
                            {formatMoney(item.unit_price)}
                          </td>
                          <td className="py-2.5 pl-3 pr-2 text-right font-mono text-[12px] font-medium text-[var(--ink)] tabular-nums">
                            {formatMoney(item.line_total)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            )}

            {/* PII Masking Counts */}
            {piiEntries.length > 0 && (
              <section className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-[var(--border)] pb-4 text-[12px]">
                <span className="font-medium text-[var(--ink-secondary)]">
                  {t.piiMaskedTitle}
                </span>
                <div className="flex flex-wrap gap-2">
                  {piiEntries.map(([key, count]) => (
                    <span
                      key={key}
                      className="rounded border border-[var(--border)] bg-[var(--bg-subtle)] px-2 py-0.5 font-mono text-[11px] text-[var(--ink)] tabular-nums"
                    >
                      {key}: {count}
                    </span>
                  ))}
                </div>
              </section>
            )}

            {/* Field Evidence */}
            {evidenceEntries.length > 0 && (
              <section>
                <h3 className="mb-2 text-[13px] font-semibold text-[var(--ink)]">
                  {t.fieldEvidence}
                </h3>
                <ul className="divide-y divide-[var(--border)] border-y border-[var(--border)]">
                  {evidenceEntries.slice(0, 10).map(([field, ev]) => (
                    <li
                      key={field}
                      className="flex flex-col gap-1 py-2.5 sm:flex-row sm:items-center sm:justify-between sm:gap-4"
                    >
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-3">
                          <span className="font-mono text-[12px] font-medium text-[var(--accent-ink)]">
                            {field}
                          </span>
                          {ev.source_page ? (
                            <span className="font-mono text-[11px] text-[var(--ink-muted)] tabular-nums">
                              {t.pagePrefix}{String(ev.source_page)}
                            </span>
                          ) : null}
                          {ev.extraction_method ? (
                            <span className="font-mono text-[11px] text-[var(--ink-muted)]">
                              {String(ev.extraction_method)}
                            </span>
                          ) : null}
                        </div>
                        {ev.source_text ? (
                          <p className="mt-0.5 truncate font-mono text-[11px] text-[var(--ink-secondary)]">
                            “{String(ev.source_text)}”
                          </p>
                        ) : null}
                      </div>
                      <StatusBadge
                        value={String(ev.review_status ?? ev.status ?? "")}
                        locale={locale}
                      />
                    </li>
                  ))}
                </ul>
              </section>
            )}

            {/* Honest empty body when extracted is null and not failed/quarantined */}
            {!doc.extracted && doc.guardrail.is_safe !== false && !needsRetry && (
              <p className="text-[13px] text-[var(--ink-muted)]">{t.noExtractedYet}</p>
            )}
          </div>
        )}

        {activeTab === "review" && (
          <div className="grid grid-cols-1 gap-8 xl:grid-cols-12">
            {/* Audit Form */}
            <section className="xl:col-span-6">
              <h3 className="border-b border-[var(--border)] pb-2 text-[13px] font-semibold text-[var(--ink)]">
                {t.hitlTitle}
              </h3>

              {doc.human_review_decision && (
                <div className="mt-3 rounded-md border border-[var(--border)] bg-[var(--bg-subtle)] px-3.5 py-2.5 text-[12px] text-[var(--ink-secondary)]">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-medium text-[var(--ink)]">{t.currentStamp}</span>
                    <StatusBadge value={doc.human_review_decision} locale={locale} />
                  </div>
                  <div className="mt-1 flex flex-wrap gap-x-4 font-mono text-[11px] text-[var(--ink-muted)]">
                    <span>{doc.reviewed_by ?? t.unknown}</span>
                    <span>{formatDateTime(doc.reviewed_at)}</span>
                  </div>
                  {doc.review_notes ? <p className="mt-1">{doc.review_notes}</p> : null}
                  {doc.human_overrides && Object.keys(doc.human_overrides).length > 0 ? (
                    <div className="mt-1.5 flex flex-wrap gap-2 font-mono text-[11px] text-[var(--ink)]">
                      {Object.entries(doc.human_overrides).map(([k, v]) => (
                        <span key={k}>
                          {t.overridePrefix} {k} ={" "}
                          {v === null || v === undefined ? "null" : String(v)}
                        </span>
                      ))}
                    </div>
                  ) : null}
                </div>
              )}

              <form onSubmit={handleReviewSubmit} className="mt-4 space-y-4">
                <fieldset>
                  <legend className="text-[12px] font-medium text-[var(--ink-secondary)]">
                    {t.decisionLegend}
                  </legend>
                  <div className="mt-1.5 grid grid-cols-3 gap-2">
                    {(
                      [
                        { id: "approved", label: t.optApprove },
                        { id: "edited", label: t.optOverride },
                        { id: "rejected", label: t.optReject },
                      ] as const
                    ).map((opt) => {
                      const active = decision === opt.id;
                      return (
                        <button
                          key={opt.id}
                          type="button"
                          onClick={() => setDecision(opt.id)}
                          aria-pressed={active}
                          className={`rounded-md border px-3 py-2 text-[12px] font-medium transition-colors duration-150 ${
                            active
                              ? "border-[var(--accent)] bg-[var(--accent-wash)] text-[var(--accent-ink)]"
                              : "border-[var(--border-strong)] bg-[var(--bg)] text-[var(--ink-secondary)] hover:bg-[var(--bg-subtle)] hover:text-[var(--ink)]"
                          }`}
                        >
                          {opt.label}
                        </button>
                      );
                    })}
                  </div>
                </fieldset>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <label className="block text-[12px] font-medium text-[var(--ink-secondary)]">
                    {t.reviewerLabel}
                    <input
                      value={reviewer}
                      onChange={(e) => setReviewer(e.target.value)}
                      className="mt-1 w-full rounded-md border border-[var(--border-strong)] bg-[var(--bg)] px-3 py-2 text-base text-[var(--ink)] focus:border-[var(--accent)] focus:outline-none sm:text-[13px]"
                    />
                  </label>
                  {decision === "edited" && (
                    <label className="block text-[12px] font-medium text-[var(--ink-secondary)]">
                      {t.overrideTotalLabel}
                      <input
                        value={totalOverride}
                        onChange={(e) => setTotalOverride(e.target.value)}
                        placeholder="6065920.00"
                        className="mt-1 w-full rounded-md border border-[var(--border-strong)] bg-[var(--bg)] px-3 py-2 font-mono text-base text-[var(--ink)] tabular-nums focus:border-[var(--accent)] focus:outline-none sm:text-[13px]"
                      />
                    </label>
                  )}
                </div>

                <label className="block text-[12px] font-medium text-[var(--ink-secondary)]">
                  {t.auditNotesLabel}
                  <textarea
                    rows={3}
                    value={notes}
                    onChange={(e) => setNotes(e.target.value)}
                    placeholder={t.auditNotesPlaceholder}
                    className="mt-1 w-full rounded-md border border-[var(--border-strong)] bg-[var(--bg)] px-3 py-2 text-base text-[var(--ink)] focus:border-[var(--accent)] focus:outline-none sm:text-[13px]"
                  />
                </label>

                <div className="flex flex-wrap items-center gap-3">
                  <button
                    type="submit"
                    disabled={reviewBusy || doc.status === "pending" || doc.status === "processing"}
                    className="rounded-md bg-[var(--accent)] px-4 py-2 text-[13px] font-medium text-white transition-colors duration-150 hover:bg-[var(--accent-hover)] disabled:cursor-not-allowed disabled:opacity-55"
                  >
                    {reviewBusy ? t.saving : t.saveDecision}
                  </button>
                  {reviewMsg && (
                    <p
                      className={`text-[12px] font-medium ${
                        reviewMsg.kind === "ok"
                          ? "text-[var(--ok-ink)]"
                          : "text-[var(--danger-ink)]"
                      }`}
                    >
                      {reviewMsg.text}
                    </p>
                  )}
                </div>
              </form>
            </section>

            {/* Extraction Runs Table */}
            <section className="xl:col-span-6">
              <h3 className="border-b border-[var(--border)] pb-2 text-[13px] font-semibold text-[var(--ink)]">
                {t.extractionRunsTitle(doc.extraction_runs.length)}
              </h3>
              {doc.extraction_runs.length === 0 ? (
                <p className="mt-3 text-[13px] text-[var(--ink-muted)]">{t.noRunsYet}</p>
              ) : (
                <div className="mt-2 overflow-x-auto border-b border-[var(--border)]">
                  <table className="w-full text-left text-[12px]">
                    <thead className="border-b border-[var(--border)] text-[12px] font-medium text-[var(--ink-muted)]">
                      <tr>
                        <th className="py-2 pr-3">{t.colVersion}</th>
                        <th className="px-2 py-2">{t.colModel}</th>
                        <th className="px-2 py-2 text-right">{t.colLatency}</th>
                        <th className="py-2 pl-2 text-right">{t.colTokens}</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--border)] font-mono tabular-nums">
                      {doc.extraction_runs.map((run, idx) => (
                        <tr key={idx}>
                          <td className="py-2.5 pr-3 text-[var(--ink)]">v{run.run_version}</td>
                          <td className="px-2 py-2.5 text-[var(--ink-secondary)]">
                            {run.provider}/{run.model}
                          </td>
                          <td className="px-2 py-2.5 text-right text-[var(--ink)]">
                            {Math.round(run.latency_ms)} ms
                          </td>
                          <td className="py-2.5 pl-2 text-right text-[var(--ink-secondary)]">
                            {run.prompt_tokens + run.completion_tokens}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              <p className="mt-2 text-[12px] text-[var(--ink-muted)]">{t.immutableNote}</p>
            </section>
          </div>
        )}

        {activeTab === "qa" && (
          <div className="space-y-5">
            <div className="space-y-3">
              <div className="flex flex-col gap-2 sm:flex-row">
                <input
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && doc.status === "processed" && !qaBusy) {
                      void handleAsk();
                    }
                  }}
                  placeholder={t.qaPlaceholder}
                  aria-label={t.qaAria}
                  className="flex-1 rounded-md border border-[var(--border-strong)] bg-[var(--bg)] px-3.5 py-2.5 text-base text-[var(--ink)] placeholder:text-[var(--ink-muted)] focus:border-[var(--accent)] focus:outline-none sm:text-[13px]"
                />
                <button
                  type="button"
                  onClick={() => void handleAsk()}
                  disabled={qaBusy || doc.status !== "processed"}
                  className="inline-flex shrink-0 items-center justify-center gap-1.5 rounded-md bg-[var(--accent)] px-4 py-2.5 text-[13px] font-medium text-white transition-colors duration-150 hover:bg-[var(--accent-hover)] disabled:cursor-not-allowed disabled:opacity-50"
                >
                  <CornerDownLeft className="h-3.5 w-3.5" strokeWidth={1.75} />
                  <span>{qaBusy ? t.searching : t.askDoc}</span>
                </button>
              </div>

              <div className="flex flex-wrap gap-1.5">
                {t.quickQuestions.map((q) => (
                  <button
                    key={q}
                    type="button"
                    disabled={qaBusy || doc.status !== "processed"}
                    onClick={() => void handleAsk(q)}
                    className="rounded-md border border-[var(--border)] bg-[var(--bg-subtle)] px-2.5 py-1 text-[12px] text-[var(--ink-secondary)] transition-colors duration-150 hover:border-[var(--border-strong)] hover:text-[var(--ink)] disabled:cursor-not-allowed disabled:opacity-45"
                  >
                    {q}
                  </button>
                ))}
              </div>

              {doc.status !== "processed" && (
                <p className="rounded-md border border-[var(--warn-border)] bg-[var(--warn-bg)] px-3 py-2 text-[12px] text-[var(--warn-ink)]">
                  {t.qaProcessedOnly}
                </p>
              )}

              {qaError && (
                <div
                  className="rounded-md border border-[var(--danger-border)] bg-[var(--danger-bg)] px-3 py-2 text-[12px] text-[var(--danger-ink)]"
                  role="alert"
                >
                  {qaError}
                </div>
              )}
            </div>

            {qaHistory.length === 0 ? (
              <div className="border-t border-[var(--border)] pt-5 text-[13px] text-[var(--ink-muted)]">
                <p className="max-w-[65ch]">{t.qaEmptyHint}</p>
              </div>
            ) : (
              <div className="divide-y divide-[var(--border)] border-t border-[var(--border)]">
                {qaHistory.map((item, idx) => (
                  <section key={idx} className="py-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <h4 className="text-[13px] font-semibold text-[var(--ink)]">
                        {item.question}
                      </h4>
                      <div className="flex flex-wrap items-center gap-2">
                        <StatusBadge
                          value={item.answered ? "grounded" : "refused"}
                          locale={locale}
                        />
                        <StatusBadge value={item.retrieval_mode} locale={locale} />
                        <span className="font-mono text-[11px] text-[var(--ink-muted)] tabular-nums">
                          {Math.round(item.latency_ms)} ms
                        </span>
                      </div>
                    </div>

                    <p className="mt-2 max-w-[70ch] text-[14px] leading-relaxed text-[var(--ink)]">
                      {item.answer}
                    </p>

                    {item.citations.length > 0 && (
                      <ul className="mt-3 space-y-2">
                        {item.citations.map((cit, cIdx) => (
                          <li
                            key={cIdx}
                            className="rounded-md border border-[var(--border)] bg-[var(--bg-subtle)] px-3 py-2 text-[12px]"
                          >
                            <div className="flex flex-wrap items-center justify-between gap-3 font-mono text-[11px] text-[var(--ink-secondary)] tabular-nums">
                              <span>
                                {t.pagePrefix}{cit.page_number}
                                {cit.section_heading ? ` ${cit.section_heading}` : ""}
                              </span>
                              <span className="text-[var(--ink-muted)]">
                                rrf {cit.rrf_score.toFixed(3)}
                              </span>
                            </div>
                            <blockquote className="mt-1 text-[var(--ink)]">
                              “{cit.quote}”
                            </blockquote>
                          </li>
                        ))}
                      </ul>
                    )}
                  </section>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </article>
  );
}
