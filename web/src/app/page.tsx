"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  FileUp,
  FolderOpen,
  RefreshCw,
  Search,
  ShieldCheck,
  X,
} from "lucide-react";
import {
  getDocumentDetail,
  getHealth,
  getMetricsSummary,
  listDocuments,
  seedDemoDocuments,
  uploadPdfDocument,
  type DocumentDetail,
  type DocumentSummary,
  type HealthResponse,
  type MetricsSummary,
} from "@/lib/api";
import { StatusBadge } from "@/components/Badge";
import { DocumentInspector } from "@/components/DocumentInspector";

function formatCompactMoney(amount: string | null, currency: string | null): string {
  if (!amount) return "—";
  const num = Number(String(amount).replace(/\s+/g, "").replace(",", "."));
  if (!Number.isFinite(num)) return currency ? `${amount} ${currency}` : amount;
  const formatted = num
    .toLocaleString("en-US", { maximumFractionDigits: 2 })
    .replace(/,/g, "\u00a0");
  return currency ? `${formatted} ${currency}` : formatted;
}

const DEMO_SCENARIOS = [
  {
    title: "Valid KZ ЭСФ",
    note: "BIN/IIN, IBAN, and 12% VAT reconciliation pass.",
  },
  {
    title: "VAT Discrepancy",
    note: "Deterministic audit flags mismatched subtotal/VAT math.",
  },
  {
    title: "Prompt Injection",
    note: "Guardrail quarantines hostile PDF before any LLM call.",
  },
];

