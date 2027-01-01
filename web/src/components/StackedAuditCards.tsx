"use client";

import { CheckCircle2, Lock, ShieldCheck } from "lucide-react";
import type { Locale } from "@/lib/i18n";

const COPY: Record<
  Locale,
  {
    topEyebrow: string;
    topTitle: string;
    topLine: string;
    topSub: string;
    midEyebrow: string;
    midTitle: string;
    midLine: string;
    midSub: string;
    botEyebrow: string;
    botTitle: string;
    botLine: string;
    botSub: string;
  }
> = {
  ru: {
    topEyebrow: "Слой 01 · Защита ПДн",
    topTitle: "PII Shield",
    topLine: "[KZ_BIN_IIN_1]  ·  [KZ_IBAN_1]",
    topSub: "Скрыто до отправки в LLM и RAG",
    midEyebrow: "Слой 02 · Налоги и формулы РК",
    midTitle: "KZ Tax Code 2026+",
    midLine: "VAT 16%  ·  mod-11  ·  mod-97",
    midSub: "Точность расчётов до 0.05 ₸",
    botEyebrow: "Слой 03 · Результат аудита",
    botTitle: "ЭСФ-2026-0002",
    botLine: "Auto-accepted  ·  2.8 с",
    botSub: "Цитаты со страницей · 0 галлюцинаций",
  },
  kk: {
    topEyebrow: "01 қабат · ДҚ қорғау",
    topTitle: "PII Shield",
    topLine: "[KZ_BIN_IIN_1]  ·  [KZ_IBAN_1]",
    topSub: "LLM мен RAG-ке дейін жасырылды",
    midEyebrow: "02 қабат · ҚР салық ережелері",
    midTitle: "KZ Tax Code 2026+",
    midLine: "ҚҚС 16%  ·  mod-11  ·  mod-97",
    midSub: "Есеп дәлдігі 0.05 ₸ дейін",
    botEyebrow: "03 қабат · Аудит нәтижесі",
    botTitle: "ЭСФ-2026-0002",
    botLine: "Auto-accepted  ·  2.8 с",
    botSub: "Бет сілтемесі · 0 галлюцинация",
  },
  en: {
    topEyebrow: "Layer 01 · Privacy Gate",
    topTitle: "PII Shield",
    topLine: "[KZ_BIN_IIN_1]  ·  [KZ_IBAN_1]",
    topSub: "Masked before LLM & RAG calls",
    midEyebrow: "Layer 02 · KZ Compliance Rules",
    midTitle: "KZ Tax Code 2026+",
    midLine: "VAT 16%  ·  mod-11  ·  mod-97",
    midSub: "Deterministic math to 0.05 ₸",
    botEyebrow: "Layer 03 · Verified Output",
    botTitle: "ESF-2026-0002",
    botLine: "Auto-accepted  ·  2.8 s",
    botSub: "Page citations · 0 hallucinations",
  },
};

