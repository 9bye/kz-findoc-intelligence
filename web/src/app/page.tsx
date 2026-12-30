"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  ArrowRight,
  ArrowUpRight,
  Calculator,
  Check,
  FileSearch,
  FileText,
  Lock,
  MessageSquareText,
  Moon,
  ShieldCheck,
  Sparkles,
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

const BENCHMARK_BARS = [99.2, 100, 100, 92];

const VAT_CHIPS = [
  { rate: "16%", highlight: true },
  { rate: "10%", highlight: false },
  { rate: "5%", highlight: false },
  { rate: "12%", highlight: false },
  { rate: "0%", highlight: false },
];

const STEP_ICONS = [FileText, Calculator, MessageSquareText];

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
      {/* Frosted Sky Glass Sticky Top Bar */}
      <header className="sticky top-0 z-30 border-b border-[var(--border)] bg-[var(--bg-elevated)]/85 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-4 px-5 sm:px-8">
          <div className="flex items-center gap-7">
            <Link
              href="/"
              className="flex items-center gap-2.5 transition-opacity duration-150 hover:opacity-85"
            >
              <span className="logo-mark-glow inline-flex h-8 w-8 items-center justify-center rounded-lg">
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
              <span className="text-[15px] font-semibold tracking-[-0.02em] text-[var(--ink)]">
                KZ FinDoc
              </span>
            </Link>

            <nav className="hidden items-center gap-6 text-[13px] font-medium text-[var(--ink-secondary)] md:flex">
              <a href="#how-it-works" className="transition-colors hover:text-[var(--accent-ink)]">
                {l.navHowItWorks}
              </a>
              <a href="#recent" className="transition-colors hover:text-[var(--accent-ink)]">
                {l.navRecent}
              </a>
              <a href="#compliance" className="transition-colors hover:text-[var(--accent-ink)]">
                {l.navCompliance}
              </a>
              <a href="#faq" className="transition-colors hover:text-[var(--accent-ink)]">
                {l.navFaq}
              </a>
            </nav>
          </div>

          <div className="flex shrink-0 items-center gap-2">
            {/* Language Switcher: KK | RU | EN */}
            <div
              role="group"
              aria-label={t.topBar.languageGroupLabel}
              className="inline-flex h-9 overflow-hidden rounded-lg border border-[var(--border)] bg-[var(--bg-subtle)] p-0.5"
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
                    className={`rounded-md px-2 font-mono text-[11px] font-medium transition-colors duration-150 ${
                      active
                        ? "bg-[var(--bg-elevated)] text-[var(--accent-ink)] shadow-sm"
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
              className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-[var(--border)] bg-[var(--bg-subtle)] text-[var(--ink-secondary)] transition-colors duration-150 hover:border-[var(--border-strong)] hover:text-[var(--ink)]"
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
              className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-[var(--accent)]/35 bg-[var(--accent-wash)] px-2.5 text-[12px] font-medium text-[var(--accent-ink)] transition-colors duration-150 hover:border-[var(--accent)]/60"
            >
              <TelegramIcon className="h-4 w-4 shrink-0" />
              <span className="hidden lg:inline">{l.contactTelegramShort}</span>
            </a>

            <Link
              href="/workspace"
              className="btn-primary-glow hidden h-9 items-center gap-1.5 rounded-lg px-3.5 text-[12px] font-semibold sm:inline-flex"
            >
              <span>{l.openWorkspace}</span>
              <ArrowRight className="h-3.5 w-3.5" strokeWidth={2} />
            </Link>
          </div>
        </div>
      </header>

      <main>
        {/* Airy Sky Hero + Interactive X-Ray Scanner */}
        <section className="bg-fintech-grid border-b border-[var(--border)]">
          <div className="mx-auto grid max-w-6xl grid-cols-1 gap-10 px-5 py-14 sm:px-8 lg:grid-cols-12 lg:items-center lg:gap-12 lg:py-20">
            <div className="lg:col-span-6">
              <div className="inline-flex items-center gap-2 rounded-full border border-[var(--border-strong)] bg-[var(--bg-elevated)]/85 px-3.5 py-1.5 font-mono text-[11px] text-[var(--ink-secondary)] shadow-sm backdrop-blur-sm">
                <span
                  className="h-2 w-2 rounded-full bg-[var(--ok-ink)] animate-pulse-soft"
                  aria-hidden
                />
                <span>{health ? l.statusOnline(health.model) : l.statusOffline}</span>
              </div>

              <h1 className="mt-6 text-[36px] font-semibold leading-[1.06] tracking-[-0.035em] text-[var(--ink)] sm:text-[48px]">
                {l.heroTitle}
              </h1>

              <p className="mt-5 max-w-[54ch] text-[15px] leading-relaxed text-[var(--ink-secondary)] sm:text-[16px]">
                {l.heroLead}
              </p>

              <div className="mt-8 flex flex-wrap items-center gap-3">
                <Link
                  href="/workspace"
                  className="btn-primary-glow inline-flex h-12 items-center gap-2 rounded-xl px-6 text-[14px] font-semibold"
                >
                  <span>{l.primaryCta}</span>
                  <ArrowRight className="h-4 w-4" strokeWidth={2} />
                </Link>

                <a
                  href={TELEGRAM_URL}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex h-12 items-center gap-2 rounded-xl border border-[var(--accent)]/40 bg-[var(--bg-elevated)]/90 px-5 text-[14px] font-medium text-[var(--ink)] shadow-sm backdrop-blur-sm transition-colors duration-150 hover:border-[var(--accent)] hover:bg-[var(--accent-wash)]"
                >
                  <TelegramIcon className="h-5 w-5 shrink-0" />
                  <span>{l.contactTelegram}</span>
                </a>

                <a
                  href={REPO_URL}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex h-12 items-center gap-1.5 rounded-xl border border-[var(--border-strong)] bg-[var(--bg-elevated)]/85 px-5 text-[14px] font-medium text-[var(--ink)] backdrop-blur-sm transition-colors duration-150 hover:bg-[var(--bg-hover)]"
                >
                  <span>{l.secondaryCta}</span>
                  <ArrowUpRight className="h-4 w-4 text-[var(--ink-muted)]" strokeWidth={1.75} />
                </a>
              </div>

              {/* Sky-tinted Feature Micro-Chips */}
              <div className="mt-8 flex flex-wrap gap-2">
                {l.heroChips.map((chip) => (
                  <span
                    key={chip}
                    className="rounded-lg border border-[var(--border)] bg-[var(--bg-elevated)]/80 px-2.5 py-1 font-mono text-[11px] font-medium text-[var(--accent-ink)]"
                  >
                    {chip}
                  </span>
                ))}
              </div>
            </div>

            <div className="lg:col-span-6">
              <InteractiveXRayCard locale={locale} />
            </div>
          </div>
        </section>

        {/* Plain-Language "How It Works" Section */}
        <section id="how-it-works" className="border-b border-[var(--border)] py-16 sm:py-20">
          <div className="mx-auto max-w-6xl px-5 sm:px-8">
            <div className="max-w-2xl">
              <div className="inline-flex items-center gap-1.5 rounded-full border border-[var(--accent)]/30 bg-[var(--accent-wash)] px-3 py-1 text-[12px] font-medium text-[var(--accent-ink)]">
                <Sparkles className="h-3.5 w-3.5" strokeWidth={2} />
                <span>{l.howItWorksEyebrow}</span>
              </div>
              <h2 className="mt-4 text-[26px] font-semibold tracking-[-0.025em] text-[var(--ink)] sm:text-[32px]">
                {l.howItWorksTitle}
              </h2>
              <p className="mt-2.5 text-[15px] leading-relaxed text-[var(--ink-secondary)]">
                {l.howItWorksSubtitle}
              </p>
            </div>

            {/* 3 Clear Step Cards */}
            <div className="mt-10 grid grid-cols-1 gap-5 md:grid-cols-3">
              {l.howItWorksSteps.map((step, idx) => {
                const Icon = STEP_ICONS[idx] ?? FileText;
                return (
                  <div
                    key={step.num}
                    className="surface-card flex flex-col justify-between rounded-2xl p-6 transition-colors hover:border-[var(--accent)]/50"
                  >
                    <div>
                      <div className="flex items-center justify-between gap-3">
                        <span className="inline-flex h-11 w-11 items-center justify-center rounded-xl border border-[var(--accent)]/30 bg-[var(--accent-wash)] text-[var(--accent-ink)]">
                          <Icon className="h-5 w-5" strokeWidth={1.85} />
                        </span>
                        <span className="font-mono text-[13px] font-semibold text-[var(--accent)] tabular-nums">
                          {step.num}
                        </span>
                      </div>
                      <h3 className="mt-5 text-[18px] font-semibold tracking-[-0.02em] text-[var(--ink)]">
                        {step.title}
                      </h3>
                      <p className="mt-2 text-[14px] leading-relaxed text-[var(--ink-secondary)]">
                        {step.desc}
                      </p>
                    </div>

                    <div className="mt-6 flex items-center gap-2 border-t border-[var(--border)] pt-4 text-[12px] font-medium text-[var(--accent-ink)]">
                      <Check className="h-3.5 w-3.5 shrink-0" strokeWidth={2.5} />
                      <span>{step.highlight}</span>
                    </div>
                  </div>
                );
              })}
            </div>

            {/* Supported Document Types Strip */}
            <div className="mt-8 rounded-2xl border border-[var(--border)] bg-[var(--bg-subtle)]/70 p-5 sm:p-6">
              <h3 className="text-[14px] font-semibold text-[var(--ink)]">
                {l.supportedDocsTitle}
              </h3>
              <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-3">
                {l.supportedDocs.map((doc) => (
                  <div
                    key={doc.title}
                    className="rounded-xl border border-[var(--border)] bg-[var(--bg-elevated)] p-4"
                  >
                    <span className="inline-block rounded-md border border-[var(--accent)]/30 bg-[var(--accent-wash)] px-2 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wide text-[var(--accent-ink)]">
                      {doc.tag}
                    </span>
                    <div className="mt-2.5 text-[14px] font-semibold text-[var(--ink)]">
                      {doc.title}
                    </div>
                    <p className="mt-1 text-[13px] leading-relaxed text-[var(--ink-secondary)]">
                      {doc.desc}
                    </p>
                  </div>
                ))}
              </div>
            </div>

            {/* Plain-Language 5-Stage Pipeline Flow */}
            <div id="pipeline" className="surface-card mt-8 rounded-2xl p-6 sm:p-7">
              <div className="flex flex-wrap items-end justify-between gap-4">
                <div className="max-w-2xl">
                  <h3 className="text-[20px] font-semibold tracking-[-0.02em] text-[var(--ink)]">
                    {l.pipelineHeading}
                  </h3>
                  <p className="mt-1 text-[14px] text-[var(--ink-secondary)]">
                    {l.pipelineSubheading}
                  </p>
                </div>
              </div>

              <ol className="mt-6 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
                {l.pipelineStages.map((stage) => (
                  <li
                    key={stage.num}
                    className="rounded-xl border border-[var(--border)] bg-[var(--bg-subtle)]/55 p-4 transition-colors hover:border-[var(--accent)]/45 hover:bg-[var(--bg-subtle)]"
                  >
                    <span className="inline-flex h-7 w-7 items-center justify-center rounded-lg border border-[var(--accent)]/35 bg-[var(--accent-wash)] font-mono text-[11px] font-semibold text-[var(--accent-ink)] tabular-nums">
                      {stage.num}
                    </span>
                    <h4 className="mt-3 text-[13px] font-semibold text-[var(--ink)]">
                      {stage.title}
                    </h4>
                    <p className="mt-1 text-[12px] leading-relaxed text-[var(--ink-secondary)]">
                      {stage.desc}
                    </p>
                  </li>
                ))}
              </ol>
            </div>
          </div>
        </section>

        {/* Live Processed Files Showcase */}
        <section id="recent" className="border-b border-[var(--border)] py-14 sm:py-16">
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
                className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-strong)] bg-[var(--bg-elevated)] px-3.5 py-2 text-[13px] font-medium text-[var(--accent-ink)] transition-colors hover:bg-[var(--accent-wash)]"
              >
                <span>{l.viewAll}</span>
                <ArrowRight className="h-3.5 w-3.5" strokeWidth={2} />
              </Link>
            </div>

            <div className="surface-card mt-6 overflow-hidden rounded-2xl">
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
                  <span className="mx-auto inline-flex h-12 w-12 items-center justify-center rounded-2xl border border-[var(--accent)]/30 bg-[var(--accent-wash)] text-[var(--accent-ink)]">
                    <FileSearch className="h-6 w-6" strokeWidth={1.75} />
                  </span>
                  <p className="mx-auto mt-4 max-w-md text-[14px] leading-relaxed text-[var(--ink-secondary)]">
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
                          className={`group flex flex-wrap items-center justify-between gap-4 border-l-[3px] px-5 py-4 transition-colors duration-150 hover:bg-[var(--bg-subtle)] ${accentBar}`}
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
                              className="h-4 w-4 text-[var(--ink-muted)] transition-transform duration-150 group-hover:translate-x-0.5 group-hover:text-[var(--accent-ink)]"
                              strokeWidth={2}
                            />
                          </div>
                        </Link>
                      </li>
                    );
                  })}
                </ul>
              )}

              <div className="grid grid-cols-3 divide-x divide-[var(--border)] border-t border-[var(--border)] bg-[var(--bg-subtle)]/70">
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
                    className="mt-0.5 truncate font-mono text-[14px] font-semibold text-[var(--accent-ink)]"
                    title={health?.model ?? ""}
                  >
                    {health?.model ? health.model.replace(/^gemini-/, "") : "—"}
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* Compliance, PII Shield & Verified Benchmarks */}
        <section id="compliance" className="border-b border-[var(--border)] py-14 sm:py-16">
          <div className="mx-auto max-w-6xl space-y-5 px-5 sm:px-8">
            <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
              {/* 2026 Kazakhstan Tax Code Card */}
              <div className="surface-card rounded-2xl p-6 sm:p-7 lg:col-span-7">
                <h2 className="text-[22px] font-semibold tracking-[-0.025em] text-[var(--ink)]">
                  {l.taxCardTitle}
                </h2>
                <p className="mt-1.5 text-[14px] leading-relaxed text-[var(--ink-secondary)]">
                  {l.taxCardSubtitle}
                </p>

                <div className="mt-5 flex flex-wrap gap-2">
                  {VAT_CHIPS.map((chip) => (
                    <span
                      key={chip.rate}
                      className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 font-mono text-[13px] font-semibold tabular-nums ${
                        chip.highlight
                          ? "border-[var(--accent)]/45 bg-[var(--accent-wash)] text-[var(--accent-ink)]"
                          : "border-[var(--border)] bg-[var(--bg-subtle)] text-[var(--ink-secondary)]"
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

                <ul className="mt-6 grid grid-cols-1 gap-4 border-t border-[var(--border)] pt-5 sm:grid-cols-2">
                  {l.complianceChecks.map((check) => (
                    <li key={check.title} className="flex items-start gap-2.5">
                      <span
                        className="mt-0.5 inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-[var(--accent-wash)] text-[var(--accent-ink)]"
                        aria-hidden
                      >
                        <Check className="h-3 w-3" strokeWidth={2.5} />
                      </span>
                      <div>
                        <div className="text-[13px] font-semibold text-[var(--ink)]">
                          {check.title}
                        </div>
                        <p className="mt-0.5 text-[12px] leading-relaxed text-[var(--ink-secondary)]">
                          {check.desc}
                        </p>
                      </div>
                    </li>
                  ))}
                </ul>
              </div>

              {/* PII Redaction Visual Card */}
              <div className="surface-card flex flex-col justify-between rounded-2xl p-6 sm:p-7 lg:col-span-5">
                <div>
                  <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl border border-[var(--ok-border)] bg-[var(--ok-bg)] text-[var(--ok-ink)]">
                    <ShieldCheck className="h-5 w-5" strokeWidth={1.75} />
                  </span>
                  <h3 className="mt-4 text-[20px] font-semibold tracking-[-0.02em] text-[var(--ink)]">
                    {l.piiCardTitle}
                  </h3>
                  <p className="mt-1.5 text-[13px] leading-relaxed text-[var(--ink-secondary)]">
                    {l.piiCardSubtitle}
                  </p>
                </div>

                <div className="mt-6 space-y-2.5">
                  {PII_SAMPLES.map((item) => (
                    <div
                      key={item.label}
                      className="flex items-center justify-between gap-2 rounded-xl border border-[var(--border)] bg-[var(--bg-subtle)]/70 px-3.5 py-3 font-mono text-[12px]"
                    >
                      <div className="min-w-0">
                        <div className="font-sans text-[10px] font-medium uppercase tracking-wide text-[var(--ink-muted)]">
                          {item.label}
                        </div>
                        <div className="truncate text-[var(--ink-muted)] line-through">
                          {item.raw}
                        </div>
                      </div>
                      <ArrowRight
                        className="h-3.5 w-3.5 shrink-0 text-[var(--accent)]"
                        strokeWidth={2}
                      />
                      <span className="inline-flex shrink-0 items-center gap-1 rounded-md border border-[var(--ok-border)] bg-[var(--ok-bg)] px-2 py-1 text-[11px] font-semibold text-[var(--ok-ink)]">
                        <Lock className="h-3 w-3" strokeWidth={2} />
                        {item.masked}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            </div>

            {/* Verified Benchmarks Card */}
            <div className="surface-card rounded-2xl p-6 sm:p-7">
              <div className="max-w-2xl">
                <h2 className="text-[22px] font-semibold tracking-[-0.025em] text-[var(--ink)]">
                  {l.benchmarksHeading}
                </h2>
                <p className="mt-1 text-[14px] text-[var(--ink-secondary)]">
                  {l.benchmarksSubheading}
                </p>
              </div>

              <dl className="mt-6 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
                {l.benchmarks.map((item, idx) => (
                  <div
                    key={item.label}
                    className="rounded-xl border border-[var(--border)] bg-[var(--bg-subtle)]/60 p-4"
                  >
                    <dd className="text-accent-gradient inline-block font-mono text-[32px] font-semibold tracking-[-0.04em] tabular-nums">
                      {item.value}
                    </dd>
                    <dt className="mt-1 text-[13px] font-semibold text-[var(--ink)]">
                      {item.label}
                    </dt>
                    <p className="mt-0.5 text-[12px] text-[var(--ink-muted)]">{item.context}</p>
                    <div
                      className="mt-3 h-1.5 w-full overflow-hidden rounded-full bg-[var(--border)]"
                      aria-hidden
                    >
                      <div
                        className="h-full rounded-full"
                        style={{
                          width: `${BENCHMARK_BARS[idx] ?? 95}%`,
                          background:
                            "linear-gradient(90deg, var(--accent) 0%, var(--accent-strong) 60%, var(--sky-vivid) 100%)",
                        }}
                      />
                    </div>
                  </div>
                ))}
              </dl>
            </div>
          </div>
        </section>

        {/* Interactive FAQ Section */}
        <section id="faq" className="py-16 sm:py-20">
          <div className="mx-auto grid max-w-6xl grid-cols-1 gap-8 px-5 sm:px-8 lg:grid-cols-12 lg:gap-12">
            <div className="lg:col-span-4">
              <div className="lg:sticky lg:top-24">
                <span className="inline-flex items-center rounded-full border border-[var(--accent)]/30 bg-[var(--accent-wash)] px-3 py-1 text-[12px] font-medium text-[var(--accent-ink)]">
                  {l.faqEyebrow}
                </span>
                <h2 className="mt-4 text-[26px] font-semibold tracking-[-0.025em] text-[var(--ink)] sm:text-[32px]">
                  {l.faqHeading}
                </h2>
                <p className="mt-2.5 text-[14px] leading-relaxed text-[var(--ink-secondary)]">
                  {l.faqSubheading}
                </p>

                <div className="mt-6 rounded-2xl border border-[var(--accent)]/30 bg-[var(--bg-subtle)]/80 p-5">
                  <div className="text-[14px] font-semibold text-[var(--ink)]">
                    {l.faqCtaTitle}
                  </div>
                  <p className="mt-1 text-[13px] leading-relaxed text-[var(--ink-secondary)]">
                    {l.faqCtaBody}
                  </p>
                  <div className="mt-4 flex flex-wrap items-center gap-2.5">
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
                      className="inline-flex h-10 items-center gap-2 rounded-lg border border-[var(--accent)]/40 bg-[var(--bg-elevated)] px-3.5 text-[13px] font-medium text-[var(--ink)] transition-colors hover:border-[var(--accent)] hover:bg-[var(--accent-wash)]"
                    >
                      <TelegramIcon className="h-4 w-4 shrink-0" />
                      <span>{l.contactTelegram}</span>
                    </a>
                  </div>
                </div>
              </div>
            </div>

            <div className="lg:col-span-8">
              <FaqAccordion items={l.faqItems} ariaLabel={l.faqHeading} />
            </div>
          </div>
        </section>

        {/* Sky-Cyan Luminous Closing CTA Band */}
        <section className="pb-16">
          <div className="mx-auto max-w-6xl px-5 sm:px-8">
            <div
              className="overflow-hidden rounded-2xl p-[1px]"
              style={{
                background:
                  "linear-gradient(120deg, var(--accent), var(--accent-strong), var(--sky-vivid))",
              }}
            >
              <div className="bg-fintech-grid flex flex-col items-start justify-between gap-6 rounded-[15px] bg-[var(--bg-elevated)] px-6 py-10 sm:px-10 md:flex-row md:items-center">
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
                  className="btn-primary-glow inline-flex h-12 shrink-0 items-center gap-2 rounded-xl px-6 text-[14px] font-semibold"
                >
                  <span>{l.closingCta}</span>
                  <ArrowRight className="h-4 w-4" strokeWidth={2} />
                </Link>
              </div>
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-[var(--border)] bg-[var(--bg-elevated)]/70">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-5 py-6 text-[12px] text-[var(--ink-muted)] sm:px-8">
          <span className="font-mono text-[11px]">{l.footerNote}</span>
          <div className="flex flex-wrap items-center gap-5">
            <a
              href={TELEGRAM_URL}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 font-medium text-[var(--ink-secondary)] transition-colors hover:text-[var(--accent-ink)]"
            >
              <TelegramIcon className="h-4 w-4 shrink-0" />
              <span>@rauanyan</span>
            </a>
            <a
              href={REPO_URL}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 font-medium text-[var(--ink-secondary)] transition-colors hover:text-[var(--accent-ink)]"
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
