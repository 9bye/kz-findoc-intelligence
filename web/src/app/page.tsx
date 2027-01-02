"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  ArrowDown,
  ArrowRight,
  ArrowUpRight,
  BookOpenText,
  Calculator,
  FileCheck2,
  FileSearch,
  FileSpreadsheet,
  Moon,
  ScanText,
  ShieldCheck,
  Sun,
  Upload,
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
import { DocumentWalkthroughCard } from "@/components/DocumentWalkthroughCard";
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

const DOC_ICONS = [FileSpreadsheet, BookOpenText, FileCheck2];
const STAGE_ICONS = [Upload, ShieldCheck, ScanText, Calculator, FileCheck2];

const VAT_CHIPS = [
  { rate: "16%", highlight: true },
  { rate: "10%", highlight: false },
  { rate: "5%", highlight: false },
  { rate: "12%", highlight: false },
  { rate: "0%", highlight: false },
];

const HERO_SPLIT: Record<Locale, { before: string; circled: string; after: string }> = {
  ru: { before: "Аудит ", circled: "счетов и договоров", after: " Казахстана" },
  kk: { before: "Қазақстан ", circled: "шоттары мен шарттарының", after: " аудиті" },
  en: { before: "Kazakhstan ", circled: "invoice & contract", after: " audit" },
};

