"use client";

import { useState } from "react";
import {
  CheckCircle2,
  FileSearch,
  MessageSquareQuote,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import {
  askDocumentQA,
  submitReview,
  type ContractQAResponse,
  type DocumentDetail,
} from "@/lib/api";
import { Badge } from "./Badge";

type TabKey = "extract" | "review" | "qa";

const QUICK_QUESTIONS = [
  "What is the total amount and VAT mode?",
  "Какой срок оплаты и есть ли пени/штрафы?",
  "Орындаушы қызмет көрсетуге қай күннен бастап кіріседі?",
  "Does this document mention Bitcoin or cryptocurrency payments?",
];

export function DocumentInspector({
  doc,
  onUpdated,
}: {
  doc: DocumentDetail;
  onUpdated: (updated: DocumentDetail) => void;
}) {
  const [tab, setTab] = useState<TabKey>("extract");
  const [decision, setDecision] = useState<"approved" | "edited" | "rejected">("approved");
  const [reviewer, setReviewer] = useState("reviewer@demo");
  const [notes, setNotes] = useState("");
  const [totalOverride, setTotalOverride] = useState("");
  const [reviewMsg, setReviewMsg] = useState<string | null>(null);
  const [reviewBusy, setReviewBusy] = useState(false);

  const [question, setQuestion] = useState("");
  const [qaBusy, setQaBusy] = useState(false);
  const [qaError, setQaError] = useState<string | null>(null);
  const [qaHistory, setQaHistory] = useState<ContractQAResponse[]>([]);

  const extracted = doc.extracted ?? {};
  const lineItems = Array.isArray(extracted.line_items)
    ? (extracted.line_items as Array<Record<string, unknown>>)
    : [];
  const piiEntries = Object.entries(doc.pii_counts || {}).filter(([, count]) => count > 0);
  const evidenceEntries =
    doc.evidence && typeof doc.evidence === "object"
      ? Object.entries(doc.evidence as Record<string, Record<string, unknown>>)
      : [];

  async function handleReviewSubmit(e: React.FormEvent) {
    e.preventDefault();
    setReviewBusy(true);
    setReviewMsg(null);
    try {
      const overrides: Record<string, string | null> = {};
      if (decision === "edited" && totalOverride.trim()) {
        overrides.total_amount = totalOverride.trim();
      }
      const updated = await submitReview(doc.document_id, {
        decision,
        reviewer: reviewer.trim() || "reviewer@demo",
        notes: notes.trim() || undefined,
        overrides: Object.keys(overrides).length > 0 ? overrides : undefined,
      });
      onUpdated(updated);
      setReviewMsg(`Saved decision: ${decision}`);
    } catch (err) {
      setReviewMsg(err instanceof Error ? err.message : "Failed to save review.");
    } finally {
      setReviewBusy(false);
    }
  }

  async function handleAsk(promptText?: string) {
    const q = (promptText ?? question).trim();
    if (q.length < 2) return;
    setQaBusy(true);
    setQaError(null);
    try {
      const res = await askDocumentQA(doc.document_id, q, 5);
      setQaHistory((prev) => [res, ...prev]);
      if (!promptText) setQuestion("");
    } catch (err) {
      setQaError(err instanceof Error ? err.message : "Q&A request failed.");
    } finally {
      setQaBusy(false);
    }
  }

  return (
    <div className="flex h-full flex-col rounded-2xl border border-slate-800 bg-slate-900/70 backdrop-blur">
      {/* Header */}
      <div className="border-b border-slate-800 p-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <h2 className="truncate text-base font-semibold text-white">{doc.filename}</h2>
            <p className="mt-0.5 font-mono text-[11px] text-slate-400">
              {doc.document_id} · {doc.page_count}p · sha256 {doc.content_sha256.slice(0, 12)}
            </p>
          </div>
          <div className="flex flex-wrap gap-1.5">
            <Badge value={doc.status} />
            {doc.document_type ? <Badge value={doc.document_type} /> : null}
            {doc.review_status ? <Badge value={doc.review_status} label="gate" /> : null}
            {doc.human_review_decision ? (
              <Badge value={doc.human_review_decision} label="human" />
            ) : null}
          </div>
        </div>

        {/* Tabs */}
        <div className="mt-4 flex gap-2">
          {[
            { id: "extract" as TabKey, label: "Extraction & Compliance", icon: FileSearch },
            { id: "review" as TabKey, label: "HITL Review", icon: CheckCircle2 },
            { id: "qa" as TabKey, label: "Contract Q&A (RAG)", icon: MessageSquareQuote },
          ].map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              type="button"
              onClick={() => setTab(id)}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                tab === id
                  ? "bg-teal-500/20 text-teal-200 ring-1 ring-teal-500/40"
                  : "bg-slate-800/60 text-slate-400 hover:bg-slate-800 hover:text-slate-200"
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {label}
            </button>
          ))}
        </div>
      </div>

      {/* Body */}
      <div className="flex-1 overflow-y-auto p-4 text-sm">
        {tab === "extract" && (
          <div className="space-y-4">
            {/* Guardrail */}
            <div
              className={`rounded-xl border p-3 ${
                doc.guardrail.is_safe
                  ? "border-emerald-500/25 bg-emerald-500/5 text-emerald-200"
                  : "border-amber-500/35 bg-amber-500/10 text-amber-200"
              }`}
            >
              <div className="flex items-center gap-2 text-xs font-semibold">
                {doc.guardrail.is_safe ? (
                  <ShieldCheck className="h-4 w-4 text-emerald-400" />
                ) : (
                  <ShieldAlert className="h-4 w-4 text-amber-400" />
                )}
                Guardrail: {doc.guardrail.is_safe ? "SAFE" : "QUARANTINED"} (risk:{" "}
                {doc.guardrail.risk_level})
              </div>
              {doc.guardrail.findings.length > 0 && (
                <ul className="mt-1.5 list-inside list-disc text-xs opacity-90">
                  {doc.guardrail.findings.map((f, i) => (
                    <li key={i}>{f}</li>
                  ))}
                </ul>
              )}
            </div>

            {doc.error_message && (
              <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-200">
                {doc.error_message}
              </div>
            )}

            {/* PII counts */}
            {piiEntries.length > 0 && (
              <div className="flex flex-wrap items-center gap-2 rounded-xl border border-violet-500/25 bg-violet-500/5 p-3 text-xs">
                <span className="font-semibold text-violet-200">PII masked before LLM/RAG:</span>
                {piiEntries.map(([k, count]) => (
                  <span
                    key={k}
                    className="rounded-md bg-violet-500/15 px-2 py-0.5 font-mono text-violet-200"
                  >
                    {k}: {count}
                  </span>
                ))}
              </div>
            )}

            {/* Validation summary */}
            {doc.validation_summary && (
              <div
                className={`rounded-xl border p-3 text-xs ${
                  doc.validation_summary.is_valid
                    ? "border-emerald-500/25 bg-emerald-500/5 text-emerald-200"
                    : "border-rose-500/30 bg-rose-500/10 text-rose-200"
                }`}
              >
                <div className="font-semibold">
                  KZ Compliance Validation:{" "}
                  {doc.validation_summary.is_valid ? "VALID" : "DISCREPANCIES FOUND"} (
                  {doc.validation_summary.discrepancy_count})
                </div>
                <pre className="mt-1.5 whitespace-pre-wrap font-mono text-[11px] opacity-90">
                  {doc.validation_summary.human_readable}
                </pre>
              </div>
            )}

            {/* Key fields */}
            {doc.extracted && (
              <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3">
                {[
                  ["Number", String(extracted.invoice_number ?? extracted.document_number ?? "—")],
                  ["Date", String(extracted.invoice_date ?? extracted.document_date ?? "—")],
                  ["Currency", String(extracted.currency ?? "—")],
                  ["Subtotal", String(extracted.subtotal ?? "—")],
                  ["VAT Mode", String(extracted.vat_mode ?? "—")],
                  ["VAT Amount", String(extracted.vat_amount ?? "—")],
                  ["Total", String(extracted.total_amount ?? "—")],
                ].map(([label, val]) => (
                  <div
                    key={label}
                    className="rounded-lg border border-slate-800 bg-slate-950/60 p-2.5"
                  >
                    <div className="text-[10px] uppercase tracking-wider text-slate-400">
                      {label}
                    </div>
                    <div className="mt-0.5 truncate font-mono text-xs font-medium text-white">
                      {val}
                    </div>
                  </div>
                ))}
              </div>
            )}

            {/* Line items */}
            {lineItems.length > 0 && (
              <div className="overflow-x-auto rounded-xl border border-slate-800">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-950/80 text-[10px] uppercase text-slate-400">
                    <tr>
                      <th className="px-3 py-2">Description</th>
                      <th className="px-3 py-2 text-right">Qty</th>
                      <th className="px-3 py-2 text-right">Price</th>
                      <th className="px-3 py-2 text-right">Total</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/80">
                    {lineItems.map((item, idx) => (
                      <tr key={idx} className="bg-slate-900/40">
                        <td className="px-3 py-1.5 text-slate-200">
                          {String(item.description ?? "—")}
                        </td>
                        <td className="px-3 py-1.5 text-right font-mono text-slate-300">
                          {String(item.quantity ?? "—")}
                        </td>
                        <td className="px-3 py-1.5 text-right font-mono text-slate-300">
                          {String(item.unit_price ?? "—")}
                        </td>
                        <td className="px-3 py-1.5 text-right font-mono text-white">
                          {String(item.line_total ?? "—")}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {/* Evidence spans */}
            {evidenceEntries.length > 0 && (
              <div className="space-y-1.5">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                  PII-Safe Field Evidence
                </h3>
                <div className="space-y-1.5">
                  {evidenceEntries.slice(0, 8).map(([field, ev]) => (
                    <div
                      key={field}
                      className="rounded-lg border border-slate-800/90 bg-slate-950/50 px-3 py-2 text-xs"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono font-semibold text-teal-300">{field}</span>
                        <Badge value={String(ev.status ?? "")} />
                      </div>
                      {ev.source_text ? (
                        <p className="mt-1 truncate font-mono text-[11px] text-slate-400">
                          p.{String(ev.source_page ?? "?")} · “{String(ev.source_text)}”
                        </p>
                      ) : null}
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {tab === "review" && (
          <div className="space-y-4">
            <form
              onSubmit={handleReviewSubmit}
              className="space-y-3 rounded-xl border border-slate-800 bg-slate-950/50 p-4"
            >
              <div className="grid grid-cols-3 gap-2">
                {(["approved", "edited", "rejected"] as const).map((opt) => (
                  <button
                    key={opt}
                    type="button"
                    onClick={() => setDecision(opt)}
                    className={`rounded-lg border px-3 py-2 text-xs font-medium capitalize transition ${
                      decision === opt
                        ? "border-teal-500/50 bg-teal-500/20 text-teal-200"
                        : "border-slate-800 bg-slate-900 text-slate-400 hover:text-slate-200"
                    }`}
                  >
                    {opt}
                  </button>
                ))}
              </div>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <label className="block text-xs text-slate-400">
                  Reviewer
                  <input
                    value={reviewer}
                    onChange={(e) => setReviewer(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-white focus:border-teal-500 focus:outline-none"
                  />
                </label>
                {decision === "edited" && (
                  <label className="block text-xs text-slate-400">
                    Override total_amount
                    <input
                      value={totalOverride}
                      onChange={(e) => setTotalOverride(e.target.value)}
                      placeholder="e.g. 112000.00"
                      className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 font-mono text-xs text-white focus:border-teal-500 focus:outline-none"
                    />
                  </label>
                )}
              </div>
              <label className="block text-xs text-slate-400">
                Audit notes
                <textarea
                  rows={2}
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  placeholder="Optional compliance review notes..."
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-white focus:border-teal-500 focus:outline-none"
                />
              </label>
              <button
                type="submit"
                disabled={reviewBusy}
                className="rounded-lg bg-teal-600 px-4 py-2 text-xs font-semibold text-white transition hover:bg-teal-500 disabled:opacity-50"
              >
                {reviewBusy ? "Saving..." : "Submit Audit Decision"}
              </button>
              {reviewMsg && <p className="text-xs text-teal-300">{reviewMsg}</p>}
            </form>

            <div>
              <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
                Immutable Extraction Runs ({doc.extraction_runs.length})
              </h3>
              <div className="space-y-2">
                {doc.extraction_runs.map((run, idx) => (
                  <div
                    key={idx}
                    className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-xs"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-mono font-semibold text-white">
                        v{run.run_version} · {run.provider} / {run.model}
                      </span>
                      <span className="font-mono text-slate-400">
                        {Math.round(run.latency_ms)} ms · {run.prompt_tokens + run.completion_tokens}{" "}
                        tok
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}

        {tab === "qa" && (
          <div className="space-y-4">
            <div className="space-y-2">
              <div className="flex gap-2">
                <input
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && handleAsk()}
                  placeholder="Ask about amounts, dates, penalties, VAT (RU / KK / EN)..."
                  className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white focus:border-teal-500 focus:outline-none"
                />
                <button
                  type="button"
                  onClick={() => handleAsk()}
                  disabled={qaBusy || doc.status !== "processed"}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-teal-600 px-4 py-2 text-xs font-semibold text-white transition hover:bg-teal-500 disabled:opacity-50"
                >
                  <Sparkles className="h-3.5 w-3.5" />
                  {qaBusy ? "Searching..." : "Ask"}
                </button>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {QUICK_QUESTIONS.map((q) => (
                  <button
                    key={q}
                    type="button"
                    disabled={qaBusy || doc.status !== "processed"}
                    onClick={() => handleAsk(q)}
                    className="rounded-full border border-slate-700 bg-slate-800/70 px-2.5 py-1 text-[11px] text-slate-300 transition hover:border-teal-500/50 hover:text-teal-200 disabled:opacity-40"
                  >
                    {q}
                  </button>
                ))}
              </div>
              {doc.status !== "processed" && (
                <p className="text-xs text-amber-300">
                  RAG Q&amp;A is only available for documents with status &ldquo;processed&rdquo;.
                </p>
              )}
              {qaError && (
                <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-2.5 text-xs text-rose-200">
                  {qaError}
                </div>
              )}
            </div>

            <div className="space-y-3">
              {qaHistory.map((item, idx) => (
                <div
                  key={idx}
                  className="space-y-2 rounded-xl border border-slate-800 bg-slate-950/60 p-3.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <span className="font-semibold text-white">Q: {item.question}</span>
                    <div className="flex gap-1.5">
                      <Badge value={item.answered ? "processed" : "quarantined"} label="answer" />
                      <Badge value={item.retrieval_mode} />
                      <span className="font-mono text-[10px] text-slate-400">
                        {Math.round(item.latency_ms)} ms
                      </span>
                    </div>
                  </div>
                  <p className="text-xs leading-relaxed text-slate-200">{item.answer}</p>
                  {item.citations.length > 0 && (
                    <div className="space-y-1 border-t border-slate-800 pt-2">
                      {item.citations.map((cit, cIdx) => (
                        <div
                          key={cIdx}
                          className="rounded-md bg-slate-900 px-2.5 py-1.5 font-mono text-[11px] text-slate-300"
                        >
                          <span className="font-semibold text-teal-300">
                            p.{cit.page_number}
                            {cit.section_heading ? ` · ${cit.section_heading}` : ""}
                          </span>
                          : “{cit.quote}”
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
