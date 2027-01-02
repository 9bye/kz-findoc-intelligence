"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Download, FileUp, Inbox, Moon, RefreshCw, Search, ShieldCheck, Sun, X } from "lucide-react";
import {
  getDocumentDetail,
  getExportUrl,
  getHealth,
  getMetricsSummary,
  listDocuments,
  uploadPdfDocument,
  type DocumentDetail,
  type DocumentSummary,
  type MetricsSummary,
} from "@/lib/api";
import { StatusBadge } from "@/components/Badge";
import { DocumentInspector, type InspectorTab } from "@/components/DocumentInspector";
import {
  DEFAULT_LOCALE,
  isLocale,
  LOCALE_STORAGE_KEY,
  MESSAGES,
  type Locale,
} from "@/lib/i18n";

const LOCALE_OPTIONS: Array<{ id: Locale; short: string; label: string }> = [
  { id: "kk", short: "KK", label: "Қазақша" },
  { id: "ru", short: "RU", label: "Русский" },
  { id: "en", short: "EN", label: "English" },
];

type SortMode = "action" | "newest";

function needsAttention(d: DocumentSummary): boolean {
  if (["failed", "quarantined", "processing", "pending", "scanned_needs_ocr"].includes(d.status)) {
    return true;
  }
  return (
    d.status === "processed" &&
    !d.human_review_decision &&
    (d.is_valid === false ||
      d.review_status === "needs_review" ||
      d.review_status === "ambiguous" ||
      d.review_status === "rejected")
  );
}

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

function isValidTab(raw: string | null): raw is InspectorTab {
  return raw === "audit" || raw === "review" || raw === "qa";
}

function isAbortError(err: unknown): boolean {
  return (
    (err instanceof DOMException && err.name === "AbortError") ||
    (err instanceof Error && err.name === "AbortError")
  );
}