function FourPointStar({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="currentColor" className={className} aria-hidden="true">
      <path d="M12 0 C12.8 7.6 16.4 11.2 24 12 C16.4 12.8 12.8 16.4 12 24 C11.2 16.4 7.6 12.8 0 12 C7.6 11.2 11.2 7.6 12 0 Z" />
    </svg>
  );
}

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
  const [theme, setTheme] = useState<"light" | "dark">("dark");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [metrics, setMetrics] = useState<MetricsSummary | null>(null);
  const [recentDocs, setRecentDocs] = useState<DocumentSummary[]>([]);
  const [loading, setLoading] = useState(true);

  const t = MESSAGES[locale];
  const l = t.landing;
  const heroParts = HERO_SPLIT[locale];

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
    setTheme(currentTheme === "light" ? "light" : "dark");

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
    <div className="ambient-sky-canvas relative min-h-screen overflow-x-clip text-[var(--ink)]">
      {/* Subtle Organic Sweeping Sky-Blue Ribbon Curve (matches reference) */}
      <svg
        viewBox="0 0 1440 2800"
        fill="none"
        preserveAspectRatio="none"
        className="pointer-events-none absolute inset-0 h-full w-full opacity-45"
        aria-hidden="true"
      >
        <path
          d="M 1020 -40 C 1220 260, 1460 560, 1080 780 C 660 1020, 40 940, -60 1240 C -140 1480, 560 1620, 960 1860 C 1380 2120, 1340 2480, 820 2780"
          stroke="var(--accent)"
          strokeOpacity="0.48"
          strokeWidth="1.25"
        />
      </svg>

      {/* Reference-style Navigation Bar */}
      <header className="relative z-30 border-b border-transparent">
        <div className="mx-auto flex h-20 max-w-6xl items-center justify-between gap-2 px-4 sm:gap-4 sm:px-8">
          <Link
            href="/"
            className="flex items-center gap-2.5 transition-opacity duration-150 hover:opacity-85"
          >
            <span className="logo-mark-glow inline-flex h-8 w-8 items-center justify-center rounded-lg">
              <svg width="17" height="17" viewBox="0 0 24 24" fill="none" aria-hidden>
                <path
                  d="M6 6H18M6 12H14M6 18H11"
                  stroke="currentColor"
                  strokeWidth="2.3"
                  strokeLinecap="round"
                />
                <circle cx="17.5" cy="17.5" r="2.2" fill="currentColor" />
              </svg>
            </span>
            <span className="text-[16px] font-bold tracking-[-0.02em] text-[var(--ink)]">
              KZ FinDoc
            </span>
          </Link>

          <nav className="hidden items-center gap-7 text-[14.5px] font-medium text-[var(--ink-secondary)] md:flex">
            <a href="#how-it-works" className="transition-colors hover:text-[var(--ink)]">
              {l.navHowItWorks}
            </a>
            <a href="#compliance" className="transition-colors hover:text-[var(--ink)]">
              {l.navCompliance}
            </a>
            <a href="#recent" className="transition-colors hover:text-[var(--ink)]">
              {l.navRecent}
            </a>
            <a href="#faq" className="transition-colors hover:text-[var(--ink)]">
              {l.navFaq}
            </a>
          </nav>

          <div className="flex shrink-0 items-center gap-2">
            {/* Language Switcher: KK | RU | EN */}
            <div
              role="group"
              aria-label={t.topBar.languageGroupLabel}
              className="inline-flex h-9 overflow-hidden rounded-full border border-[var(--glass-border)] bg-[var(--glass-bg)] p-0.5 backdrop-blur-md"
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
                    className={`rounded-full px-2.5 font-mono text-[12.5px] font-medium transition-colors duration-150 ${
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
              className="inline-flex h-9 w-9 items-center justify-center rounded-full border border-[var(--glass-border)] bg-[var(--glass-bg)] text-[var(--ink-secondary)] backdrop-blur-md transition-colors hover:border-[var(--border-strong)] hover:text-[var(--ink)]"
            >
              {theme === "dark" ? (
                <Sun className="h-4 w-4" strokeWidth={1.75} />
              ) : (
                <Moon className="h-4 w-4" strokeWidth={1.75} />
              )}
            </button>

            {/* Outlined Sky-Blue Pill Contact Button (matches reference "Contact" pill) */}
            <a
              href={TELEGRAM_URL}
              target="_blank"
              rel="noreferrer"
              aria-label={l.contactTelegramAria}
              title="@rauanyan"
              className="inline-flex h-9 items-center gap-1.5 rounded-full border border-[var(--accent)] px-3.5 text-[13.5px] font-semibold text-[var(--accent-ink)] transition-colors hover:bg-[var(--accent-wash)] sm:px-4"
            >
              <TelegramIcon className="h-4 w-4 shrink-0" />
              <span className="hidden sm:inline">{l.contactTelegramShort}</span>
            </a>
          </div>
        </div>
      </header>

      <main className="relative z-10">
        {/* Section 1: Hero with Circled Phrase & Tilted Frosted Card over Sky Circle */}
        <section className="mx-auto max-w-6xl px-5 pb-14 pt-8 sm:px-8 sm:pb-20 sm:pt-14">
          <div className="relative grid grid-cols-1 items-center gap-12 lg:grid-cols-12 lg:gap-10">
            <FourPointStar className="pointer-events-none absolute -top-6 right-[32%] hidden h-5 w-5 text-[var(--accent)] sm:block" />
            <FourPointStar className="pointer-events-none absolute bottom-10 left-[38%] hidden h-6 w-6 text-[var(--accent)] opacity-85 sm:block" />

            <div className="lg:col-span-6">
              <h1 className="text-[30px] font-bold leading-[1.12] tracking-[-0.03em] text-[var(--ink)] sm:text-[44px] lg:text-[50px]">
                {heroParts.before}
                <span className="relative inline-block sm:whitespace-nowrap">
                  <span>{heroParts.circled}</span>
                  <svg
                    viewBox="0 0 320 74"
                    fill="none"
                    preserveAspectRatio="none"
                    className="pointer-events-none absolute -inset-x-3 -inset-y-1.5 h-[calc(100%+12px)] w-[calc(100%+24px)] text-[var(--accent)]"
                    aria-hidden="true"
                  >
                    <path
                      d="M 22 24 C 65 4, 248 2, 298 22 C 322 32, 316 58, 268 66 C 200 76, 48 72, 16 54 C -6 40, 12 18, 62 10"
                      stroke="currentColor"
                      strokeWidth="2.4"
                      strokeLinecap="round"
                    />
                  </svg>
                </span>
                {heroParts.after}
              </h1>

              <p className="mt-6 max-w-[48ch] text-[15px] leading-relaxed text-[var(--ink-secondary)] sm:text-[16px]">
                {l.heroLead}
              </p>

              <div className="mt-8 flex flex-wrap items-center gap-3">
                <Link
                  href="/workspace"
                  className="btn-primary-glow inline-flex h-12 w-full items-center justify-center gap-2 rounded-full px-7 text-[15px] font-semibold sm:w-auto"
                >
                  <span>{l.primaryCta}</span>
                  <ArrowRight className="h-4 w-4" strokeWidth={2.2} />
                </Link>

                <a
                  href={TELEGRAM_URL}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex h-12 items-center gap-2 rounded-full border border-[var(--glass-border)] bg-[var(--glass-bg)] px-5 text-[15px] font-medium text-[var(--ink)] backdrop-blur-md transition-colors hover:border-[var(--accent)] hover:bg-[var(--accent-wash)]"
                >
                  <TelegramIcon className="h-4 w-4 shrink-0" />
                  <span>{l.contactTelegram}</span>
                </a>

                <a
                  href={REPO_URL}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex h-12 items-center gap-1 px-2 text-[15px] font-medium text-[var(--ink-secondary)] transition-colors hover:text-[var(--ink)]"
                >
                  <span>{l.secondaryCta}</span>
                  <ArrowUpRight className="h-4 w-4" strokeWidth={1.75} />
                </a>
              </div>

              {/* Compact Proof Strip (mirrors avatar stack in reference) */}
              <div className="mt-9 flex flex-wrap items-center gap-3.5">
                <div className="flex -space-x-2" aria-hidden>
                  <span className="inline-flex h-9 w-9 items-center justify-center rounded-full border-2 border-[var(--bg)] bg-[#22b8f0] font-mono text-[11px] font-bold text-[#041824]">
                    ЭСФ
                  </span>
                  <span className="inline-flex h-9 w-9 items-center justify-center rounded-full border-2 border-[var(--bg)] bg-[#e0f2fe] font-mono text-[11px] font-bold text-[#0369a1]">
                    Р-1
                  </span>
                  <span className="inline-flex h-9 w-9 items-center justify-center rounded-full border-2 border-[var(--bg)] bg-[var(--bg-subtle)] font-mono text-[11px] font-bold text-[var(--ink)]">
                    PDF
                  </span>
                </div>
                <div className="text-[13.5px] leading-tight">
                  <div className="inline-flex items-center gap-1.5 font-semibold text-[var(--ink)]">
                    <span className="h-2 w-2 rounded-full bg-[var(--ok-ink)]" aria-hidden />
                    <span>{health ? l.statusOnline(health.model) : l.statusOffline}</span>
                  </div>
                  <div className="mt-0.5 text-[var(--ink-muted)]">{l.taxStandardBadge}</div>
                </div>
              </div>
            </div>

            <div className="lg:col-span-6">
              <InteractiveXRayCard locale={locale} />
            </div>
          </div>
        </section>

        {/* Section 2: Floating Rounded-3xl Glass 4-Column Stats Bar */}
        <section className="mx-auto max-w-6xl px-5 py-6 sm:px-8">
          <div className="rounded-3xl border border-[var(--glass-border)] bg-[var(--glass-bg)] px-6 py-8 backdrop-blur-md sm:px-10 sm:py-10">
            <dl className="grid grid-cols-2 gap-8 text-center lg:grid-cols-4">
              {l.benchmarks.map((item) => (
                <div key={item.label} className="flex flex-col items-center">
                  <dd className="font-mono text-[32px] font-bold tracking-[-0.03em] text-[var(--ink)] tabular-nums sm:text-[40px]">
                    {item.value}
                  </dd>
                  <dt className="mt-1.5 text-[14.5px] font-semibold text-[var(--accent)]">
                    {item.label}
                  </dt>
                  <p className="mt-1 max-w-[24ch] text-[12.5px] leading-relaxed text-[var(--ink-muted)]">
                    {item.context}
                  </p>
                </div>
              ))}
            </dl>
          </div>
        </section>

        {/* Section 3: Monochrome Capabilities & Standards Strip (mirrors logo strip in reference) */}
        <section className="mx-auto max-w-6xl px-5 py-10 sm:px-8">
          <div className="flex flex-wrap items-center justify-center gap-x-10 gap-y-4 text-[15px] font-semibold tracking-[0.02em] text-[var(--ink-muted)]/75 sm:justify-between sm:text-[17px]">
            {l.heroChips.map((chip) => (
              <span key={chip} className="transition-colors hover:text-[var(--ink-secondary)]">
                {chip}
              </span>
            ))}
          </div>
        </section>

        {/* Section 4: Unified Big Block (Accepted Documents + Sky-Blue Pipeline Tiles) */}
        <section id="how-it-works" className="relative mx-auto max-w-6xl px-5 py-14 sm:px-8 sm:py-16">
          <FourPointStar className="pointer-events-none absolute right-10 top-10 hidden h-4 w-4 text-[var(--accent)] sm:block" />

          <div className="rounded-[32px] border border-[var(--glass-border)] bg-[var(--glass-bg)] p-6 backdrop-blur-xl sm:p-10">
            <div className="mx-auto max-w-2xl text-center">
              <h2 className="text-[28px] font-bold tracking-[-0.03em] text-[var(--ink)] sm:text-[36px]">
                {l.overviewBlockTitle}
              </h2>
            </div>

            {/* Subsection 1: Accepted Documents */}
            <div id="documents" className="mt-9">
              <div className="text-center">
                <h3 className="text-[18px] font-semibold tracking-[-0.015em] text-[var(--ink)] sm:text-[20px]">
                  {l.supportedDocsTitle}
                </h3>
                <p className="mt-1 text-[14.5px] leading-relaxed text-[var(--ink-secondary)]">
                  {l.supportedDocsSubtitle}
                </p>
              </div>

              <div className="mt-5 grid grid-cols-1 gap-4 md:grid-cols-3">
                {l.supportedDocs.map((doc, idx) => {
                  const Icon = DOC_ICONS[idx] ?? FileSpreadsheet;
                  return (
                    <div
                      key={doc.title}
                      className="rounded-2xl border border-[var(--border)] bg-[var(--bg-elevated)]/65 p-5 transition-colors hover:border-[var(--accent-border)]"
                    >
                      <div className="flex items-center justify-between gap-3">
                        <span className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-[var(--accent-border)] bg-[var(--accent-wash)] text-[var(--accent)]">
                          <Icon className="h-5 w-5" strokeWidth={1.85} />
                        </span>
                        <span className="rounded-full bg-[var(--btn-primary-bg)] px-3 py-1 font-mono text-[12px] font-bold uppercase tracking-[0.06em] text-[var(--btn-primary-ink)] shadow-sm">
                          {doc.tag}
                        </span>
                      </div>
                      <h4 className="mt-4 text-[15px] font-semibold text-[var(--ink)]">
                        {doc.title}
                      </h4>
                      <p className="mt-1.5 text-[14px] leading-relaxed text-[var(--ink-secondary)]">
                        {doc.desc}
                      </p>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Internal Divider */}
            <div id="pipeline" className="mt-9 border-t border-[var(--border)] pt-9">
              <div className="text-center">
                <h3 className="text-[18px] font-semibold tracking-[-0.015em] text-[var(--ink)] sm:text-[20px]">
                  {l.pipelineHeading}
                </h3>
                <p className="mt-1 text-[14.5px] leading-relaxed text-[var(--ink-secondary)]">
                  {l.pipelineSubheading}
                </p>
              </div>

              <ol className="mt-6 grid grid-cols-1 gap-3 lg:grid-cols-5 lg:gap-5">
                {l.pipelineStages.map((stage, idx) => {
                  const Icon = STAGE_ICONS[idx] ?? FileCheck2;
                  const isLast = idx === l.pipelineStages.length - 1;
                  return (
                    <li key={stage.num} className="relative flex flex-col">
                      <div className="relative flex h-full flex-col rounded-2xl border border-[var(--border)] bg-[var(--bg-elevated)]/65 p-4 transition-colors hover:border-[var(--accent-border)] sm:p-5">
                        <div className="flex items-center justify-between gap-2">
                          <span className="inline-flex items-center whitespace-nowrap rounded-full bg-[var(--btn-primary-bg)] px-2.5 py-1 text-[12px] font-bold text-[var(--btn-primary-ink)] shadow-sm">
                            {stage.num} · {stage.title}
                          </span>
                          <Icon
                            className="h-4 w-4 shrink-0 text-[var(--accent)]"
                            strokeWidth={1.85}
                            aria-hidden
                          />
                        </div>
                        <p className="mt-3.5 text-[14px] leading-relaxed text-[var(--ink-secondary)]">
                          {stage.desc}
                        </p>
                      </div>

                      {!isLast ? (
                        <>
                          <span
                            className="pointer-events-none absolute -right-4 top-1/2 z-20 hidden h-7 w-7 -translate-y-1/2 items-center justify-center rounded-full border border-[var(--accent-border)] bg-[var(--bg)] text-[var(--accent)] shadow-sm lg:flex"
                            aria-hidden="true"
                          >
                            <ArrowRight className="h-3.5 w-3.5" strokeWidth={2.3} />
                          </span>
                          <span
                            className="flex justify-center pt-3 text-[var(--accent)] lg:hidden"
                            aria-hidden="true"
                          >
                            <ArrowDown className="h-4 w-4" strokeWidth={2.2} />
                          </span>
                        </>
                      ) : null}
                    </li>
                  );
                })}
              </ol>
            </div>
          </div>
        </section>

        {/* Section 6: Split Showcase with Real Document Walkthrough */}
        <section id="compliance" className="relative mx-auto max-w-6xl px-5 py-16 sm:px-8 sm:py-20">
          <div className="grid grid-cols-1 items-center gap-12 lg:grid-cols-12">
            <div className="lg:col-span-5">
              <h2 className="text-[30px] font-bold leading-[1.12] tracking-[-0.03em] text-[var(--ink)] sm:text-[38px]">
                {l.taxCardTitle}
              </h2>
              <p className="mt-4 text-[15px] leading-relaxed text-[var(--ink-secondary)]">
                {l.taxCardSubtitle}
              </p>

              <div className="mt-6 flex flex-wrap gap-2">
                {VAT_CHIPS.map((chip) => (
                  <span
                    key={chip.rate}
                    className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 font-mono text-[13.5px] font-semibold tabular-nums ${
                      chip.highlight
                        ? "bg-[var(--btn-primary-bg)] text-[var(--btn-primary-ink)]"
                        : "border border-[var(--glass-border)] bg-[var(--glass-bg)] text-[var(--ink-secondary)]"
                    }`}
                  >
                    <span>{chip.rate}</span>
                  </span>
                ))}
              </div>

              <div className="mt-8">
                <Link
                  href="/workspace"
                  className="btn-primary-glow inline-flex h-12 w-full items-center justify-center gap-2 rounded-full px-7 text-[15px] font-semibold sm:w-auto"
                >
                  <span>{l.closingCta}</span>
                  <ArrowRight className="h-4 w-4" strokeWidth={2.2} />
                </Link>
              </div>
            </div>

            <div className="lg:col-span-7">
              <DocumentWalkthroughCard locale={locale} />
            </div>
          </div>
        </section>

        {/* Section 6: Live Processed Documents Ledger */}
        <section id="recent" className="mx-auto max-w-6xl px-5 py-14 sm:px-8">
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div className="max-w-2xl">
              <h2 className="text-[24px] font-bold tracking-[-0.025em] text-[var(--ink)] sm:text-[30px]">
                {l.recentSectionTitle}
              </h2>
              <p className="mt-1.5 text-[15px] text-[var(--ink-secondary)]">
                {l.recentSectionSubtitle}
              </p>
            </div>
            <Link
              href="/workspace"
              className="inline-flex h-10 items-center gap-1.5 rounded-full border border-[var(--glass-border)] bg-[var(--glass-bg)] px-4 text-[14.5px] font-medium text-[var(--ink)] transition-colors hover:border-[var(--accent)] hover:bg-[var(--accent-wash)]"
            >
              <span>{l.viewAll}</span>
              <ArrowRight className="h-3.5 w-3.5" strokeWidth={2} />
            </Link>
          </div>

          <div className="mt-6 overflow-hidden rounded-3xl border border-[var(--glass-border)] bg-[var(--glass-bg)] backdrop-blur-md">
            {loading ? (
              <div className="divide-y divide-[var(--border)]">
                {[0, 1, 2].map((i) => (
                  <div key={i} className="space-y-2 px-6 py-4">
                    <div className="h-4 w-1/3 animate-pulse rounded bg-[var(--bg-subtle)]" />
                    <div className="h-3 w-1/2 animate-pulse rounded bg-[var(--bg-subtle)]" />
                  </div>
                ))}
              </div>
            ) : recentDocs.length === 0 ? (
              <div className="px-6 py-12 text-center">
                <FileSearch
                  className="mx-auto h-7 w-7 text-[var(--accent)]"
                  strokeWidth={1.6}
                />
                <p className="mx-auto mt-3 max-w-md text-[15px] leading-relaxed text-[var(--ink-secondary)]">
                  {l.emptyLedger}
                </p>
                <Link
                  href="/workspace"
                  className="btn-primary-glow mt-5 inline-flex h-11 items-center gap-2 rounded-full px-6 text-[14.5px] font-semibold"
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
                        className={`group flex flex-wrap items-center justify-between gap-4 border-l-[3px] px-6 py-4 transition-colors hover:bg-[var(--accent-wash)]/40 ${accentBar}`}
                      >
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center gap-2.5">
                            <span className="truncate text-[15px] font-semibold text-[var(--ink)] group-hover:text-[var(--accent-ink)]">
                              {doc.filename}
                            </span>
                            <StatusBadge value={badgeValue} locale={locale} />
                          </div>
                          <div className="mt-0.5 flex flex-wrap items-center gap-x-3 text-[13.5px] text-[var(--ink-secondary)]">
                            <span className="truncate">{doc.supplier_name || typeDisplay}</span>
                            {doc.invoice_date ? (
                              <span className="font-mono text-[12.5px] text-[var(--ink-muted)] tabular-nums">
                                {doc.invoice_date}
                              </span>
                            ) : null}
                          </div>
                        </div>

                        <div className="flex shrink-0 items-center gap-4">
                          <span className="font-mono text-[15px] font-semibold text-[var(--ink)] tabular-nums">
                            {formatCompactMoney(doc.total_amount, doc.currency)}
                          </span>
                          <ArrowRight
                            className="h-4 w-4 text-[var(--ink-muted)] transition-colors group-hover:text-[var(--accent)]"
                            strokeWidth={2}
                          />
                        </div>
                      </Link>
                    </li>
                  );
                })}
              </ul>
            )}

            <div className="grid grid-cols-1 divide-y divide-[var(--border)] border-t border-[var(--border)] sm:grid-cols-3 sm:divide-x sm:divide-y-0">
              <div className="px-5 py-3.5 sm:px-6 sm:py-4">
                <div className="text-[12.5px] font-medium text-[var(--ink-muted)]">{l.statDocs}</div>
                <div className="mt-0.5 font-mono text-[16px] font-bold text-[var(--ink)] tabular-nums">
                  {metrics ? metrics.total_documents : "—"}
                </div>
              </div>
              <div className="px-5 py-3.5 sm:px-6 sm:py-4">
                <div className="text-[12.5px] font-medium text-[var(--ink-muted)]">
                  {l.statAvgTime}
                </div>
                <div className="mt-0.5 font-mono text-[16px] font-bold text-[var(--ink)] tabular-nums">
                  {metrics?.avg_llm_latency_ms
                    ? `${(metrics.avg_llm_latency_ms / 1000).toFixed(1)} ${l.secUnit}`
                    : "—"}
                </div>
              </div>
              <div className="px-5 py-3.5 sm:px-6 sm:py-4">
                <div className="text-[12.5px] font-medium text-[var(--ink-muted)]">{l.statModel}</div>
                <div className="mt-0.5 truncate font-mono text-[15px] font-bold text-[var(--accent)]">
                  {l.statPiiActive}
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* Section 7: Interactive FAQ */}
        <section id="faq" className="mx-auto max-w-6xl px-5 py-16 sm:px-8 sm:py-20">
          <div className="grid grid-cols-1 gap-10 lg:grid-cols-12 lg:gap-12">
            <div className="lg:col-span-4">
              <div className="lg:sticky lg:top-20">
                <p className="font-mono text-[12.5px] font-semibold uppercase tracking-[0.08em] text-[var(--accent)]">
                  {l.faqEyebrow}
                </p>
                <h2 className="mt-2.5 text-[28px] font-bold tracking-[-0.025em] text-[var(--ink)] sm:text-[34px]">
                  {l.faqHeading}
                </h2>
                <p className="mt-3 text-[15px] leading-relaxed text-[var(--ink-secondary)]">
                  {l.faqSubheading}
                </p>

                <div className="mt-7 flex flex-wrap items-center gap-2.5">
                  <Link
                    href="/workspace"
                    className="btn-primary-glow inline-flex h-11 items-center gap-2 rounded-full px-5 text-[14.5px] font-semibold"
                  >
                    <span>{l.openWorkspace}</span>
                    <ArrowRight className="h-3.5 w-3.5" strokeWidth={2.2} />
                  </Link>
                  <a
                    href={TELEGRAM_URL}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex h-11 items-center gap-2 rounded-full border border-[var(--accent)] px-4 text-[14.5px] font-semibold text-[var(--accent-ink)] transition-colors hover:bg-[var(--accent-wash)]"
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
      </main>

      <footer className="relative z-10 border-t border-[var(--border)]">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-5 py-7 text-[13.5px] text-[var(--ink-muted)] sm:px-8">
          <span className="font-mono text-[12.5px]">{l.footerNote}</span>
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
