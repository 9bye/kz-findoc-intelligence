"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { FileUp, Moon, RefreshCw, Search, ShieldCheck, Sun, X } from "lucide-react";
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
import { DocumentInspector, type InspectorTab } from "@/components/DocumentInspector";

type SortMode = "action" | "newest";

const STATUS_PRIORITY: Record<string, number> = {
  failed: 0,
  quarantined: 1,
  processing: 2,
  pending: 3,
  scanned_needs_ocr: 4,
  processed: 5,
};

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
    title: "VAT discrepancy",
    note: "Deterministic audit flags mismatched subtotal and VAT math.",
  },
  {
    title: "Prompt injection",
    note: "Guardrail quarantines hostile PDF before any LLM call.",
  },
];

function isValidTab(raw: string | null): raw is InspectorTab {
  return raw === "audit" || raw === "review" || raw === "qa";
}

export default function HomePage() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [metrics, setMetrics] = useState<MetricsSummary | null>(null);
  const [docs, setDocs] = useState<DocumentSummary[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [selectedDoc, setSelectedDoc] = useState<DocumentDetail | null>(null);
  const [activeTab, setActiveTab] = useState<InspectorTab>("audit");
  const [statusFilter, setStatusFilter] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [sortMode, setSortMode] = useState<SortMode>("action");
  const [searchQuery, setSearchQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [isDragging, setIsDragging] = useState(false);
  const [shieldOpen, setShieldOpen] = useState(false);
  const [theme, setTheme] = useState<"light" | "dark">("light");
  const [banner, setBanner] = useState<{ kind: "ok" | "err"; text: string } | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const searchInputRef = useRef<HTMLInputElement>(null);
  const urlInitializedRef = useRef(false);

  // Sync theme state from DOM attribute set by anti-flash inline script.
  useEffect(() => {
    const current = document.documentElement.dataset.theme;
    setTheme(current === "dark" ? "dark" : "light");
  }, []);

  function toggleTheme() {
    const next = theme === "dark" ? "light" : "dark";
    setTheme(next);
    document.documentElement.dataset.theme = next;
    try {
      localStorage.setItem("kz-findoc-theme", next);
    } catch {
      // ignore storage failure
    }
  }

  function syncUrl(docId: string | null, tab: InspectorTab) {
    if (typeof window === "undefined") return;
    const params = new URLSearchParams(window.location.search);
    if (docId) {
      params.set("doc", docId);
    } else {
      params.delete("doc");
    }
    params.set("tab", tab);
    const qs = params.toString();
    const nextUrl = qs ? `${window.location.pathname}?${qs}` : window.location.pathname;
    window.history.replaceState(null, "", nextUrl);
  }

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

        let urlDocId: string | null = null;
        if (!urlInitializedRef.current && typeof window !== "undefined") {
          urlInitializedRef.current = true;
          const params = new URLSearchParams(window.location.search);
          urlDocId = params.get("doc");
          const urlTab = params.get("tab");
          if (isValidTab(urlTab)) {
            setActiveTab(urlTab);
          }
        }

        const target =
          preferId ?? urlDocId ?? selectedId ?? list.items[0]?.document_id ?? null;
        if (target) {
          setSelectedId(target);
          try {
            const detail = await getDocumentDetail(target);
            setSelectedDoc(detail);
          } catch {
            const fallback = list.items[0]?.document_id ?? null;
            if (fallback && fallback !== target) {
              setSelectedId(fallback);
              const detail = await getDocumentDetail(fallback);
              setSelectedDoc(detail);
            } else {
              setSelectedDoc(null);
            }
          }
        } else {
          setSelectedId(null);
          setSelectedDoc(null);
        }
      } catch (err) {
        setBanner({
          kind: "err",
          text:
            err instanceof Error
              ? err.message
              : "Unable to reach the backend API. Retry in a moment.",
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

  // Keyboard shortcuts: "/" focuses search, 1/2/3 switches dossier tabs.
  useEffect(() => {
    function handleKey(e: KeyboardEvent) {
      const target = e.target as HTMLElement | null;
      const tag = target?.tagName?.toLowerCase();
      const inField = tag === "input" || tag === "textarea" || tag === "select" || target?.isContentEditable;
      if (inField || e.metaKey || e.ctrlKey || e.altKey) return;

      if (e.key === "/") {
        e.preventDefault();
        searchInputRef.current?.focus();
      } else if (e.key === "1") {
        setActiveTab("audit");
        syncUrl(selectedId, "audit");
      } else if (e.key === "2") {
        setActiveTab("review");
        syncUrl(selectedId, "review");
      } else if (e.key === "3") {
        setActiveTab("qa");
        syncUrl(selectedId, "qa");
      }
    }
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [selectedId]);

  const displayedDocs = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    const filtered = q
      ? docs.filter(
          (item) =>
            item.filename.toLowerCase().includes(q) ||
            (item.supplier_name ?? "").toLowerCase().includes(q) ||
            (item.invoice_number ?? "").toLowerCase().includes(q),
        )
      : [...docs];

    if (sortMode === "action") {
      filtered.sort((a, b) => {
        const pa = STATUS_PRIORITY[a.status] ?? 9;
        const pb = STATUS_PRIORITY[b.status] ?? 9;
        if (pa !== pb) return pa - pb;
        return new Date(b.created_at).getTime() - new Date(a.created_at).getTime();
      });
    } else {
      filtered.sort((a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime());
    }
    return filtered;
  }, [docs, searchQuery, sortMode]);

  async function handleSelect(id: string) {
    setSelectedId(id);
    syncUrl(id, activeTab);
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

  function handleTabChange(tab: InspectorTab) {
    setActiveTab(tab);
    syncUrl(selectedId, tab);
  }

  async function handleSeedDemo() {
    setBusy(true);
    setBanner(null);
    try {
      const res = await seedDemoDocuments();
      const healedCount = res.seeded.filter((s) => !s.idempotent_replay).length;
      const failedCount = res.seeded.filter((s) => s.status === "failed").length;
      const firstId = res.seeded[0]?.document_id;
      setBanner({
        kind: failedCount > 0 ? "err" : "ok",
        text:
          failedCount > 0
            ? `Seeded ${res.total} demo samples (${failedCount} failed upstream; retry once Gemini recovers).`
            : healedCount > 0
              ? `Synced ${res.total} KZ compliance samples (${healedCount} processed).`
              : `All ${res.total} KZ compliance samples are already up to date.`,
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
      syncUrl(uploaded.document_id, activeTab);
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

  function handleDrop(e: React.DragEvent<HTMLElement>) {
    e.preventDefault();
    setIsDragging(false);
    const file = e.dataTransfer.files?.[0] ?? null;
    void handleUpload(file);
  }

  const actionableCount = useMemo(
    () =>
      docs.filter((d) =>
        ["failed", "quarantined", "processing", "scanned_needs_ocr"].includes(d.status),
      ).length,
    [docs],
  );

  return (
    <div className="flex min-h-screen flex-col bg-[var(--bg)] text-[var(--ink)]">
      {/* Top Bar */}
      <header className="relative z-20 flex h-14 shrink-0 items-center justify-between gap-4 border-b border-[var(--border)] bg-[var(--bg)] px-4 sm:px-6">
        <div className="flex min-w-0 items-center gap-4">
          <div className="flex items-center gap-2.5">
            <svg
              width="24"
              height="24"
              viewBox="0 0 24 24"
              fill="none"
              aria-hidden
              className="shrink-0"
            >
              <rect
                x="1"
                y="1"
                width="22"
                height="22"
                rx="5"
                stroke="currentColor"
                strokeWidth="1.5"
              />
              <path
                d="M6 8H18M6 12H14M6 16H11"
                stroke="currentColor"
                strokeWidth="1.5"
                strokeLinecap="round"
              />
              <circle cx="16.5" cy="16" r="1.75" fill="var(--accent)" />
            </svg>
            <h1 className="truncate text-[15px] font-semibold tracking-[-0.02em] text-[var(--ink)]">
              KZ FinDoc
            </h1>
          </div>

          {/* Inline compact telemetry (no 5-card grid) */}
          <div className="hidden items-center gap-4 border-l border-[var(--border)] pl-4 text-[12px] text-[var(--ink-secondary)] md:flex">
            <span className="font-mono text-[11px] tabular-nums">
              {metrics ? `${metrics.total_documents} docs` : "—"}
            </span>
            {actionableCount > 0 ? (
              <span className="font-mono text-[11px] font-medium text-[var(--warn-ink)] tabular-nums">
                {actionableCount} need attention
              </span>
            ) : metrics && metrics.total_documents > 0 ? (
              <span className="font-mono text-[11px] text-[var(--ok-ink)] tabular-nums">
                all clear
              </span>
            ) : null}
            {metrics?.avg_llm_latency_ms ? (
              <span className="font-mono text-[11px] text-[var(--ink-muted)] tabular-nums">
                avg {(metrics.avg_llm_latency_ms / 1000).toFixed(1)}s
              </span>
            ) : null}
            {health ? (
              <span className="font-mono text-[11px] text-[var(--ink-muted)]">
                {health.model}
              </span>
            ) : null}
          </div>
        </div>

        <div className="flex shrink-0 items-center gap-2">
          {/* PII Shield Popover */}
          <div className="relative">
            <button
              type="button"
              onClick={() => setShieldOpen((prev) => !prev)}
              aria-expanded={shieldOpen}
              className="inline-flex h-8 items-center gap-1.5 rounded-md border border-[var(--border)] bg-[var(--bg)] px-2.5 text-[12px] font-medium text-[var(--ink-secondary)] transition-colors duration-150 hover:bg-[var(--bg-subtle)] hover:text-[var(--ink)]"
            >
              <ShieldCheck className="h-3.5 w-3.5" strokeWidth={1.75} />
              <span className="hidden lg:inline">PII shield</span>
            </button>
            {shieldOpen && (
              <div
                role="dialog"
                aria-label="Privacy and PII masking details"
                className="fixed right-4 top-[60px] z-30 w-80 rounded-md border border-[var(--border-strong)] bg-[var(--bg)] p-4 text-[12px] text-[var(--ink-secondary)] shadow-[0_8px_24px_rgba(9,9,11,0.14)] sm:right-6"
              >
                <div className="flex items-start justify-between gap-2">
                  <p className="font-semibold text-[var(--ink)]">Gemini Free Tier privacy</p>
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
                  Do not upload confidential production files. PII masking automatically redacts KZ
                  BIN/IIN, IBAN, phone numbers, and emails before LLM and RAG embedding calls.
                </p>
              </div>
            )}
          </div>

          <button
            type="button"
            onClick={toggleTheme}
            aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
            className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-[var(--border)] bg-[var(--bg)] text-[var(--ink-secondary)] transition-colors duration-150 hover:bg-[var(--bg-subtle)] hover:text-[var(--ink)]"
          >
            {theme === "dark" ? (
              <Sun className="h-3.5 w-3.5" strokeWidth={1.75} />
            ) : (
              <Moon className="h-3.5 w-3.5" strokeWidth={1.75} />
            )}
          </button>

          <button
            type="button"
            onClick={() => void handleSeedDemo()}
            disabled={busy}
            className="hidden h-8 items-center rounded-md border border-[var(--border-strong)] bg-[var(--bg)] px-3 text-[12px] font-medium text-[var(--ink)] transition-colors duration-150 hover:bg-[var(--bg-subtle)] disabled:cursor-not-allowed disabled:opacity-55 sm:inline-flex"
          >
            Load 3 KZ samples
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
            className="inline-flex h-8 items-center gap-1.5 rounded-md bg-[var(--accent)] px-3 text-[12px] font-medium text-white transition-colors duration-150 hover:bg-[var(--accent-hover)] disabled:cursor-not-allowed disabled:opacity-55"
          >
            <FileUp className="h-3.5 w-3.5" strokeWidth={1.75} />
            <span>{busy ? "Processing…" : "Upload PDF"}</span>
          </button>

          <button
            type="button"
            onClick={() => void refresh()}
            aria-label="Refresh documents and metrics"
            className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-[var(--border)] bg-[var(--bg)] text-[var(--ink-secondary)] transition-colors duration-150 hover:bg-[var(--bg-subtle)] hover:text-[var(--ink)]"
          >
            <RefreshCw className="h-3.5 w-3.5" strokeWidth={1.75} />
          </button>
        </div>
      </header>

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

      {/* Split Workbench */}
      <main className="grid flex-1 grid-cols-1 lg:grid-cols-[340px_1fr]">
        {/* Left Register */}
        <aside
          onDragOver={(e) => {
            e.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={handleDrop}
          className={`flex flex-col border-b border-[var(--border)] bg-[var(--bg-subtle)] lg:min-h-[calc(100vh-56px)] lg:border-b-0 lg:border-r ${
            isDragging ? "ring-2 ring-inset ring-[var(--accent)]" : ""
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
                ref={searchInputRef}
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search documents"
                aria-label="Search documents"
                className="w-full rounded-md border border-[var(--border-strong)] bg-[var(--bg)] py-1.5 pl-8 pr-8 text-base text-[var(--ink)] placeholder:text-[var(--ink-muted)] focus:border-[var(--accent)] focus:outline-none sm:text-[13px]"
              />
              <kbd className="pointer-events-none absolute right-2 top-1/2 hidden -translate-y-1/2 sm:inline-flex">
                /
              </kbd>
            </div>

            <div className="grid grid-cols-3 gap-1.5">
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                aria-label="Filter by status"
                className="rounded-md border border-[var(--border-strong)] bg-[var(--bg)] px-2 py-1 text-[12px] text-[var(--ink-secondary)] focus:border-[var(--accent)] focus:outline-none"
              >
                <option value="">All status</option>
                <option value="failed">Failed</option>
                <option value="quarantined">Quarantined</option>
                <option value="processing">Processing</option>
                <option value="processed">Processed</option>
                <option value="scanned_needs_ocr">Needs OCR</option>
              </select>
              <select
                value={typeFilter}
                onChange={(e) => setTypeFilter(e.target.value)}
                aria-label="Filter by document type"
                className="rounded-md border border-[var(--border-strong)] bg-[var(--bg)] px-2 py-1 text-[12px] text-[var(--ink-secondary)] focus:border-[var(--accent)] focus:outline-none"
              >
                <option value="">All types</option>
                <option value="invoice">Invoice</option>
                <option value="contract">Contract</option>
                <option value="act">Act</option>
              </select>
              <select
                value={sortMode}
                onChange={(e) => setSortMode(e.target.value as SortMode)}
                aria-label="Sort documents"
                className="rounded-md border border-[var(--border-strong)] bg-[var(--bg)] px-2 py-1 text-[12px] text-[var(--ink-secondary)] focus:border-[var(--accent)] focus:outline-none"
              >
                <option value="action">Action first</option>
                <option value="newest">Newest</option>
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
            ) : displayedDocs.length === 0 ? (
              <div className="p-4 text-[13px] text-[var(--ink-secondary)]">
                <p className="font-semibold text-[var(--ink)]">
                  {docs.length === 0 ? "No documents loaded" : "No matching documents"}
                </p>
                <p className="mt-1 text-[12px] leading-relaxed text-[var(--ink-muted)]">
                  {docs.length === 0
                    ? "Load the 3 built-in KZ compliance samples or drop a PDF (4 MB max) into this register."
                    : "Adjust search or filters to view other records."}
                </p>
                {docs.length === 0 && (
                  <div className="mt-3 flex flex-col gap-2">
                    <button
                      type="button"
                      onClick={() => void handleSeedDemo()}
                      disabled={busy}
                      className="rounded-md bg-[var(--accent)] px-3 py-2 text-[12px] font-medium text-white transition-colors duration-150 hover:bg-[var(--accent-hover)] disabled:opacity-55"
                    >
                      Load 3 KZ samples
                    </button>
                    <button
                      type="button"
                      onClick={() => fileInputRef.current?.click()}
                      disabled={busy}
                      className="rounded-md border border-[var(--border-strong)] bg-[var(--bg)] px-3 py-2 text-[12px] font-medium text-[var(--ink)] transition-colors duration-150 hover:bg-[var(--bg-hover)] disabled:opacity-55"
                    >
                      Browse PDF (4 MB max)
                    </button>
                  </div>
                )}
              </div>
            ) : (
              <ul className="divide-y divide-[var(--border)]">
                {displayedDocs.map((item) => {
                  const active = selectedId === item.document_id;
                  const needsBadge = item.status !== "processed";
                  return (
                    <li key={item.document_id}>
                      <button
                        type="button"
                        onClick={() => void handleSelect(item.document_id)}
                        aria-current={active ? "true" : undefined}
                        className={`block w-full px-3.5 py-3 text-left transition-colors duration-150 ${
                          active
                            ? "bg-[var(--accent-wash)]"
                            : "hover:bg-[var(--bg-hover)]"
                        }`}
                      >
                        <div className="flex items-baseline justify-between gap-2">
                          <span className="truncate text-[13px] font-medium text-[var(--ink)]">
                            {item.filename}
                          </span>
                          <span className="shrink-0 font-mono text-[11px] font-medium text-[var(--ink)] tabular-nums">
                            {formatCompactMoney(item.total_amount, item.currency)}
                          </span>
                        </div>
                        <div className="mt-0.5 flex items-center justify-between gap-2 text-[12px] text-[var(--ink-secondary)]">
                          <span className="truncate">
                            {item.supplier_name || item.document_type || "Unclassified"}
                          </span>
                          {item.invoice_date ? (
                            <span className="shrink-0 font-mono text-[11px] text-[var(--ink-muted)] tabular-nums">
                              {item.invoice_date}
                            </span>
                          ) : null}
                        </div>
                        {(needsBadge || item.human_review_decision) && (
                          <div className="mt-2 flex flex-wrap items-center gap-1.5">
                            {needsBadge ? <StatusBadge value={item.status} /> : null}
                            {item.human_review_decision ? (
                              <StatusBadge value={item.human_review_decision} prefix="Audit:" />
                            ) : null}
                          </div>
                        )}
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>
        </aside>

        {/* Right Document Dossier */}
        <section className="min-w-0 bg-[var(--bg)]" aria-label="Document dossier">
          {selectedDoc ? (
            <DocumentInspector
              doc={selectedDoc}
              activeTab={activeTab}
              onTabChange={handleTabChange}
              onUpdated={(updated) => {
                setSelectedDoc(updated);
                void refresh(updated.document_id);
              }}
              onRetryDemo={() => void handleSeedDemo()}
              onRequestUpload={() => fileInputRef.current?.click()}
              retryBusy={busy}
            />
          ) : (
            <div className="flex h-full min-h-[460px] flex-col justify-center px-6 py-12 sm:px-12">
              <div className="max-w-xl">
                <h2 className="text-[22px] font-semibold tracking-[-0.025em] text-[var(--ink)]">
                  Financial document compliance workbench
                </h2>
                <p className="mt-2 text-[14px] leading-relaxed text-[var(--ink-secondary)]">
                  Inspect invoice and contract extractions, check Kazakhstan BIN/IIN, IBAN, and 12%
                  VAT math, log immutable HITL decisions, and query clauses with grounded Hybrid RAG.
                </p>

                <dl className="mt-6 divide-y divide-[var(--border)] border-y border-[var(--border)]">
                  {DEMO_SCENARIOS.map((s) => (
                    <div
                      key={s.title}
                      className="grid grid-cols-1 gap-1 py-3 sm:grid-cols-3 sm:gap-4"
                    >
                      <dt className="text-[13px] font-medium text-[var(--ink)]">{s.title}</dt>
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
                    className="rounded-md bg-[var(--accent)] px-4 py-2 text-[13px] font-medium text-white transition-colors duration-150 hover:bg-[var(--accent-hover)] disabled:opacity-55"
                  >
                    Load 3 KZ samples
                  </button>
                  <button
                    type="button"
                    onClick={() => fileInputRef.current?.click()}
                    disabled={busy}
                    className="rounded-md border border-[var(--border-strong)] bg-[var(--bg)] px-4 py-2 text-[13px] font-medium text-[var(--ink)] transition-colors duration-150 hover:bg-[var(--bg-subtle)] disabled:opacity-55"
                  >
                    Upload PDF (4 MB max)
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