export function WorkbenchClient() {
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
  const [exportOpen, setExportOpen] = useState(false);
  const [theme, setTheme] = useState<"light" | "dark">("light");
  const [locale, setLocale] = useState<Locale>(DEFAULT_LOCALE);
  const [banner, setBanner] = useState<{ kind: "ok" | "err"; text: string } | null>(null);
  const t = MESSAGES[locale];
  const fileInputRef = useRef<HTMLInputElement>(null);
  const searchInputRef = useRef<HTMLInputElement>(null);
  const dossierRef = useRef<HTMLElement>(null);
  const urlInitializedRef = useRef(false);
  const selectedIdRef = useRef<string | null>(null);
  const refreshAbortRef = useRef<AbortController | null>(null);
  const refreshSeqRef = useRef(0);
  const detailAbortRef = useRef<AbortController | null>(null);
  const detailSeqRef = useRef(0);

  const selectIdState = useCallback((id: string | null) => {
    selectedIdRef.current = id;
    setSelectedId(id);
  }, []);

  // Sync theme and language preferences from localStorage.
  useEffect(() => {
    const current = document.documentElement.dataset.theme;
    setTheme(current === "dark" ? "dark" : "light");
    try {
      const savedLang = localStorage.getItem(LOCALE_STORAGE_KEY);
      if (isLocale(savedLang)) {
        setLocale(savedLang);
        document.documentElement.lang = savedLang;
      } else {
        document.documentElement.lang = DEFAULT_LOCALE;
      }
    } catch {
      document.documentElement.lang = DEFAULT_LOCALE;
    }
  }, []);

  function changeLocale(next: Locale) {
    setLocale(next);
    document.documentElement.lang = next;
    try {
      localStorage.setItem(LOCALE_STORAGE_KEY, next);
    } catch {
      // ignore storage failure
    }
  }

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

  const loadDocumentDetail = useCallback(
    async (targetId: string, fallbackId?: string | null) => {
      detailAbortRef.current?.abort();
      const controller = new AbortController();
      detailAbortRef.current = controller;
      const reqId = ++detailSeqRef.current;

      try {
        const detail = await getDocumentDetail(targetId, controller.signal);
        if (controller.signal.aborted || reqId !== detailSeqRef.current) return;
        setSelectedDoc(detail);
      } catch (err) {
        if (isAbortError(err) || reqId !== detailSeqRef.current) return;
        if (fallbackId && fallbackId !== targetId) {
          selectIdState(fallbackId);
          try {
            const detail = await getDocumentDetail(fallbackId, controller.signal);
            if (controller.signal.aborted || reqId !== detailSeqRef.current) return;
            setSelectedDoc(detail);
          } catch (fallbackErr) {
            if (isAbortError(fallbackErr) || reqId !== detailSeqRef.current) return;
            setSelectedDoc(null);
          }
        } else if (fallbackId === undefined) {
          setBanner({
            kind: "err",
            text: err instanceof Error ? err.message : t.banners.loadDossierError,
          });
        } else {
          setSelectedDoc(null);
        }
      }
    },
    [selectIdState, t.banners.loadDossierError],
  );

  const refresh = useCallback(
    async (preferId?: string) => {
      refreshAbortRef.current?.abort();
      const controller = new AbortController();
      refreshAbortRef.current = controller;
      const reqId = ++refreshSeqRef.current;

      try {
        const [, m, list] = await Promise.all([
          getHealth(controller.signal),
          getMetricsSummary(controller.signal),
          listDocuments(
            {
              status: statusFilter || undefined,
              document_type: typeFilter || undefined,
              limit: 50,
            },
            controller.signal,
          ),
        ]);
        if (controller.signal.aborted || reqId !== refreshSeqRef.current) return;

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
          preferId ?? urlDocId ?? selectedIdRef.current ?? list.items[0]?.document_id ?? null;
        if (target) {
          if (selectedIdRef.current !== target) {
            selectIdState(target);
          }
          await loadDocumentDetail(target, list.items[0]?.document_id ?? null);
        } else {
          detailAbortRef.current?.abort();
          selectIdState(null);
          setSelectedDoc(null);
        }
      } catch (err) {
        if (isAbortError(err) || reqId !== refreshSeqRef.current) return;
        setBanner({
          kind: "err",
          text:
            err instanceof Error
              ? err.message
              : t.banners.apiUnreachableError,
        });
      } finally {
        if (reqId === refreshSeqRef.current) {
          setLoading(false);
        }
      }
    },
    [statusFilter, typeFilter, selectIdState, loadDocumentDetail, t.banners.apiUnreachableError],
  );

  useEffect(() => {
    void refresh();
  }, [refresh]);

  useEffect(() => {
    return () => {
      refreshAbortRef.current?.abort();
      detailAbortRef.current?.abort();
    };
  }, []);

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
        syncUrl(selectedIdRef.current, "audit");
      } else if (e.key === "2") {
        setActiveTab("review");
        syncUrl(selectedIdRef.current, "review");
      } else if (e.key === "3") {
        setActiveTab("qa");
        syncUrl(selectedIdRef.current, "qa");
      }
    }
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, []);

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
        const rank = (d: DocumentSummary) => {
          if (d.status === "processed" && !d.human_review_decision) {
            if (d.is_valid === false || d.review_status === "rejected") return 4.2;
            if (d.review_status === "needs_review" || d.review_status === "ambiguous") return 4.6;
          }
          return STATUS_PRIORITY[d.status] ?? 9;
        };
        const pa = rank(a);
        const pb = rank(b);
        if (pa !== pb) return pa - pb;
        return new Date(b.created_at).getTime() - new Date(a.created_at).getTime();
      });
    } else {
      filtered.sort((a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime());
    }
    return filtered;
  }, [docs, searchQuery, sortMode]);

  function handleSelect(id: string) {
    selectIdState(id);
    syncUrl(id, activeTab);
    void loadDocumentDetail(id);
    if (typeof window !== "undefined" && window.innerWidth < 1024) {
      dossierRef.current?.scrollIntoView?.({ behavior: "smooth", block: "start" });
    }
  }

  function handleTabChange(tab: InspectorTab) {
    setActiveTab(tab);
    syncUrl(selectedIdRef.current, tab);
  }

  async function handleUpload(file: File | null) {
    if (!file) return;
    if (file.type && file.type !== "application/pdf" && !file.name.toLowerCase().endsWith(".pdf")) {
      setBanner({
        kind: "err",
        text: t.banners.onlyPdfError,
      });
      return;
    }
    if (file.size > 4 * 1024 * 1024) {
      setBanner({
        kind: "err",
        text: t.banners.fileTooLargeError,
      });
      return;
    }
    setBusy(true);
    setBanner(null);
    try {
      const uploaded = await uploadPdfDocument(file);
      const statusLabel = t.badges.labels[uploaded.status] ?? uploaded.status;
      setBanner({
        kind: "ok",
        text: uploaded.idempotent_replay
          ? t.banners.idempotentReplay(file.name, statusLabel)
          : t.banners.processedFile(file.name, statusLabel),
      });
      await refresh(uploaded.document_id);
      syncUrl(uploaded.document_id, activeTab);
    } catch (err) {
      setBanner({
        kind: "err",
        text: err instanceof Error ? err.message : t.banners.uploadFailedError,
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

  const actionableCount = useMemo(() => docs.filter(needsAttention).length, [docs]);

  return (
    <div className="flex min-h-screen flex-col bg-[var(--bg)] text-[var(--ink)]">
      {/* Top Bar */}
      <header className="relative z-20 flex min-h-16 shrink-0 flex-wrap items-center justify-between gap-x-2 gap-y-2 border-b border-[var(--border)] bg-[var(--bg-elevated)]/90 px-4 py-2 backdrop-blur-md sm:h-16 sm:flex-nowrap sm:gap-4 sm:px-6 sm:py-0">
        <div className="flex min-w-0 items-center gap-4">
          <Link
            href="/"
            aria-label={t.landing.backToHome}
            title={t.landing.backToHome}
            className="flex items-center gap-2.5 rounded-lg py-1 pr-1 transition-opacity duration-150 hover:opacity-85"
          >
            <span className="logo-mark-glow inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden>
                <path
                  d="M6 6H18M6 12H14M6 18H11"
                  stroke="currentColor"
                  strokeWidth="2"
                  strokeLinecap="round"
                />
                <circle cx="17.5" cy="17.5" r="2.25" fill="currentColor" fillOpacity="0.92" />
              </svg>
            </span>
            <h1 className="truncate text-[15px] font-semibold tracking-[-0.02em] text-[var(--ink)]">
              KZ FinDoc
            </h1>
          </Link>

          {/* Inline compact telemetry pills */}
          <div className="hidden items-center gap-2 border-l border-[var(--border)] pl-4 md:flex">
            <span className="rounded-md border border-[var(--border)] bg-[var(--bg-subtle)] px-2 py-0.5 font-mono text-[12.5px] text-[var(--ink-secondary)] tabular-nums">
              {metrics ? t.topBar.docsCount(metrics.total_documents) : "—"}
            </span>
            {actionableCount > 0 ? (
              <span className="rounded-md border border-[var(--warn-border)] bg-[var(--warn-bg)] px-2 py-0.5 font-mono text-[12.5px] font-medium text-[var(--warn-ink)] tabular-nums">
                {t.topBar.needAttention(actionableCount)}
              </span>
            ) : metrics && metrics.total_documents > 0 ? (
              <span className="rounded-md border border-[var(--ok-border)] bg-[var(--ok-bg)] px-2 py-0.5 font-mono text-[12.5px] text-[var(--ok-ink)] tabular-nums">
                {t.topBar.allClear}
              </span>
            ) : null}
            {metrics?.avg_llm_latency_ms ? (
              <span className="font-mono text-[12.5px] text-[var(--ink-muted)] tabular-nums">
                {t.topBar.avgLatency((metrics.avg_llm_latency_ms / 1000).toFixed(1))}
              </span>
            ) : null}
          </div>
        </div>

        <div className="flex shrink-0 items-center gap-2">
          {/* Language Switcher: KK | RU | EN */}
          <div
            role="group"
            aria-label={t.topBar.languageGroupLabel}
            className="inline-flex h-8 overflow-hidden rounded-md border border-[var(--border)] bg-[var(--bg)]"
          >
            {LOCALE_OPTIONS.map((opt) => {
              const active = locale === opt.id;
              return (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => changeLocale(opt.id)}
                  aria-label={opt.label}
                  aria-pressed={active}
                  title={opt.label}
                  className={`px-2 font-mono text-[12.5px] font-medium transition-colors duration-150 ${
                    active
                      ? "bg-[var(--accent-wash)] text-[var(--accent-ink)]"
                      : "text-[var(--ink-secondary)] hover:bg-[var(--bg-subtle)] hover:text-[var(--ink)]"
                  }`}
                >
                  {opt.short}
                </button>
              );
            })}
          </div>

          {/* PII Shield Popover */}
          <div className="relative">
            <button
              type="button"
              onClick={() => setShieldOpen((prev) => !prev)}
              aria-expanded={shieldOpen}
              className="inline-flex h-8 items-center gap-1.5 rounded-md border border-[var(--border)] bg-[var(--bg)] px-2.5 text-[13.5px] font-medium text-[var(--ink-secondary)] transition-colors duration-150 hover:bg-[var(--bg-subtle)] hover:text-[var(--ink)]"
            >
              <ShieldCheck className="h-3.5 w-3.5" strokeWidth={1.75} />
              <span className="hidden lg:inline">{t.topBar.piiShield}</span>
            </button>
            {shieldOpen && (
              <div
                role="dialog"
                aria-label={t.topBar.privacyDialogLabel}
                className="fixed right-4 top-[60px] z-30 w-80 max-w-[calc(100vw-2rem)] rounded-md border border-[var(--border-strong)] bg-[var(--bg)] p-4 text-[13.5px] text-[var(--ink-secondary)] shadow-[0_8px_24px_rgba(9,9,11,0.14)] sm:right-6"
              >
                <div className="flex items-start justify-between gap-2">
                  <p className="font-semibold text-[var(--ink)]">{t.topBar.privacyTitle}</p>
                  <button
                    type="button"
                    onClick={() => setShieldOpen(false)}
                    aria-label={t.topBar.closePrivacy}
                    className="rounded p-0.5 text-[var(--ink-muted)] hover:text-[var(--ink)]"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
                <p className="mt-1.5 leading-relaxed">{t.topBar.privacyBody}</p>
              </div>
            )}
          </div>

          <button
            type="button"
            onClick={toggleTheme}
            aria-label={theme === "dark" ? t.topBar.switchToLight : t.topBar.switchToDark}
            className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-[var(--border)] bg-[var(--bg)] text-[var(--ink-secondary)] transition-colors duration-150 hover:bg-[var(--bg-subtle)] hover:text-[var(--ink)]"
          >
            {theme === "dark" ? (
              <Sun className="h-3.5 w-3.5" strokeWidth={1.75} />
            ) : (
              <Moon className="h-3.5 w-3.5" strokeWidth={1.75} />
            )}
          </button>

          <input
            ref={fileInputRef}
            type="file"
            accept="application/pdf"
            className="hidden"
            onChange={(e) => void handleUpload(e.target.files?.[0] ?? null)}
          />
          {!loading && docs.length === 0 ? null : (
            <>
              <div className="relative">
                <button
                  type="button"
                  onClick={() => setExportOpen((prev) => !prev)}
                  aria-expanded={exportOpen}
                  aria-haspopup="menu"
                  className="inline-flex h-8 items-center gap-1.5 rounded-md border border-[var(--border)] bg-[var(--bg)] px-2.5 text-[13.5px] font-medium text-[var(--ink-secondary)] transition-colors duration-150 hover:bg-[var(--bg-subtle)] hover:text-[var(--ink)]"
                >
                  <Download className="h-3.5 w-3.5" strokeWidth={1.85} />
                  <span className="hidden sm:inline">{t.topBar.exportBtn}</span>
                </button>
                {exportOpen && (
                  <div
                    role="menu"
                    aria-label={t.topBar.exportMenuLabel}
                    className="fixed right-4 top-[60px] z-30 w-64 max-w-[calc(100vw-2rem)] rounded-lg border border-[var(--border-strong)] bg-[var(--bg)] p-1.5 text-[13.5px] text-[var(--ink)] shadow-[0_8px_24px_rgba(9,9,11,0.16)] sm:right-6"
                  >
                    <a
                      role="menuitem"
                      href={getExportUrl("xlsx", "all")}
                      download
                      onClick={() => setExportOpen(false)}
                      className="flex items-center gap-2 rounded-md px-3 py-2 transition-colors hover:bg-[var(--accent-wash)] hover:text-[var(--accent-ink)]"
                    >
                      <Download className="h-3.5 w-3.5 shrink-0 opacity-75" strokeWidth={1.85} />
                      <span>{t.topBar.exportXlsxAll}</span>
                    </a>
                    <a
                      role="menuitem"
                      href={getExportUrl("xlsx", "approved")}
                      download
                      onClick={() => setExportOpen(false)}
                      className="flex items-center gap-2 rounded-md px-3 py-2 transition-colors hover:bg-[var(--accent-wash)] hover:text-[var(--accent-ink)]"
                    >
                      <Download className="h-3.5 w-3.5 shrink-0 opacity-75" strokeWidth={1.85} />
                      <span>{t.topBar.exportXlsxApproved}</span>
                    </a>
                    <a
                      role="menuitem"
                      href={getExportUrl("csv", "all")}
                      download
                      onClick={() => setExportOpen(false)}
                      className="flex items-center gap-2 rounded-md px-3 py-2 transition-colors hover:bg-[var(--accent-wash)] hover:text-[var(--accent-ink)]"
                    >
                      <Download className="h-3.5 w-3.5 shrink-0 opacity-75" strokeWidth={1.85} />
                      <span>{t.topBar.exportCsvAll}</span>
                    </a>
                  </div>
                )}
              </div>
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                disabled={busy}
                className="btn-primary-glow inline-flex h-8 items-center gap-1.5 whitespace-nowrap rounded-lg px-2.5 text-[13.5px] font-semibold disabled:cursor-not-allowed disabled:opacity-55 sm:px-3.5"
              >
                <FileUp className="h-3.5 w-3.5" strokeWidth={2} />
                <span>{busy ? t.topBar.processing : t.topBar.uploadPdf}</span>
              </button>
            </>
          )}

          <button
            type="button"
            onClick={() => void refresh()}
            aria-label={t.topBar.refreshLabel}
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
          className={`flex items-center justify-between gap-3 border-b px-4 py-2 text-[13.5px] font-medium sm:px-6 ${
            banner.kind === "ok"
              ? "border-[var(--ok-border)] bg-[var(--ok-bg)] text-[var(--ok-ink)]"
              : "border-[var(--danger-border)] bg-[var(--danger-bg)] text-[var(--danger-ink)]"
          }`}
        >
          <span>{banner.text}</span>
          <button
            type="button"
            onClick={() => setBanner(null)}
            aria-label={t.register.dismissMessage}
            className="rounded p-0.5 opacity-75 hover:opacity-100"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      {/* Split Workbench */}
      <main
        onDragOver={(e) => {
          e.preventDefault();
          setIsDragging(true);
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={handleDrop}
        className={`grid flex-1 grid-cols-1 lg:grid-cols-[300px_1fr] ${
          isDragging ? "ring-2 ring-inset ring-[var(--accent)]" : ""
        }`}
      >
        {/* Left Register */}
        <aside
          className="flex flex-col border-b border-[var(--border)] bg-[var(--bg-subtle)]/60 lg:min-h-[calc(100vh-64px)] lg:border-b-0 lg:border-r"
          aria-label={t.register.ariaLabel}
        >
          {!loading && docs.length === 0 ? (
            <>
              <div className="border-b border-[var(--border)] px-4 py-3.5 text-[14px] font-semibold text-[var(--ink)]">
                {t.register.sidebarHeading(0)}
              </div>
              <div className="flex flex-1 flex-col items-center justify-center px-6 py-12 text-center">
                <Inbox
                  className="h-8 w-8 text-[var(--ink-muted)]/70"
                  strokeWidth={1.6}
                  aria-hidden
                />
                <p className="mt-3 text-[14px] leading-relaxed text-[var(--ink-muted)]">
                  {t.register.sidebarEmptyHint}
                </p>
              </div>
            </>
          ) : (
            <>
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
                    placeholder={t.register.searchPlaceholder}
                    aria-label={t.register.searchAria}
                    className="w-full rounded-md border border-[var(--border-strong)] bg-[var(--bg)] py-1.5 pl-8 pr-8 text-base text-[var(--ink)] placeholder:text-[var(--ink-muted)] focus:border-[var(--accent)] focus:outline-none sm:text-[14.5px]"
                  />
                  <kbd className="pointer-events-none absolute right-2 top-1/2 hidden -translate-y-1/2 sm:inline-flex">
                    /
                  </kbd>
                </div>

                <div className="grid grid-cols-2 gap-1.5">
                  <select
                    value={statusFilter}
                    onChange={(e) => setStatusFilter(e.target.value)}
                    aria-label={t.register.filterStatusAria}
                    className="w-full rounded-md border border-[var(--border-strong)] bg-[var(--bg)] px-2 py-1 text-[13.5px] text-[var(--ink-secondary)] focus:border-[var(--accent)] focus:outline-none"
                  >
                    <option value="">{t.register.allStatus}</option>
                    <option value="failed">{t.register.statusFailed}</option>
                    <option value="quarantined">{t.register.statusQuarantined}</option>
                    <option value="processing">{t.register.statusProcessing}</option>
                    <option value="processed">{t.register.statusProcessed}</option>
                    <option value="scanned_needs_ocr">{t.register.statusNeedsOcr}</option>
                  </select>
                  <select
                    value={typeFilter}
                    onChange={(e) => setTypeFilter(e.target.value)}
                    aria-label={t.register.filterTypeAria}
                    className="w-full rounded-md border border-[var(--border-strong)] bg-[var(--bg)] px-2 py-1 text-[13.5px] text-[var(--ink-secondary)] focus:border-[var(--accent)] focus:outline-none"
                  >
                    <option value="">{t.register.allTypes}</option>
                    <option value="invoice">{t.register.typeInvoice}</option>
                    <option value="contract">{t.register.typeContract}</option>
                    <option value="act">{t.register.typeAct}</option>
                  </select>
                </div>
                <select
                  value={sortMode}
                  onChange={(e) => setSortMode(e.target.value as SortMode)}
                  aria-label={t.register.sortAria}
                  className="w-full rounded-md border border-[var(--border-strong)] bg-[var(--bg)] px-2 py-1 text-[13.5px] text-[var(--ink-secondary)] focus:border-[var(--accent)] focus:outline-none"
                >
                  <option value="action">{t.register.actionFirst}</option>
                  <option value="newest">{t.register.newest}</option>
                </select>
              </div>

              <div className="max-h-[34vh] flex-1 overflow-y-auto lg:max-h-none">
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
                  <div className="p-4 text-[14.5px] text-[var(--ink-secondary)]">
                    <p className="font-semibold text-[var(--ink)]">
                      {t.register.noMatchTitle}
                    </p>
                    <p className="mt-1 text-[13.5px] leading-relaxed text-[var(--ink-muted)]">
                      {t.register.noMatchHint}
                    </p>
                  </div>
                ) : (
                  <ul className="divide-y divide-[var(--border)]">
                    {displayedDocs.map((item) => {
                      const active = selectedId === item.document_id;
                      const needsBadge = item.status !== "processed";
                      const hasUnreviewedDiscrepancy =
                        item.status === "processed" &&
                        item.is_valid === false &&
                        !item.human_review_decision;
                      const reviewBadgeStatus =
                        item.status === "processed" &&
                        !item.human_review_decision &&
                        !hasUnreviewedDiscrepancy &&
                        (item.review_status === "needs_review" ||
                          item.review_status === "ambiguous" ||
                          item.review_status === "rejected")
                          ? item.review_status
                          : null;
                      const docTypeDisplay = item.document_type
                        ? (t.badges.labels[item.document_type] ?? item.document_type)
                        : null;
                      return (
                        <li key={item.document_id}>
                          <button
                            type="button"
                            onClick={() => void handleSelect(item.document_id)}
                            aria-current={active ? "true" : undefined}
                            className={`block w-full border-l-[3px] px-3.5 py-3 text-left transition-colors duration-150 ${
                              active
                                ? "border-l-[var(--accent)] bg-[var(--accent-wash)]"
                                : "border-l-transparent hover:bg-[var(--bg-hover)]"
                            }`}
                          >
                            <div className="flex items-baseline justify-between gap-2">
                              <span className="truncate text-[14.5px] font-medium text-[var(--ink)]">
                                {item.filename}
                              </span>
                              <span className="shrink-0 font-mono text-[12.5px] font-medium text-[var(--ink)] tabular-nums">
                                {formatCompactMoney(item.total_amount, item.currency)}
                              </span>
                            </div>
                            <div className="mt-0.5 flex items-center justify-between gap-2 text-[13.5px] text-[var(--ink-secondary)]">
                              <span className="truncate">
                                {item.supplier_name || docTypeDisplay || t.register.unclassified}
                              </span>
                              {item.invoice_date ? (
                                <span className="shrink-0 font-mono text-[12.5px] text-[var(--ink-muted)] tabular-nums">
                                  {item.invoice_date}
                                </span>
                              ) : null}
                            </div>
                            {(needsBadge ||
                              hasUnreviewedDiscrepancy ||
                              reviewBadgeStatus ||
                              item.human_review_decision) && (
                              <div className="mt-2 flex flex-wrap items-center gap-1.5">
                                {needsBadge ? <StatusBadge value={item.status} locale={locale} /> : null}
                                {hasUnreviewedDiscrepancy ? (
                                  <StatusBadge value="discrepancy" locale={locale} />
                                ) : null}
                                {reviewBadgeStatus ? (
                                  <StatusBadge value={reviewBadgeStatus} locale={locale} />
                                ) : null}
                                {item.human_review_decision ? (
                                  <StatusBadge
                                    value={item.human_review_decision}
                                    prefix={t.badges.auditPrefix}
                                    locale={locale}
                                  />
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
            </>
          )}
        </aside>

        {/* Right Document Dossier */}
        <section
          ref={dossierRef}
          className="min-w-0 scroll-mt-4 bg-[var(--bg)]"
          aria-label={t.emptyState.dossierAria}
        >
          {selectedDoc ? (
            <DocumentInspector
              key={selectedDoc.document_id}
              doc={selectedDoc}
              activeTab={activeTab}
              onTabChange={handleTabChange}
              onUpdated={(updated) => {
                setSelectedDoc(updated);
                void refresh(updated.document_id);
              }}
              onDeleted={(deletedId, filename) => {
                if (selectedIdRef.current === deletedId) {
                  selectIdState(null);
                  setSelectedDoc(null);
                  syncUrl(null, activeTab);
                }
                setBanner({ kind: "ok", text: t.banners.deletedFile(filename) });
                void refresh();
              }}
              onRequestUpload={() => fileInputRef.current?.click()}
              retryBusy={busy}
              locale={locale}
            />
          ) : (
            <div className="relative flex h-full min-h-[calc(100vh-120px)] items-center justify-center px-6 py-12">
              <div
                className="pointer-events-none absolute h-72 w-72 rounded-full bg-[var(--accent)]/12 blur-3xl"
                aria-hidden
              />
              <div
                className={`relative w-full max-w-lg rounded-3xl border border-dashed p-10 text-center backdrop-blur-md transition-colors ${
                  isDragging
                    ? "border-[var(--accent)] bg-[var(--accent-wash)]"
                    : "border-[var(--border-strong)] bg-[var(--glass-bg)] hover:border-[var(--accent-border)]"
                }`}
              >
                <span className="mx-auto inline-flex h-14 w-14 items-center justify-center rounded-2xl border border-[var(--accent-border)] bg-[var(--accent-wash)] text-[var(--accent)]">
                  <FileUp className="h-6 w-6" strokeWidth={1.9} />
                </span>
                <h2 className="mt-5 text-[22px] font-bold tracking-[-0.025em] text-[var(--ink)] sm:text-[24px]">
                  {t.emptyState.title}
                </h2>
                <p className="mx-auto mt-2 max-w-[40ch] text-[15px] leading-relaxed text-[var(--ink-secondary)]">
                  {t.emptyState.subtitle}
                </p>
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  disabled={busy}
                  className="btn-primary-glow mt-7 inline-flex h-11 items-center gap-2 rounded-full px-7 text-[15px] font-semibold disabled:cursor-not-allowed disabled:opacity-55"
                >
                  <span>{busy ? t.topBar.processing : t.emptyState.choosePdf}</span>
                </button>
              </div>
            </div>
          )}
        </section>
      </main>
    </div>
  );
}

export default WorkbenchClient;