export function StackedAuditCards({ locale }: { locale: Locale }) {
  const c = COPY[locale];

  return (
    <div className="relative mx-auto flex w-full max-w-[460px] flex-col items-center py-6 sm:py-10">
      {/* Bottom decorative outline 4-point star matching reference */}
      <svg
        viewBox="0 0 64 64"
        fill="none"
        className="pointer-events-none absolute -left-4 bottom-20 hidden h-28 w-28 text-[var(--accent)] opacity-25 sm:block"
        aria-hidden
      >
        <path
          d="M32 2 L38 26 L62 32 L38 38 L32 62 L26 38 L2 32 L26 26 Z"
          stroke="currentColor"
          strokeWidth="1.2"
        />
      </svg>

      {/* Layer 1 (Top): Frosted Dark Glass Card — PII Shield */}
      <div className="relative z-30 w-full max-w-[380px] -rotate-2 rounded-2xl border border-white/20 bg-gradient-to-br from-white/[0.14] via-white/[0.06] to-[#22b8f0]/20 p-5 text-white shadow-[0_24px_48px_-16px_rgba(0,0,0,0.65)] backdrop-blur-xl transition-transform duration-300 hover:rotate-0">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <span className="inline-flex h-7 w-7 items-center justify-center rounded-full bg-white/15">
              <Lock className="h-3.5 w-3.5 text-[#7dd3fc]" strokeWidth={2} />
            </span>
            <span className="font-mono text-[11px] uppercase tracking-wider text-white/75">
              {c.topEyebrow}
            </span>
          </div>
          <div className="flex -space-x-1.5" aria-hidden>
            <span className="h-4 w-4 rounded-full bg-white/80" />
            <span className="h-4 w-4 rounded-full bg-[#38bdf8]/85" />
          </div>
        </div>
        <div className="mt-5 font-mono text-[16px] font-semibold tracking-[0.04em] text-white sm:text-[18px]">
          {c.topLine}
        </div>
        <div className="mt-4 flex items-end justify-between gap-3">
          <div>
            <div className="text-[11px] text-white/60">{c.topTitle}</div>
            <div className="text-[12px] font-medium text-white/90">{c.topSub}</div>
          </div>
          <span className="font-mono text-[11px] font-semibold text-[#7dd3fc]">PII</span>
        </div>
      </div>

      {/* Layer 2 (Middle): Vibrant Solid Sky-Blue Card — 2026 Tax Audit */}
      <div className="relative z-20 -mt-12 w-full max-w-[380px] translate-x-2 rotate-1 rounded-2xl bg-gradient-to-br from-[#2bb6f5] via-[#17a5e8] to-[#0284c7] p-5 text-[#041824] shadow-[0_24px_48px_-16px_rgba(14,165,233,0.45)] transition-transform duration-300 hover:rotate-0 sm:translate-x-5">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <span className="inline-flex h-7 w-7 items-center justify-center rounded-full bg-[#041824]/12">
              <ShieldCheck className="h-3.5 w-3.5 text-[#041824]" strokeWidth={2.2} />
            </span>
            <span className="font-mono text-[11px] font-semibold uppercase tracking-wider text-[#041824]/80">
              {c.midEyebrow}
            </span>
          </div>
          <span className="rounded-full bg-[#041824]/12 px-2 py-0.5 font-mono text-[10px] font-bold text-[#041824]">
            2026
          </span>
        </div>
        <div className="mt-5 font-mono text-[16px] font-bold tracking-[0.03em] text-[#041824] sm:text-[18px]">
          {c.midLine}
        </div>
        <div className="mt-4 flex items-end justify-between gap-3">
          <div>
            <div className="text-[11px] text-[#041824]/70">{c.midTitle}</div>
            <div className="text-[12px] font-semibold text-[#041824]">{c.midSub}</div>
          </div>
          <span className="font-mono text-[11px] font-bold text-[#041824]">KZ</span>
        </div>
      </div>

      {/* Layer 3 (Bottom): Crisp Solid White Card — Verified Output */}
      <div className="relative z-10 -mt-12 w-full max-w-[380px] -translate-x-2 -rotate-1 rounded-2xl border border-[#d6e9f5] bg-white p-5 text-[#0a2230] shadow-[0_24px_48px_-18px_rgba(0,0,0,0.45)] transition-transform duration-300 hover:rotate-0 sm:-translate-x-4">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <span className="inline-flex h-7 w-7 items-center justify-center rounded-full bg-[#e0f2fe]">
              <CheckCircle2 className="h-3.5 w-3.5 text-[#0284c7]" strokeWidth={2.2} />
            </span>
            <span className="font-mono text-[11px] font-semibold uppercase tracking-wider text-[#4d6b7d]">
              {c.botEyebrow}
            </span>
          </div>
          <span className="h-3 w-8 rounded-full bg-[#0a2230]/10" aria-hidden />
        </div>
        <div className="mt-5 font-mono text-[16px] font-bold tracking-[0.03em] text-[#071924] sm:text-[18px]">
          {c.botLine}
        </div>
        <div className="mt-4 flex items-end justify-between gap-3">
          <div>
            <div className="text-[11px] text-[#5e7c8f]">{c.botTitle}</div>
            <div className="text-[12px] font-semibold text-[#0a2230]">{c.botSub}</div>
          </div>
          <span className="inline-flex h-6 w-6 items-center justify-center rounded-md bg-[#0ea5e9] font-mono text-[10px] font-bold text-white">
            ✓
          </span>
        </div>
      </div>
    </div>
  );
}