export default function HomePage() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [metrics, setMetrics] = useState<MetricsSummary | null>(null);
  const [docs, setDocs] = useState<DocumentSummary[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [selectedDoc, setSelectedDoc] = useState<DocumentDetail | null>(null);
  const [statusFilter, setStatusFilter] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [isDragging, setIsDragging] = useState(false);
  const [shieldOpen, setShieldOpen] = useState(false);
  const [banner, setBanner] = useState<{ kind: "ok" | "err"; text: string } | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const refresh = useCallback(
    async (preferId?: string) => {
      try {
        const [h, m, list] = await Promise.all([
          getHealth(),
          getMetricsSummary(),
          listDocuments({
            status: statusFilter || undefined,
            document_type: typeFilter || undefined,
            limit: 50,
          }),
        ]);
        setHealth(h);
        setMetrics(m);
        setDocs(list.items);
        const target = preferId ?? selectedId ?? list.items[0]?.document_id ?? null;
        if (target) {
          setSelectedId(target);
          try {
            const detail = await getDocumentDetail(target);
            setSelectedDoc(detail);
          } catch {
            setSelectedDoc(null);
          }
        } else {
          setSelectedId(null);
          setSelectedDoc(null);
        }
      } catch (err) {
        setBanner({
          kind: "err",
          text: err instanceof Error ? err.message : "Unable to reach backend API. Retry in a moment.",
        });
      } finally {
        setLoading(false);
      }
    },
    [selectedId, statusFilter, typeFilter],
  );

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const filteredDocs = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return docs;
    return docs.filter((item) => {
      return (
        item.filename.toLowerCase().includes(q) ||
        (item.supplier_name ?? "").toLowerCase().includes(q) ||
        (item.invoice_number ?? "").toLowerCase().includes(q)
      );
    });
  }, [docs, searchQuery]);

  async function handleSelect(id: string) {
    setSelectedId(id);
    try {
      const detail = await getDocumentDetail(id);
      setSelectedDoc(detail);
    } catch (err) {
      setBanner({
        kind: "err",
        text: err instanceof Error ? err.message : "Failed to load document dossier.",
      });
    }
  }

  async function handleSeedDemo() {
    setBusy(true);
    setBanner(null);
    try {
      const res = await seedDemoDocuments();
      const firstId = res.seeded[0]?.document_id;
      setBanner({
        kind: "ok",
        text: `Loaded ${res.total} synthetic KZ compliance samples into PostgreSQL.`,
      });
      await refresh(firstId);
    } catch (err) {
      setBanner({
        kind: "err",
        text: err instanceof Error ? err.message : "Failed to load KZ demo samples.",
      });
    } finally {
      setBusy(false);
    }
  }

  async function handleUpload(file: File | null) {
    if (!file) return;
    if (file.type && file.type !== "application/pdf" && !file.name.toLowerCase().endsWith(".pdf")) {
      setBanner({
        kind: "err",
        text: "Only PDF files are supported. Choose a .pdf document and try again.",
      });
      return;
    }
    if (file.size > 4 * 1024 * 1024) {
      setBanner({
        kind: "err",
        text: "File exceeds the 4 MB upload limit. Compress or split the PDF before uploading.",
      });
      return;
    }
    setBusy(true);
    setBanner(null);
    try {
      const uploaded = await uploadPdfDocument(file);
      setBanner({
        kind: "ok",
        text: uploaded.idempotent_replay
          ? `Idempotent replay: ${file.name} (${uploaded.status}).`
          : `Processed ${file.name} (${uploaded.status}).`,
      });
      await refresh(uploaded.document_id);
    } catch (err) {
      setBanner({
        kind: "err",
        text: err instanceof Error ? err.message : "PDF upload failed. Please retry.",
      });
    } finally {
      setBusy(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  }

  function handleDrop(e: React.DragEvent<HTMLDivElement>) {
    e.preventDefault();
    setIsDragging(false);
    const file = e.dataTransfer.files?.[0] ?? null;
    void handleUpload(file);
  }

  return (
    <div className="flex min-h-screen flex-col bg-[var(--canvas)] text-[var(--ink)]">
      {/* Top Command Header */}
      <header className="relative z-20 flex h-16 shrink-0 items-center justify-between gap-4 border-b border-[var(--border)] bg-[var(--surface)] px-4 sm:px-6">
        <div className="flex min-w-0 items-center gap-3">
          {/* Geometric Ledger Monogram */}
          <svg
            width="28"
            height="28"
            viewBox="0 0 28 28"
            fill="none"
            aria-hidden
            className="shrink-0"
          >
            <rect width="28" height="28" rx="6" fill="#0D5C4B" />
            <path d="M7 9H21M7 14H17M7 19H14" stroke="#F5F3EE" strokeWidth="1.75" strokeLinecap="round" />
            <circle cx="20" cy="19" r="2" fill="#B9DFCD" />
          </svg>
          <div className="flex min-w-0 items-baseline gap-2.5">
            <h1 className="truncate font-serif text-[20px] font-semibold tracking-[-0.02em] text-[var(--ink)]">
              KZ FinDoc
            </h1>
            {health ? (
              <span className="hidden items-center gap-1.5 font-mono text-[11px] text-[var(--ink-muted)] sm:inline-flex">
                <span className="h-1.5 w-1.5 rounded-full bg-[var(--ok-ink)]" aria-hidden />
                <span>
                  {health.model} · {health.app_env}
                </span>
              </span>
            ) : (
              <span className="hidden font-mono text-[11px] text-[var(--ink-muted)] sm:inline">
                connecting…
              </span>
            )}
          </div>
        </div>

        <div className="flex shrink-0 items-center gap-2">
          {/* Interactive PII Shield Popover */}
          <div className="relative">
            <button
              type="button"
              onClick={() => setShieldOpen((prev) => !prev)}
              aria-expanded={shieldOpen}
              className="inline-flex h-9 items-center gap-1.5 rounded-md border border-[var(--border)] bg-[var(--surface-subtle)] px-2.5 text-[12px] font-medium text-[var(--ink-secondary)] transition-colors duration-150 hover:border-[var(--border-strong)] hover:text-[var(--ink)]"
            >
              <ShieldCheck className="h-3.5 w-3.5 text-[var(--brand)]" strokeWidth={1.75} />
              <span className="hidden md:inline">PII Shield</span>
            </button>

            {shieldOpen && (
              <div
                role="dialog"
                aria-label="Privacy and PII masking details"
                className="fixed right-4 top-[68px] z-30 w-80 rounded-lg border border-[var(--border-strong)] bg-[var(--surface)] p-4 text-[12px] text-[var(--ink-secondary)] shadow-[0_8px_24px_rgba(18,22,27,0.10)] sm:right-6"
              >
                <div className="flex items-start justify-between gap-2">
                  <p className="font-semibold text-[var(--ink)]">Public Demo · Gemini Free Tier</p>
                  <button
                    type="button"
                    onClick={() => setShieldOpen(false)}
                    aria-label="Close privacy details"
                    className="rounded p-0.5 text-[var(--ink-muted)] hover:text-[var(--ink)]"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
                <p className="mt-1.5 leading-relaxed">
                  Do not upload confidential production files. Before any LLM or RAG embedding call,
                  PII masking automatically redacts KZ BIN/IIN, IBAN, phone numbers, and email
                  addresses.
                </p>
              </div>
            )}
          </div>

          <button
            type="button"
            onClick={() => void handleSeedDemo()}
            disabled={busy}
            className="hidden h-9 items-center rounded-md border border-[var(--border-strong)] bg-[var(--surface)] px-3 text-[12px] font-medium text-[var(--ink)] transition-colors duration-150 hover:bg-[var(--surface-subtle)] disabled:cursor-not-allowed disabled:opacity-55 sm:inline-flex"
          >
            Load 3 KZ Samples
          </button>

          <input
            ref={fileInputRef}
            type="file"
            accept="application/pdf"
            className="hidden"
            onChange={(e) => void handleUpload(e.target.files?.[0] ?? null)}
          />
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            disabled={busy}
            className="inline-flex h-9 items-center gap-1.5 rounded-md bg-[var(--brand)] px-3.5 text-[12px] font-medium text-white transition-colors duration-150 hover:bg-[var(--brand-hover)] disabled:cursor-not-allowed disabled:opacity-55"
          >
            <FileUp className="h-3.5 w-3.5" strokeWidth={1.75} />
            <span>{busy ? "Processing…" : "Upload PDF"}</span>
          </button>

          <button
            type="button"
            onClick={() => void refresh()}
            aria-label="Refresh documents and metrics"
            className="inline-flex h-9 w-9 items-center justify-center rounded-md border border-[var(--border)] bg-[var(--surface)] text-[var(--ink-secondary)] transition-colors duration-150 hover:border-[var(--border-strong)] hover:text-[var(--ink)]"
          >
            <RefreshCw className="h-3.5 w-3.5" strokeWidth={1.75} />
          </button>
        </div>
      </header>

      {/* Slim Architectural Telemetry Strip */}
      <section
        aria-label="System telemetry"
        className="grid shrink-0 grid-cols-2 divide-x divide-y divide-[var(--border)] border-b border-[var(--border)] bg-[var(--rail)] sm:grid-cols-5 sm:divide-y-0"
      >
        {[
          ["Documents", metrics ? String(metrics.total_documents) : "—"],
          ["Processed", metrics ? String(metrics.by_status.processed ?? 0) : "—"],
          [
            "Auto-Accepted",
            metrics ? `${Math.round((metrics.auto_accept_rate ?? 0) * 100)}%` : "—",
          ],
          [
            "Compliance Pass",
            metrics ? `${Math.round((metrics.validation_pass_rate ?? 0) * 100)}%` : "—",
          ],
          [
            "Avg Latency",
            metrics?.avg_llm_latency_ms
              ? `${(metrics.avg_llm_latency_ms / 1000).toFixed(1)} s`
              : "—",
          ],
        ].map(([label, val]) => (
          <div key={label} className="flex items-baseline justify-between gap-2 px-4 py-2 sm:px-5">
            <span className="text-[11px] font-medium text-[var(--ink-secondary)]">{label}</span>
            <span className="font-mono text-[13px] font-semibold text-[var(--ink)] tabular-nums">
              {val}
            </span>
          </div>
        ))}
      </section>

      {/* Dismissible Status Notice */}
      {banner && (
        <div
          role={banner.kind === "err" ? "alert" : "status"}
          className={`flex items-center justify-between gap-3 border-b px-4 py-2 text-[12px] font-medium sm:px-6 ${
            banner.kind === "ok"
              ? "border-[var(--ok-border)] bg-[var(--ok-bg)] text-[var(--ok-ink)]"
              : "border-[var(--danger-border)] bg-[var(--danger-bg)] text-[var(--danger-ink)]"
          }`}
        >
          <span>{banner.text}</span>
          <button
            type="button"
            onClick={() => setBanner(null)}
            aria-label="Dismiss message"
            className="rounded p-0.5 opacity-75 hover:opacity-100"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      {/* Main Split Workbench */}
      <main className="grid flex-1 grid-cols-1 lg:grid-cols-[360px_1fr]">
        {/* Left Document Register */}
        <aside
          onDragOver={(e) => {
            e.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={handleDrop}
          className={`flex flex-col border-b border-[var(--border)] bg-[var(--rail)] transition-colors duration-150 lg:min-h-[calc(100vh-105px)] lg:border-b-0 lg:border-r ${
            isDragging ? "ring-2 ring-inset ring-[var(--brand)] bg-[var(--brand-wash)]" : ""
          }`}
          aria-label="Document register"
        >
          <div className="space-y-2 border-b border-[var(--border)] p-3">
            <div className="relative">
              <Search
                className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--ink-muted)]"
                strokeWidth={1.75}
              />
              <input
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search file, supplier, or number..."
                aria-label="Search documents"
                className="w-full rounded-md border border-[var(--border-strong)] bg-[var(--surface)] py-1.5 pl-8 pr-3 text-[12px] text-[var(--ink)] placeholder:text-[var(--ink-muted)] focus:border-[var(--brand)] focus:outline-none"
              />
            </div>

            <div className="grid grid-cols-2 gap-1.5">
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                aria-label="Filter by status"
                className="rounded-md border border-[var(--border-strong)] bg-[var(--surface)] px-2 py-1 text-[11px] font-medium text-[var(--ink-secondary)] focus:border-[var(--brand)] focus:outline-none"
              >
                <option value="">All statuses</option>
                <option value="processed">Processed</option>
                <option value="quarantined">Quarantined</option>
                <option value="failed">Failed</option>
                <option value="scanned_needs_ocr">Needs OCR</option>
              </select>
              <select
                value={typeFilter}
                onChange={(e) => setTypeFilter(e.target.value)}
                aria-label="Filter by document type"
                className="rounded-md border border-[var(--border-strong)] bg-[var(--surface)] px-2 py-1 text-[11px] font-medium text-[var(--ink-secondary)] focus:border-[var(--brand)] focus:outline-none"
              >
                <option value="">All types</option>
                <option value="invoice">Invoice</option>
                <option value="contract">Contract</option>
                <option value="act">Act</option>
              </select>
            </div>
          </div>

          <div className="flex-1 overflow-y-auto">
            {loading ? (
              <div className="divide-y divide-[var(--border)]">
                {[0, 1, 2].map((idx) => (
                  <div key={idx} className="space-y-2 p-3.5">
                    <div className="h-3.5 w-3/4 animate-pulse rounded bg-[var(--border)]" />
                    <div className="h-3 w-1/2 animate-pulse rounded bg-[var(--border)]" />
                  </div>
                ))}
              </div>
            ) : filteredDocs.length === 0 ? (
              <div className="p-4 text-[12px] text-[var(--ink-secondary)]">
                <p className="font-semibold text-[var(--ink)]">
                  {docs.length === 0 ? "Register is empty" : "No matching documents"}
                </p>
                <p className="mt-1 leading-relaxed text-[var(--ink-muted)]">
                  {docs.length === 0
                    ? "Load the 3 built-in KZ compliance scenarios or drop a PDF (≤ 4 MB) here."
                    : "Adjust your search query or filters to see other records."}
                </p>
                {docs.length === 0 && (
                  <div className="mt-3 flex flex-col gap-2">
                    <button
                      type="button"
                      onClick={() => void handleSeedDemo()}
                      disabled={busy}
                      className="rounded-md bg-[var(--brand)] px-3 py-2 text-[12px] font-medium text-white transition-colors duration-150 hover:bg-[var(--brand-hover)] disabled:opacity-55"
                    >
                      Load 3 KZ Samples
                    </button>
                    <button
                      type="button"
                      onClick={() => fileInputRef.current?.click()}
                      disabled={busy}
                      className="rounded-md border border-[var(--border-strong)] bg-[var(--surface)] px-3 py-2 text-[12px] font-medium text-[var(--ink)] transition-colors duration-150 hover:bg-[var(--surface-subtle)] disabled:opacity-55"
                    >
                      Browse PDF (≤ 4 MB)
                    </button>
                  </div>
                )}
              </div>
            ) : (
              <ul className="divide-y divide-[var(--border)]">
                {filteredDocs.map((item) => {
                  const active = selectedId === item.document_id;
                  return (
                    <li key={item.document_id}>
                      <button
                        type="button"
                        onClick={() => void handleSelect(item.document_id)}
                        aria-current={active ? "true" : undefined}
                        className={`block w-full px-3.5 py-3 text-left transition-colors duration-150 ${
                          active
                            ? "bg-[var(--brand-wash)] text-[var(--brand-ink)]"
                            : "hover:bg-[var(--rail-hover)]"
                        }`}
                      >
                        <div className="flex items-baseline justify-between gap-2">
                          <span className="truncate text-[13px] font-semibold text-[var(--ink)]">
                            {item.filename}
                          </span>
                          <span className="shrink-0 font-mono text-[11px] font-medium text-[var(--ink)] tabular-nums">
                            {formatCompactMoney(item.total_amount, item.currency)}
                          </span>
                        </div>
                        <div className="mt-0.5 flex items-center justify-between gap-2 text-[11px] text-[var(--ink-secondary)]">
                          <span className="truncate">
                            {item.supplier_name || item.document_type || "Unclassified"}
                          </span>
                          {item.invoice_date ? (
                            <span className="shrink-0 font-mono text-[var(--ink-muted)] tabular-nums">
                              {item.invoice_date}
                            </span>
                          ) : null}
                        </div>
                        <div className="mt-2 flex flex-wrap items-center gap-1.5">
                          <StatusBadge value={item.status} />
                          {item.human_review_decision ? (
                            <StatusBadge value={item.human_review_decision} prefix="Audit:" />
                          ) : null}
                        </div>
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>
        </aside>

        {/* Right Document Dossier */}
        <section className="min-w-0 bg-[var(--surface)]" aria-label="Document dossier">
          {selectedDoc ? (
            <DocumentInspector
              doc={selectedDoc}
              onUpdated={(updated) => {
                setSelectedDoc(updated);
                void refresh(updated.document_id);
              }}
            />
          ) : (
            <div className="flex h-full min-h-[460px] flex-col justify-center px-6 py-12 sm:px-12">
              <div className="max-w-xl">
                <FolderOpen className="h-6 w-6 text-[var(--brand)]" strokeWidth={1.5} />
                <h2 className="mt-3 font-serif text-2xl font-semibold tracking-[-0.02em] text-[var(--ink)]">
                  Financial Document Compliance Workbench
                </h2>
                <p className="mt-2 text-[14px] leading-relaxed text-[var(--ink-secondary)]">
                  Inspect structured invoice and contract extractions, verify Kazakhstan BIN/IIN,
                  IBAN, and 12% VAT arithmetic, record immutable HITL audit decisions, and run
                  grounded Hybrid RAG Q&amp;A.
                </p>

                <dl className="mt-6 divide-y divide-[var(--border)] border-y border-[var(--border)]">
                  {DEMO_SCENARIOS.map((s) => (
                    <div key={s.title} className="grid grid-cols-1 gap-1 py-3 sm:grid-cols-3 sm:gap-4">
                      <dt className="text-[13px] font-semibold text-[var(--ink)]">{s.title}</dt>
                      <dd className="text-[13px] text-[var(--ink-secondary)] sm:col-span-2">
                        {s.note}
                      </dd>
                    </div>
                  ))}
                </dl>

                <div className="mt-6 flex flex-wrap gap-2.5">
                  <button
                    type="button"
                    onClick={() => void handleSeedDemo()}
                    disabled={busy}
                    className="rounded-md bg-[var(--brand)] px-4 py-2 text-[13px] font-medium text-white transition-colors duration-150 hover:bg-[var(--brand-hover)] disabled:opacity-55"
                  >
                    Load 3 KZ Samples
                  </button>
                  <button
                    type="button"
                    onClick={() => fileInputRef.current?.click()}
                    disabled={busy}
                    className="rounded-md border border-[var(--border-strong)] bg-[var(--surface)] px-4 py-2 text-[13px] font-medium text-[var(--ink)] transition-colors duration-150 hover:bg-[var(--surface-subtle)] disabled:opacity-55"
                  >
                    Upload PDF (≤ 4 MB)
                  </button>
                </div>
              </div>
            </div>
          )}
        </section>
      </main>
    </div>
  );
}
