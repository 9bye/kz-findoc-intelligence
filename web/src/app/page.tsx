"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  ArrowRight,
  ArrowUpRight,
  Check,
  FileSearch,
  Lock,
  Moon,
  Sun,
} from "lucide-react";
import {
  getHealth,
  getMetricsSummary,
  listDocuments,
  type DocumentSummary,
  type HealthResponse,
  type MetricsSummary,
} from "@/lib/api";
import { StatusBadge } from "@/components/Badge";
import { FaqAccordion } from "@/components/FaqAccordion";
import { InteractiveXRayCard } from "@/components/InteractiveXRayCard";
import { TelegramIcon } from "@/components/TelegramIcon";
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
const TELEGRAM_URL = "https://t.me/rauanyan";

const PII_SAMPLES = [
  { label: "BIN/IIN", raw: "060360200367", masked: "[KZ_BIN_IIN_1]" },
  { label: "IBAN", raw: "KZ06NURK830921351388", masked: "[KZ_IBAN_1]" },
  { label: "Phone", raw: "+7 701 555 01 92", masked: "[KZ_PHONE_1]" },
];

const VAT_CHIPS = [
  { rate: "16%", highlight: true },
  { rate: "10%", highlight: false },
  { rate: "5%", highlight: false },
  { rate: "12%", highlight: false },
  { rate: "0%", highlight: false },
];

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
      {/* Clean Solid Header */}
      <header className="sticky top-0 z-30 border-b border-[var(--border)] bg-[var(--bg)]/95 backdrop-blur-sm">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-4 px-5 sm:px-8">
          <div className="flex items-center gap-8">
            <Link
              href="/"
              className="flex items-center gap-2.5 transition-opacity duration-150 hover:opacity-80"
            >
              <span className="logo-mark-glow inline-flex h-7 w-7 items-center justify-center rounded-md">
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden>
                  <path
                    d="M6 6H18M6 12H14M6 18H11"
                    stroke="currentColor"
                    strokeWidth="2.2"
                    strokeLinecap="round"
                  />
                  <circle cx="17.5" cy="17.5" r="2.2" fill="currentColor" />
                </svg>
              </span>
              <span className="text-[15px] font-semibold tracking-[-0.02em] text-[var(--ink)]">
                KZ FinDoc
              </span>
            </Link>

            <nav className="hidden items-center gap-6 text-[13px] font-medium text-[var(--ink-secondary)] md:flex">
              <a href="#how-it-works" className="transition-colors hover:text-[var(--ink)]">
                {l.navHowItWorks}
              </a>
              <a href="#recent" className="transition-colors hover:text-[var(--ink)]">
                {l.navRecent}
              </a>
              <a href="#compliance" className="transition-colors hover:text-[var(--ink)]">
                {l.navCompliance}
              </a>
              <a href="#faq" className="transition-colors hover:text-[var(--ink)]">
                {l.navFaq}
              </a>
            </nav>
          </div>

          <div className="flex shrink-0 items-center gap-2">
            {/* Language Switcher: KK | RU | EN */}
            <div
              role="group"
              aria-label={t.topBar.languageGroupLabel}
              className="inline-flex h-8 overflow-hidden rounded-md border border-[var(--border)] bg-[var(--bg-band)]"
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
                        : "text-[var(--ink-muted)] hover:text-[var(--ink)]"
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
              className="inline-flex h-8 w-8 items-center justify-center rounded-md border border-[var(--border)] bg-[var(--bg)] text-[var(--ink-secondary)] transition-colors duration-150 hover:border-[var(--border-strong)] hover:text-[var(--ink)]"
            >
              {theme === "dark" ? (
                <Sun className="h-4 w-4" strokeWidth={1.75} />
              ) : (
                <Moon className="h-4 w-4" strokeWidth={1.75} />
              )}
            </button>

            <a
              href={TELEGRAM_URL}
              target="_blank"
              rel="noreferrer"
              aria-label={l.contactTelegramAria}
              title="@rauanyan"
              className="inline-flex h-8 items-center gap-1.5 rounded-md border border-[var(--border)] bg-[var(--bg)] px-2.5 text-[12px] font-medium text-[var(--ink-secondary)] transition-colors duration-150 hover:border-[var(--border-strong)] hover:text-[var(--ink)]"
            >
              <TelegramIcon className="h-4 w-4 shrink-0" />
              <span className="hidden lg:inline">{l.contactTelegramShort}</span>
            </a>

            <Link
              href="/workspace"
              className="btn-primary-glow hidden h-8 items-center gap-1.5 rounded-md px-3.5 text-[12px] font-semibold sm:inline-flex"
            >
              <span>{l.openWorkspace}</span>
              <ArrowRight className="h-3.5 w-3.5" strokeWidth={2} />
            </Link>
          </div>
        </div>
      </header>

      <main>
        {/* Clean Editorial Hero */}
        <section className="border-b border-[var(--border)] bg-[var(--bg)]">
          <div className="mx-auto grid max-w-6xl grid-cols-1 gap-10 px-5 py-14 sm:px-8 lg:grid-cols-12 lg:items-center lg:gap-12 lg:py-20">
            <div className="lg:col-span-6">
              <div className="inline-flex items-center gap-2 font-mono text-[12px] text-[var(--ink-muted)]">
                <span className="h-2 w-2 rounded-full bg-[var(--ok-ink)]" aria-hidden />
                <span>{health ? l.statusOnline(health.model) : l.statusOffline}</span>
              </div>

              <h1 className="mt-5 text-[36px] font-semibold leading-[1.08] tracking-[-0.035em] text-[var(--ink)] sm:text-[46px]">
                {l.heroTitle}
              </h1>

              <p className="mt-5 max-w-[50ch] text-[15px] leading-relaxed text-[var(--ink-secondary)] sm:text-[16px]">
                {l.heroLead}
              </p>

              <div className="mt-8 flex flex-wrap items-center gap-3">
                <Link
                  href="/workspace"
                  className="btn-primary-glow inline-flex h-11 items-center gap-2 rounded-lg px-5 text-[14px] font-semibold"
                >
                  <span>{l.primaryCta}</span>
                  <ArrowRight className="h-4 w-4" strokeWidth={2} />
                </Link>

                <a
                  href={TELEGRAM_URL}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex h-11 items-center gap-2 rounded-lg border border-[var(--border-strong)] bg-[var(--bg)] px-4 text-[14px] font-medium text-[var(--ink)] transition-colors duration-150 hover:bg-[var(--bg-band)]"
                >
                  <TelegramIcon className="h-4 w-4 shrink-0" />
                  <span>{l.contactTelegram}</span>
                </a>

                <a
                  href={REPO_URL}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex h-11 items-center gap-1 px-2 text-[14px] font-medium text-[var(--ink-secondary)] transition-colors duration-150 hover:text-[var(--ink)]"
                >
                  <span>{l.secondaryCta}</span>
                  <ArrowUpRight className="h-4 w-4 text-[var(--ink-muted)]" strokeWidth={1.75} />
                </a>
              </div>

              {/* Quiet capability index */}
              <div className="mt-9 flex flex-wrap items-center gap-x-5 gap-y-2 border-t border-[var(--border)] pt-5 font-mono text-[12px] text-[var(--ink-muted)]">
                {l.heroChips.map((chip) => (
                  <span key={chip}>{chip}</span>
                ))}
              </div>
            </div>

            <div className="lg:col-span-6">
              <InteractiveXRayCard locale={locale} />
            </div>
          </div>
        </section>

        {/* How It Works — Sky-Tinted Editorial Band */}
        <section id="how-it-works" className="border-b border-[var(--border)] bg-[var(--bg-band)] py-16 sm:py-20">
          <div className="mx-auto max-w-6xl px-5 sm:px-8">
            <div className="max-w-2xl">
              <p className="font-mono text-[11px] font-medium uppercase tracking-[0.08em] text-[var(--accent-ink)]">
                {l.howItWorksEyebrow}
              </p>
              <h2 className="mt-2.5 text-[26px] font-semibold tracking-[-0.025em] text-[var(--ink)] sm:text-[32px]">
                {l.howItWorksTitle}
              </h2>
              <p className="mt-2.5 text-[15px] leading-relaxed text-[var(--ink-secondary)]">
                {l.howItWorksSubtitle}
              </p>
            </div>

            {/* 3-Step Hairline Columns (no boxes inside boxes) */}
            <div className="mt-10 grid grid-cols-1 gap-8 border-t border-[var(--border)] pt-8 md:grid-cols-3">
              {l.howItWorksSteps.map((step) => (
                <div key={step.num} className="flex flex-col justify-between">
                  <div>
                    <span className="font-mono text-[12px] font-semibold text-[var(--accent)] tabular-nums">
                      {step.num}
                    </span>
                    <h3 className="mt-2 text-[18px] font-semibold tracking-[-0.02em] text-[var(--ink)]">
                      {step.title}
                    </h3>
                    <p className="mt-2 text-[14px] leading-relaxed text-[var(--ink-secondary)]">
                      {step.desc}
                    </p>
                  </div>
                  <p className="mt-4 font-mono text-[12px] font-medium text-[var(--accent-ink)]">
                    {step.highlight}
                  </p>
                </div>
              ))}
            </div>

            {/* Unified Supported Document Panel */}
            <div className="mt-12 overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--bg-elevated)]">
              <div className="border-b border-[var(--border)] px-6 py-4">
                <h3 className="text-[14px] font-semibold text-[var(--ink)]">
                  {l.supportedDocsTitle}
                </h3>
              </div>
              <div className="grid grid-cols-1 divide-y divide-[var(--border)] md:grid-cols-3 md:divide-x md:divide-y-0">
                {l.supportedDocs.map((doc) => (
                  <div key={doc.title} className="p-6">
                    <span className="font-mono text-[11px] font-semibold uppercase tracking-[0.06em] text-[var(--accent-ink)]">
                      {doc.tag}
                    </span>
                    <div className="mt-2 text-[15px] font-semibold text-[var(--ink)]">
                      {doc.title}
                    </div>
                    <p className="mt-1.5 text-[13px] leading-relaxed text-[var(--ink-secondary)]">
                      {doc.desc}
                    </p>
                  </div>
                ))}
              </div>
            </div>

            {/* Clean 5-Stage Pipeline Strip */}
            <div id="pipeline" className="mt-12 border-t border-[var(--border)] pt-8">
              <div className="max-w-2xl">
                <h3 className="text-[20px] font-semibold tracking-[-0.02em] text-[var(--ink)]">
                  {l.pipelineHeading}
                </h3>
                <p className="mt-1 text-[14px] text-[var(--ink-secondary)]">
                  {l.pipelineSubheading}
                </p>
              </div>

              <ol className="mt-7 grid grid-cols-1 gap-6 sm:grid-cols-2 lg:grid-cols-5">
                {l.pipelineStages.map((stage) => (
                  <li key={stage.num}>
                    <span className="font-mono text-[12px] font-semibold text-[var(--accent)] tabular-nums">
                      {stage.num}
                    </span>
                    <h4 className="mt-1.5 text-[14px] font-semibold text-[var(--ink)]">
                      {stage.title}
                    </h4>
                    <p className="mt-1 text-[13px] leading-relaxed text-[var(--ink-secondary)]">
                      {stage.desc}
                    </p>
                  </li>
                ))}
              </ol>
            </div>
          </div>
        </section>

        {/* Live Processed Files Ledger */}
        <section id="recent" className="border-b border-[var(--border)] bg-[var(--bg)] py-16">
          <div className="mx-auto max-w-6xl px-5 sm:px-8">
            <div className="flex flex-wrap items-end justify-between gap-4">
              <div className="max-w-2xl">
                <h2 className="text-[24px] font-semibold tracking-[-0.025em] text-[var(--ink)] sm:text-[28px]">
                  {l.recentSectionTitle}
                </h2>
                <p className="mt-1.5 text-[14px] text-[var(--ink-secondary)]">
                  {l.recentSectionSubtitle}
                </p>
              </div>
              <Link
                href="/workspace"
                className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-strong)] bg-[var(--bg)] px-3.5 py-2 text-[13px] font-medium text-[var(--ink)] transition-colors hover:bg-[var(--bg-band)]"
              >
                <span>{l.viewAll}</span>
                <ArrowRight className="h-3.5 w-3.5" strokeWidth={2} />
              </Link>
            </div>

            <div className="mt-6 overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--bg-elevated)]">
              {loading ? (
                <div className="divide-y divide-[var(--border)]">
                  {[0, 1, 2].map((i) => (
                    <div key={i} className="space-y-2 px-5 py-4">
                      <div className="h-4 w-1/3 animate-pulse rounded bg-[var(--bg-subtle)]" />
                      <div className="h-3 w-1/2 animate-pulse rounded bg-[var(--bg-subtle)]" />
                    </div>
                  ))}
                </div>
              ) : recentDocs.length === 0 ? (
                <div className="px-6 py-12 text-center">
                  <FileSearch
                    className="mx-auto h-7 w-7 text-[var(--ink-muted)]"
                    strokeWidth={1.5}
                  />
                  <p className="mx-auto mt-3 max-w-md text-[14px] leading-relaxed text-[var(--ink-secondary)]">
                    {l.emptyLedger}
                  </p>
                  <Link
                    href="/workspace"
                    className="btn-primary-glow mt-5 inline-flex h-10 items-center gap-2 rounded-lg px-5 text-[13px] font-semibold"
                  >
                    <span>{l.openPanelCta}</span>
                    <ArrowRight className="h-4 w-4" strokeWidth={2} />
                  </Link>
                </div>
              ) : (
                <ul className="divide-y divide-[var(--border)]">
                  {recentDocs.map((doc) => {
                    const hasDiscrepancy =
                      doc.status === "processed" &&
                      doc.is_valid === false &&
                      !doc.human_review_decision;
                    const needsReview =
                      doc.status === "processed" &&
                      !doc.human_review_decision &&
                      !hasDiscrepancy &&
                      (doc.review_status === "needs_review" ||
                        doc.review_status === "ambiguous" ||
                        doc.review_status === "rejected");
                    const badgeValue =
                      doc.status !== "processed"
                        ? doc.status
                        : hasDiscrepancy
                          ? "discrepancy"
                          : needsReview
                            ? doc.review_status!
                            : "processed";
                    const accentBar =
                      doc.status === "failed" || hasDiscrepancy
                        ? "border-l-[var(--danger-ink)]"
                        : doc.status === "quarantined" || needsReview
                          ? "border-l-[var(--warn-ink)]"
                          : "border-l-[var(--ok-ink)]";
                    const typeDisplay = doc.document_type
                      ? (t.badges.labels[doc.document_type] ?? doc.document_type)
                      : t.register.unclassified;
                    return (
                      <li key={doc.document_id}>
                        <Link
                          href={`/workspace?doc=${encodeURIComponent(doc.document_id)}`}
                          className={`group flex flex-wrap items-center justify-between gap-4 border-l-[3px] px-5 py-4 transition-colors duration-150 hover:bg-[var(--bg-band)] ${accentBar}`}
                        >
                          <div className="min-w-0 flex-1">
                            <div className="flex items-center gap-2.5">
                              <span className="truncate text-[14px] font-semibold text-[var(--ink)] group-hover:text-[var(--accent-ink)]">
                                {doc.filename}
                              </span>
                              <StatusBadge value={badgeValue} locale={locale} />
                            </div>
                            <div className="mt-0.5 flex flex-wrap items-center gap-x-3 text-[12px] text-[var(--ink-secondary)]">
                              <span className="truncate">
                                {doc.supplier_name || typeDisplay}
                              </span>
                              {doc.invoice_date ? (
                                <span className="font-mono text-[11px] text-[var(--ink-muted)] tabular-nums">
                                  {doc.invoice_date}
                                </span>
                              ) : null}
                            </div>
                          </div>

                          <div className="flex shrink-0 items-center gap-4">
                            <span className="font-mono text-[14px] font-semibold text-[var(--ink)] tabular-nums">
                              {formatCompactMoney(doc.total_amount, doc.currency)}
                            </span>
                            <ArrowRight
                              className="h-4 w-4 text-[var(--ink-muted)] transition-colors duration-150 group-hover:text-[var(--accent-ink)]"
                              strokeWidth={2}
                            />
                          </div>
                        </Link>
                      </li>
                    );
                  })}
                </ul>
              )}

              <div className="grid grid-cols-3 divide-x divide-[var(--border)] border-t border-[var(--border)] bg-[var(--bg-band)]">
                <div className="px-5 py-3.5">
                  <div className="text-[11px] font-medium text-[var(--ink-muted)]">{l.statDocs}</div>
                  <div className="mt-0.5 font-mono text-[16px] font-semibold text-[var(--ink)] tabular-nums">
                    {metrics ? metrics.total_documents : "—"}
                  </div>
                </div>
                <div className="px-5 py-3.5">
                  <div className="text-[11px] font-medium text-[var(--ink-muted)]">
                    {l.statAvgTime}
                  </div>
                  <div className="mt-0.5 font-mono text-[16px] font-semibold text-[var(--ink)] tabular-nums">
                    {metrics?.avg_llm_latency_ms
                      ? `${(metrics.avg_llm_latency_ms / 1000).toFixed(1)} ${l.secUnit}`
                      : "—"}
                  </div>
                </div>
                <div className="px-5 py-3.5">
                  <div className="text-[11px] font-medium text-[var(--ink-muted)]">
                    {l.statModel}
                  </div>
                  <div
                    className="mt-0.5 truncate font-mono text-[14px] font-semibold text-[var(--ink)]"
                    title={health?.model ?? ""}
                  >
                    {health?.model ? health.model.replace(/^gemini-/, "") : "—"}
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* Compliance, PII Shield & Unified Benchmarks Bar */}
        <section id="compliance" className="border-b border-[var(--border)] bg-[var(--bg-band)] py-16 sm:py-20">
          <div className="mx-auto max-w-6xl px-5 sm:px-8">
            <div className="grid grid-cols-1 gap-10 lg:grid-cols-12">
              {/* 2026 Kazakhstan Tax Code */}
              <div className="lg:col-span-7">
                <h2 className="text-[24px] font-semibold tracking-[-0.025em] text-[var(--ink)]">
                  {l.taxCardTitle}
                </h2>
                <p className="mt-2 max-w-[56ch] text-[14px] leading-relaxed text-[var(--ink-secondary)]">
                  {l.taxCardSubtitle}
                </p>

                <div className="mt-5 flex flex-wrap gap-2">
                  {VAT_CHIPS.map((chip) => (
                    <span
                      key={chip.rate}
                      className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 font-mono text-[13px] font-semibold tabular-nums ${
                        chip.highlight
                          ? "bg-[var(--btn-primary-bg)] text-[var(--btn-primary-ink)]"
                          : "border border-[var(--border)] bg-[var(--bg-elevated)] text-[var(--ink-secondary)]"
                      }`}
                    >
                      <span>{chip.rate}</span>
                      {chip.highlight ? (
                        <span className="font-sans text-[10px] font-semibold uppercase tracking-wide opacity-90">
                          {l.taxStandardBadge}
                        </span>
                      ) : null}
                    </span>
                  ))}
                </div>

                <ul className="mt-7 grid grid-cols-1 gap-5 border-t border-[var(--border)] pt-6 sm:grid-cols-2">
                  {l.complianceChecks.map((check) => (
                    <li key={check.title} className="flex items-start gap-2.5">
                      <Check
                        className="mt-0.5 h-4 w-4 shrink-0 text-[var(--accent)]"
                        strokeWidth={2.25}
                        aria-hidden
                      />
                      <div>
                        <div className="text-[14px] font-semibold text-[var(--ink)]">
                          {check.title}
                        </div>
                        <p className="mt-1 text-[13px] leading-relaxed text-[var(--ink-secondary)]">
                          {check.desc}
                        </p>
                      </div>
                    </li>
                  ))}
                </ul>
              </div>

              {/* Clean Tabular PII Redaction Sheet */}
              <div className="lg:col-span-5">
                <div className="overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--bg-elevated)]">
                  <div className="border-b border-[var(--border)] px-5 py-4">
                    <div className="flex items-center gap-2 text-[14px] font-semibold text-[var(--ink)]">
                      <Lock className="h-4 w-4 text-[var(--ok-ink)]" strokeWidth={1.85} />
                      <h3>{l.piiCardTitle}</h3>
                    </div>
                    <p className="mt-1 text-[13px] leading-relaxed text-[var(--ink-secondary)]">
                      {l.piiCardSubtitle}
                    </p>
                  </div>

                  <dl className="divide-y divide-[var(--border)] font-mono text-[12px]">
                    {PII_SAMPLES.map((item) => (
                      <div
                        key={item.label}
                        className="flex items-center justify-between gap-3 px-5 py-3.5"
                      >
                        <div className="min-w-0">
                          <dt className="font-sans text-[11px] font-medium text-[var(--ink-muted)]">
                            {item.label}
                          </dt>
                          <dd className="truncate text-[var(--ink-muted)] line-through">
                            {item.raw}
                          </dd>
                        </div>
                        <ArrowRight
                          className="h-3.5 w-3.5 shrink-0 text-[var(--ink-muted)]"
                          strokeWidth={1.75}
                          aria-hidden
                        />
                        <span className="shrink-0 font-semibold text-[var(--ok-ink)]">
                          {item.masked}
                        </span>
                      </div>
                    ))}
                  </dl>
                </div>
              </div>
            </div>

            {/* Unified 4-Column Verified Benchmarks Bar (no gradient text, no fake bars) */}
            <div className="mt-12 overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--bg-elevated)]">
              <div className="border-b border-[var(--border)] px-6 py-5">
                <h2 className="text-[20px] font-semibold tracking-[-0.02em] text-[var(--ink)]">
                  {l.benchmarksHeading}
                </h2>
                <p className="mt-1 text-[14px] text-[var(--ink-secondary)]">
                  {l.benchmarksSubheading}
                </p>
              </div>

              <dl className="grid grid-cols-1 divide-y divide-[var(--border)] sm:grid-cols-2 sm:divide-x lg:grid-cols-4 lg:divide-y-0">
                {l.benchmarks.map((item) => (
                  <div key={item.label} className="p-6">
                    <dd className="font-mono text-[32px] font-semibold tracking-[-0.03em] text-[var(--ink)] tabular-nums">
                      {item.value}
                    </dd>
                    <dt className="mt-1.5 text-[13px] font-semibold text-[var(--ink)]">
                      {item.label}
                    </dt>
                    <p className="mt-1 text-[12px] leading-relaxed text-[var(--ink-muted)]">
                      {item.context}
                    </p>
                  </div>
                ))}
              </dl>
            </div>
          </div>
        </section>

        {/* Clean Editorial FAQ Section */}
        <section id="faq" className="border-b border-[var(--border)] bg-[var(--bg)] py-16 sm:py-20">
          <div className="mx-auto grid max-w-6xl grid-cols-1 gap-10 px-5 sm:px-8 lg:grid-cols-12 lg:gap-12">
            <div className="lg:col-span-4">
              <div className="lg:sticky lg:top-24">
                <p className="font-mono text-[11px] font-medium uppercase tracking-[0.08em] text-[var(--accent-ink)]">
                  {l.faqEyebrow}
                </p>
                <h2 className="mt-2.5 text-[26px] font-semibold tracking-[-0.025em] text-[var(--ink)] sm:text-[32px]">
                  {l.faqHeading}
                </h2>
                <p className="mt-2.5 text-[14px] leading-relaxed text-[var(--ink-secondary)]">
                  {l.faqSubheading}
                </p>

                <div className="mt-6 flex flex-wrap items-center gap-2.5 border-t border-[var(--border)] pt-6">
                  <Link
                    href="/workspace"
                    className="btn-primary-glow inline-flex h-10 items-center gap-2 rounded-lg px-4 text-[13px] font-semibold"
                  >
                    <span>{l.openWorkspace}</span>
                    <ArrowRight className="h-3.5 w-3.5" strokeWidth={2} />
                  </Link>
                  <a
                    href={TELEGRAM_URL}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex h-10 items-center gap-2 rounded-lg border border-[var(--border-strong)] bg-[var(--bg)] px-3.5 text-[13px] font-medium text-[var(--ink)] transition-colors hover:bg-[var(--bg-band)]"
                  >
                    <TelegramIcon className="h-4 w-4 shrink-0" />
                    <span>{l.contactTelegram}</span>
                  </a>
                </div>
              </div>
            </div>

            <div className="lg:col-span-8">
              <FaqAccordion items={l.faqItems} ariaLabel={l.faqHeading} />
            </div>
          </div>
        </section>

        {/* Quiet Closing CTA Band */}
        <section className="border-b border-[var(--border)] bg-[var(--bg-band)] py-14">
          <div className="mx-auto flex max-w-6xl flex-col items-start justify-between gap-6 px-5 sm:px-8 md:flex-row md:items-center">
            <div className="max-w-xl">
              <h2 className="text-[24px] font-semibold tracking-[-0.025em] text-[var(--ink)] sm:text-[28px]">
                {l.closingTitle}
              </h2>
              <p className="mt-2 text-[14px] leading-relaxed text-[var(--ink-secondary)]">
                {l.closingSubtitle}
              </p>
            </div>
            <Link
              href="/workspace"
              className="btn-primary-glow inline-flex h-11 shrink-0 items-center gap-2 rounded-lg px-5 text-[14px] font-semibold"
            >
              <span>{l.closingCta}</span>
              <ArrowRight className="h-4 w-4" strokeWidth={2} />
            </Link>
          </div>
        </section>
      </main>

      <footer className="bg-[var(--bg)]">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-5 py-6 text-[12px] text-[var(--ink-muted)] sm:px-8">
          <span className="font-mono text-[11px]">{l.footerNote}</span>
          <div className="flex flex-wrap items-center gap-5">
            <a
              href={TELEGRAM_URL}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 font-medium text-[var(--ink-secondary)] transition-colors hover:text-[var(--ink)]"
            >
              <TelegramIcon className="h-4 w-4 shrink-0" />
              <span>@rauanyan</span>
            </a>
            <a
              href={REPO_URL}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 font-medium text-[var(--ink-secondary)] transition-colors hover:text-[var(--ink)]"
            >
              <span>github.com/9bye/kz-findoc-intelligence</span>
              <ArrowUpRight className="h-3.5 w-3.5" strokeWidth={1.75} />
            </a>
          </div>
        </div>
      </footer>
    </div>
  );
}
