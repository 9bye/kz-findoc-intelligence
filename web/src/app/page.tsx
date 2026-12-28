"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowRight, ArrowUpRight, Check, Moon, Sun } from "lucide-react";
import {
  getHealth,
  getMetricsSummary,
  listDocuments,
  type DocumentSummary,
  type HealthResponse,
  type MetricsSummary,
} from "@/lib/api";
import { StatusBadge } from "@/components/Badge";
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

const REPO_URL = "https://github.com/9bye/kz-findoc-intelligence";

function formatCompactMoney(amount: string | null, currency: string | null): string {
  if (!amount) return "—";
  const num = Number(String(amount).replace(/\s+/g, "").replace(",", "."));
  if (!Number.isFinite(num)) return currency ? `${amount} ${currency}` : amount;
  const formatted = num
    .toLocaleString("en-US", { maximumFractionDigits: 2 })
    .replace(/,/g, "\u00a0");
  return currency ? `${formatted} ${currency}` : formatted;
}

function isAbortError(err: unknown): boolean {
  return (
    (err instanceof DOMException && err.name === "AbortError") ||
    (err instanceof Error && err.name === "AbortError")
  );
}

export default function LandingPage() {
  const [locale, setLocale] = useState<Locale>(DEFAULT_LOCALE);
  const [theme, setTheme] = useState<"light" | "dark">("light");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [metrics, setMetrics] = useState<MetricsSummary | null>(null);
  const [recentDocs, setRecentDocs] = useState<DocumentSummary[]>([]);
  const [loading, setLoading] = useState(true);

  const t = MESSAGES[locale];
  const l = t.landing;

  useEffect(() => {
    // Preserve legacy deep links like "/?doc=<id>&tab=<tab>".
    if (typeof window !== "undefined") {
      const params = new URLSearchParams(window.location.search);
      if (params.get("doc")) {
        window.location.replace(`/workspace${window.location.search}`);
        return;
      }
    }

    const currentTheme = document.documentElement.dataset.theme;
    setTheme(currentTheme === "dark" ? "dark" : "light");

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

    const controller = new AbortController();
    Promise.all([
      getHealth(controller.signal),
      getMetricsSummary(controller.signal),
      listDocuments({ limit: 5 }, controller.signal),
    ])
      .then(([h, m, list]) => {
        if (controller.signal.aborted) return;
        setHealth(h);
        setMetrics(m);
        setRecentDocs(list.items);
      })
      .catch((err) => {
        if (isAbortError(err)) return;
        // Landing page remains fully usable even if backend cold-starts or is offline.
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });

    return () => controller.abort();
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

  return (
    <div className="min-h-screen bg-[var(--bg)] text-[var(--ink)]">
      {/* Top Bar */}
      <header className="sticky top-0 z-20 border-b border-[var(--border)] bg-[var(--bg)]/95 backdrop-blur-sm">
        <div className="mx-auto flex h-14 max-w-6xl items-center justify-between gap-4 px-5 sm:px-8">
          <div className="flex items-center gap-6">
            <Link
              href="/"
              className="flex items-center gap-2.5 transition-opacity duration-150 hover:opacity-80"
            >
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
              <span className="text-[15px] font-semibold tracking-[-0.02em] text-[var(--ink)]">
                KZ FinDoc
              </span>
            </Link>

            <nav className="hidden items-center gap-5 text-[13px] text-[var(--ink-secondary)] md:flex">
              <a href="#pipeline" className="transition-colors hover:text-[var(--ink)]">
                {l.navPipeline}
              </a>
              <a href="#compliance" className="transition-colors hover:text-[var(--ink)]">
                {l.navCompliance}
              </a>
            </nav>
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
                    className={`px-2 font-mono text-[11px] font-medium transition-colors duration-150 ${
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

            <Link
              href="/workspace"
              className="hidden h-8 items-center gap-1.5 rounded-md bg-[var(--accent)] px-3 text-[12px] font-medium text-white transition-colors duration-150 hover:bg-[var(--accent-hover)] sm:inline-flex"
            >
              <span>{l.openWorkspace}</span>
              <ArrowRight className="h-3.5 w-3.5" strokeWidth={1.75} />
            </Link>
          </div>
        </div>
      </header>

      <main>
        {/* Asymmetric Hero + Live Processed Files Ledger */}
        <section className="border-b border-[var(--border)]">
          <div className="mx-auto grid max-w-6xl grid-cols-1 gap-10 px-5 py-14 sm:px-8 lg:grid-cols-12 lg:items-center lg:gap-12 lg:py-20">
            {/* Editorial Copy */}
            <div className="lg:col-span-7">
              <div className="inline-flex items-center gap-2 rounded-full border border-[var(--border)] bg-[var(--bg-subtle)] px-3 py-1 font-mono text-[11px] text-[var(--ink-secondary)]">
                <span className="h-1.5 w-1.5 rounded-full bg-[var(--accent)]" aria-hidden />
                <span>{health ? l.statusOnline(health.model) : l.statusOffline}</span>
              </div>

              <h1 className="mt-5 text-[34px] font-semibold leading-[1.08] tracking-[-0.035em] text-[var(--ink)] sm:text-[46px]">
                {l.heroTitle}
              </h1>

              <p className="mt-4 max-w-[54ch] text-[15px] leading-relaxed text-[var(--ink-secondary)] sm:text-[16px]">
                {l.heroLead}
              </p>

              <div className="mt-8 flex flex-wrap items-center gap-3">
                <Link
                  href="/workspace"
                  className="inline-flex h-11 items-center gap-2 rounded-md bg-[var(--accent)] px-5 text-[14px] font-medium text-white transition-colors duration-150 hover:bg-[var(--accent-hover)]"
                >
                  <span>{l.primaryCta}</span>
                  <ArrowRight className="h-4 w-4" strokeWidth={1.75} />
                </Link>

                <a
                  href={REPO_URL}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex h-11 items-center gap-1.5 rounded-md border border-[var(--border-strong)] bg-[var(--bg)] px-4 text-[14px] font-medium text-[var(--ink)] transition-colors duration-150 hover:bg-[var(--bg-subtle)]"
                >
                  <span>{l.secondaryCta}</span>
                  <ArrowUpRight className="h-4 w-4 text-[var(--ink-muted)]" strokeWidth={1.75} />
                </a>
              </div>
            </div>

            {/* Live Processed Files Preview Card */}
            <aside
              aria-label={l.ledgerTitle}
              className="overflow-hidden rounded-lg border border-[var(--border-strong)] bg-[var(--bg)] lg:col-span-5"
            >
              <div className="flex items-center justify-between border-b border-[var(--border)] bg-[var(--bg-subtle)] px-4 py-3">
                <div className="min-w-0">
                  <p className="truncate text-[13px] font-semibold text-[var(--ink)]">
                    {l.ledgerTitle}
                  </p>
                  <p className="font-mono text-[11px] text-[var(--ink-muted)]">{l.ledgerLive}</p>
                </div>
                <Link
                  href="/workspace"
                  className="inline-flex shrink-0 items-center gap-1 text-[12px] font-medium text-[var(--accent-ink)] hover:underline"
                >
                  <span>{l.viewAll}</span>
                  <ArrowRight className="h-3.5 w-3.5" strokeWidth={1.75} />
                </Link>
              </div>

              {loading ? (
                <div className="divide-y divide-[var(--border)]">
                  {[0, 1, 2].map((i) => (
                    <div key={i} className="space-y-2 px-4 py-3.5">
                      <div className="h-3.5 w-2/3 animate-pulse rounded bg-[var(--border)]" />
                      <div className="h-3 w-1/2 animate-pulse rounded bg-[var(--border)]" />
                    </div>
                  ))}
                </div>
              ) : recentDocs.length === 0 ? (
                <div className="px-4 py-8 text-center">
                  <p className="text-[13px] text-[var(--ink-secondary)]">{l.emptyLedger}</p>
                  <Link
                    href="/workspace"
                    className="mt-4 inline-flex h-9 items-center gap-1.5 rounded-md bg-[var(--accent)] px-4 text-[12px] font-medium text-white transition-colors hover:bg-[var(--accent-hover)]"
                  >
                    <span>{l.openPanelCta}</span>
                    <ArrowRight className="h-3.5 w-3.5" strokeWidth={1.75} />
                  </Link>
                </div>
              ) : (
                <ul className="divide-y divide-[var(--border)]">
                  {recentDocs.map((doc) => {
                    const hasDiscrepancy =
                      doc.status === "processed" &&
                      doc.is_valid === false &&
                      !doc.human_review_decision;
                    const badgeValue =
                      doc.status !== "processed"
                        ? doc.status
                        : hasDiscrepancy
                          ? "discrepancy"
                          : "processed";
                    const typeDisplay = doc.document_type
                      ? (t.badges.labels[doc.document_type] ?? doc.document_type)
                      : t.register.unclassified;
                    return (
                      <li key={doc.document_id}>
                        <Link
                          href={`/workspace?doc=${encodeURIComponent(doc.document_id)}`}
                          className="block px-4 py-3 transition-colors duration-150 hover:bg-[var(--bg-subtle)]"
                        >
                          <div className="flex items-baseline justify-between gap-3">
                            <span className="truncate text-[13px] font-medium text-[var(--ink)]">
                              {doc.filename}
                            </span>
                            <span className="shrink-0 font-mono text-[11px] font-medium text-[var(--ink)] tabular-nums">
                              {formatCompactMoney(doc.total_amount, doc.currency)}
                            </span>
                          </div>
                          <div className="mt-1 flex items-center justify-between gap-3">
                            <span className="truncate text-[12px] text-[var(--ink-secondary)]">
                              {doc.supplier_name || typeDisplay}
                            </span>
                            <StatusBadge value={badgeValue} locale={locale} />
                          </div>
                        </Link>
                      </li>
                    );
                  })}
                </ul>
              )}

              <div className="grid grid-cols-3 divide-x divide-[var(--border)] border-t border-[var(--border)] bg-[var(--bg-subtle)]">
                <div className="px-3 py-2.5">
                  <div className="text-[11px] text-[var(--ink-muted)]">{l.statDocs}</div>
                  <div className="mt-0.5 font-mono text-[13px] font-semibold text-[var(--ink)] tabular-nums">
                    {metrics ? metrics.total_documents : "—"}
                  </div>
                </div>
                <div className="px-3 py-2.5">
                  <div className="text-[11px] text-[var(--ink-muted)]">{l.statAvgTime}</div>
                  <div className="mt-0.5 font-mono text-[13px] font-semibold text-[var(--ink)] tabular-nums">
                    {metrics?.avg_llm_latency_ms
                      ? `${(metrics.avg_llm_latency_ms / 1000).toFixed(1)}s`
                      : "—"}
                  </div>
                </div>
                <div className="px-3 py-2.5">
                  <div className="text-[11px] text-[var(--ink-muted)]">{l.statModel}</div>
                  <div
                    className="mt-0.5 truncate font-mono text-[12px] font-medium text-[var(--ink)]"
                    title={health?.model ?? ""}
                  >
                    {health?.model ? health.model.replace(/^gemini-/, "") : "—"}
                  </div>
                </div>
              </div>
            </aside>
          </div>
        </section>

        {/* 5-Stage Pipeline Ledger */}
        <section id="pipeline" className="border-b border-[var(--border)] bg-[var(--bg-subtle)]">
          <div className="mx-auto max-w-6xl px-5 py-14 sm:px-8 lg:py-16">
            <div className="max-w-2xl">
              <h2 className="text-[24px] font-semibold tracking-[-0.025em] text-[var(--ink)] sm:text-[28px]">
                {l.pipelineHeading}
              </h2>
              <p className="mt-2 text-[14px] leading-relaxed text-[var(--ink-secondary)]">
                {l.pipelineSubheading}
              </p>
            </div>

            <ol className="mt-8 grid grid-cols-1 divide-y divide-[var(--border)] border-y border-[var(--border)] bg-[var(--bg)] sm:grid-cols-2 sm:divide-y-0 lg:grid-cols-5 lg:divide-x">
              {l.pipelineStages.map((stage) => (
                <li key={stage.num} className="p-5">
                  <div className="font-mono text-[12px] font-medium text-[var(--accent-ink)] tabular-nums">
                    {stage.num}
                  </div>
                  <h3 className="mt-2 text-[14px] font-semibold text-[var(--ink)]">
                    {stage.title}
                  </h3>
                  <p className="mt-1.5 text-[13px] leading-relaxed text-[var(--ink-secondary)]">
                    {stage.desc}
                  </p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        {/* Split Compliance Rules & Measured Benchmarks */}
        <section id="compliance" className="border-b border-[var(--border)]">
          <div className="mx-auto grid max-w-6xl grid-cols-1 gap-12 px-5 py-14 sm:px-8 lg:grid-cols-12 lg:py-16">
            <div className="lg:col-span-7">
              <h2 className="text-[24px] font-semibold tracking-[-0.025em] text-[var(--ink)] sm:text-[28px]">
                {l.complianceHeading}
              </h2>
              <ul className="mt-6 divide-y divide-[var(--border)] border-y border-[var(--border)]">
                {l.complianceChecks.map((check) => (
                  <li key={check.title} className="flex items-start gap-3 py-4">
                    <span
                      className="mt-0.5 inline-flex h-5 w-5 shrink-0 items-center justify-center rounded border border-[var(--border-strong)] bg-[var(--bg-subtle)] text-[var(--accent-ink)]"
                      aria-hidden
                    >
                      <Check className="h-3.5 w-3.5" strokeWidth={2} />
                    </span>
                    <div>
                      <h3 className="text-[14px] font-semibold text-[var(--ink)]">{check.title}</h3>
                      <p className="mt-0.5 text-[13px] leading-relaxed text-[var(--ink-secondary)]">
                        {check.desc}
                      </p>
                    </div>
                  </li>
                ))}
              </ul>
            </div>

            <div className="lg:col-span-5">
              <h2 className="text-[24px] font-semibold tracking-[-0.025em] text-[var(--ink)] sm:text-[28px]">
                {l.benchmarksHeading}
              </h2>
              <p className="mt-2 text-[13px] leading-relaxed text-[var(--ink-secondary)]">
                {l.benchmarksSubheading}
              </p>

              <dl className="mt-6 grid grid-cols-1 divide-y divide-[var(--border)] border-y border-[var(--border)] sm:grid-cols-2 sm:divide-y-0">
                {l.benchmarks.map((item, idx) => (
                  <div
                    key={item.label}
                    className={`py-4 sm:px-4 ${idx % 2 === 0 ? "sm:pl-0 sm:border-r sm:border-[var(--border)]" : "sm:pr-0"} ${idx < 2 ? "sm:border-b sm:border-[var(--border)]" : ""}`}
                  >
                    <dd className="font-mono text-[26px] font-semibold tracking-[-0.03em] text-[var(--ink)] tabular-nums">
                      {item.value}
                    </dd>
                    <dt className="mt-1 text-[13px] font-medium text-[var(--ink)]">{item.label}</dt>
                    <p className="mt-0.5 text-[12px] text-[var(--ink-muted)]">{item.context}</p>
                  </div>
                ))}
              </dl>
            </div>
          </div>
        </section>

        {/* Closing Call to Action */}
        <section className="bg-[var(--bg-subtle)]">
          <div className="mx-auto flex max-w-6xl flex-col items-start justify-between gap-6 px-5 py-12 sm:px-8 md:flex-row md:items-center">
            <div className="max-w-xl">
              <h2 className="text-[22px] font-semibold tracking-[-0.025em] text-[var(--ink)]">
                {l.closingTitle}
              </h2>
              <p className="mt-1.5 text-[14px] leading-relaxed text-[var(--ink-secondary)]">
                {l.closingSubtitle}
              </p>
            </div>
            <Link
              href="/workspace"
              className="inline-flex h-11 shrink-0 items-center gap-2 rounded-md bg-[var(--accent)] px-5 text-[14px] font-medium text-white transition-colors duration-150 hover:bg-[var(--accent-hover)]"
            >
              <span>{l.closingCta}</span>
              <ArrowRight className="h-4 w-4" strokeWidth={1.75} />
            </Link>
          </div>
        </section>
      </main>

      <footer className="border-t border-[var(--border)] bg-[var(--bg)]">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-5 py-5 text-[12px] text-[var(--ink-muted)] sm:px-8">
          <span className="font-mono text-[11px]">{l.footerNote}</span>
          <a
            href={REPO_URL}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 text-[var(--ink-secondary)] hover:text-[var(--ink)]"
          >
            <span>github.com/9bye/kz-findoc-intelligence</span>
            <ArrowUpRight className="h-3.5 w-3.5" strokeWidth={1.75} />
          </a>
        </div>
      </footer>
    </div>
  );
}
