"use client";

import { useState } from "react";
import { AlertTriangle, CheckCircle2, FileText, Lock } from "lucide-react";
import type { Locale } from "@/lib/i18n";

type StepId = "pii" | "math" | "dates" | "verdict";

interface StepConfig {
  id: StepId;
  tab: string;
  markerColor: string;
  badgeText: string;
  badgeBg: string;
  badgeInk: string;
  noteTitle: string;
  noteDetail: string;
}

const STEPS: Record<Locale, StepConfig[]> = {
  ru: [
    {
      id: "pii",
      tab: "1. Маскировка",
      markerColor: "#0284c7",
      badgeText: "4 поля скрыто",
      badgeBg: "#e0f2fe",
      badgeInk: "#0369a1",
      noteTitle: "PII-маскировка до отправки в ИИ",
      noteDetail:
        "2 БИН и 2 IBAN заменены локально на токены перед запросом к модели. Контрольные суммы mod-11 и mod-97 пройдены.",
    },
    {
      id: "math",
      tab: "2. Суммы и НДС",
      markerColor: "#059669",
      badgeText: "Расхождение 0.00 ₸ ✓",
      badgeBg: "#d1fae5",
      badgeInk: "#065f46",
      noteTitle: "Арифметика строк и НДС 12% точная",
      noteDetail:
        "Все 3 позиции пересчитаны через Decimal: 4 681 000.00 + 561 720.00 = 5 242 720.00 ₸ без погрешностей округления.",
    },
    {
      id: "dates",
      tab: "3. Срок оплаты",
      markerColor: "#e11d48",
      badgeText: "−8 дней ✗",
      badgeBg: "#ffe4e6",
      badgeInk: "#be123c",
      noteTitle: "DATE_ORDER_INVALID: срок раньше выписки",
      noteDetail:
        "Срок оплаты 2026-11-08 на 8 дней раньше даты счёта 2026-11-16 — логическая ошибка поймана правилом.",
    },
    {
      id: "verdict",
      tab: "4. Вердикт",
      markerColor: "#d97706",
      badgeText: "HITL-проверка",
      badgeBg: "#fef3c7",
      badgeInk: "#92400e",
      noteTitle: "Передано на проверку бухгалтеру",
      noteDetail:
        "Счёт не проходит авто-принятие. Вся история extraction_runs и цитаты со страницей сохранены неизменяемо.",
    },
  ],
  kk: [
    {
      id: "pii",
      tab: "1. Бүркемелеу",
      markerColor: "#0284c7",
      badgeText: "4 өріс жасырылды",
      badgeBg: "#e0f2fe",
      badgeInk: "#0369a1",
      noteTitle: "ЖИ-ге дейін PII бүркемелеу",
      noteDetail:
        "2 БСН және 2 IBAN модельге жіберуден бұрын токенге ауыстырылды. mod-11 және mod-97 тексеруі өтті.",
    },
    {
      id: "math",
      tab: "2. Сома және ҚҚС",
      markerColor: "#059669",
      badgeText: "Айырма 0.00 ₸ ✓",
      badgeBg: "#d1fae5",
      badgeInk: "#065f46",
      noteTitle: "Жолдар мен ҚҚС 12% есебі дәл",
      noteDetail:
        "3 позиция Decimal арқылы тексерілді: 4 681 000.00 + 561 720.00 = 5 242 720.00 ₸.",
    },
    {
      id: "dates",
      tab: "3. Төлем мерзімі",
      markerColor: "#e11d48",
      badgeText: "−8 күн ✗",
      badgeBg: "#ffe4e6",
      badgeInk: "#be123c",
      noteTitle: "DATE_ORDER_INVALID: мерзім шоттан ерте",
      noteDetail:
        "Төлем мерзімі 2026-11-08 шот күнінен (2026-11-16) 8 күнге ерте көрсетілген.",
    },
    {
      id: "verdict",
      tab: "4. Қорытынды",
      markerColor: "#d97706",
      badgeText: "HITL тексеруі",
      badgeBg: "#fef3c7",
      badgeInk: "#92400e",
      noteTitle: "Есепшінің тексеруіне жіберілді",
      noteDetail:
        "Шот автоматты түрде қабылданбайды. extraction_runs тарихы мен дәлелді сілтемелер сақталады.",
    },
  ],
  en: [
    {
      id: "pii",
      tab: "1. PII Mask",
      markerColor: "#0284c7",
      badgeText: "4 fields masked",
      badgeBg: "#e0f2fe",
      badgeInk: "#0369a1",
      noteTitle: "Local PII redaction before LLM",
      noteDetail:
        "2 BINs and 2 IBANs are replaced with tokens before calling the model. mod-11 and mod-97 checksums pass.",
    },
    {
      id: "math",
      tab: "2. Math & VAT",
      markerColor: "#059669",
      badgeText: "0.00 ₸ delta ✓",
      badgeBg: "#d1fae5",
      badgeInk: "#065f46",
      noteTitle: "Line-item & 12% VAT math exact",
      noteDetail:
        "All 3 lines verified with Decimal: 4 681 000.00 + 561 720.00 = 5 242 720.00 ₸ with zero rounding drift.",
    },
    {
      id: "dates",
      tab: "3. Due date",
      markerColor: "#e11d48",
      badgeText: "−8 days ✗",
      badgeBg: "#ffe4e6",
      badgeInk: "#be123c",
      noteTitle: "DATE_ORDER_INVALID: due date precedes issue",
      noteDetail:
        "Payment due date 2026-11-08 is 8 days earlier than invoice date 2026-11-16 — caught deterministically.",
    },
    {
      id: "verdict",
      tab: "4. Verdict",
      markerColor: "#d97706",
      badgeText: "HITL review",
      badgeBg: "#fef3c7",
      badgeInk: "#92400e",
      noteTitle: "Held for accountant review",
      noteDetail:
        "Blocked from auto-accept. Immutable extraction_runs audit trail and page-level evidence are attached.",
    },
  ],
};

const SHEET_LABELS: Record<
  Locale,
  {
    eyebrow: string;
    heading: string;
    issueDate: string;
    deliveryDate: string;
    dueDate: string;
    supplier: string;
    buyer: string;
    binLabel: string;
    ibanLabel: string;
    itemHeader: string;
    qtyHeader: string;
    sumHeader: string;
    subtotal: string;
    vat12: string;
    total: string;
    verdictLabel: string;
    verdictStatus: string;
    items: Array<{ name: string; qty: string; total: string }>;
    clickHint: string;
  }
> = {
  ru: {
    eyebrow: "Сгенерированный документ",
    heading: "ЭСФ-2026-0050",
    issueDate: "Выписка",
    deliveryDate: "Поставка",
    dueDate: "Срок оплаты",
    supplier: "Поставщик",
    buyer: "Покупатель",
    binLabel: "БИН",
    ibanLabel: "IBAN",
    itemHeader: "Позиция",
    qtyHeader: "Кол-во × цена",
    sumHeader: "Сумма",
    subtotal: "Подытог",
    vat12: "НДС (12%)",
    total: "Итого",
    verdictLabel: "Вердикт шлюза",
    verdictStatus: "Расхождение · На проверку бухгалтеру (HITL)",
    items: [
      { name: "Лицензия на ПО обработки документов", qty: "8 × 49 000", total: "392 000 ₸" },
      { name: "Облачное хранилище данных (1 ТБ / мес)", qty: "8 × 338 000", total: "2 704 000 ₸" },
      { name: "Техническая поддержка платёжного шлюза", qty: "5 × 317 000", total: "1 585 000 ₸" },
    ],
    clickHint: "Нажмите на шаг или зону прямо в счёте",
  },
  kk: {
    eyebrow: "Жасалған құжат",
    heading: "ЭСФ-2026-0050",
    issueDate: "Жазылған",
    deliveryDate: "Жеткізілген",
    dueDate: "Төлем мерзімі",
    supplier: "Жеткізуші",
    buyer: "Сатып алушы",
    binLabel: "БСН",
    ibanLabel: "IBAN",
    itemHeader: "Қызмет",
    qtyHeader: "Саны × бағасы",
    sumHeader: "Сома",
    subtotal: "Аралық сома",
    vat12: "ҚҚС (12%)",
    total: "Барлығы",
    verdictLabel: "Тексеру нәтижесі",
    verdictStatus: "Айырма · Есепші тексеруіне (HITL)",
    items: [
      { name: "Құжат өңдеу БҚ лицензиясы", qty: "8 × 49 000", total: "392 000 ₸" },
      { name: "Бұлттық деректер қоймасы (1 ТБ / ай)", qty: "8 × 338 000", total: "2 704 000 ₸" },
      { name: "Төлем шлюзін техникалық қолдау", qty: "5 × 317 000", total: "1 585 000 ₸" },
    ],
    clickHint: "Қадамды немесе шоттың бөлігін басыңыз",
  },
  en: {
    eyebrow: "Generated golden-set sample",
    heading: "ЭСФ-2026-0050",
    issueDate: "Issued",
    deliveryDate: "Delivered",
    dueDate: "Due date",
    supplier: "Supplier",
    buyer: "Buyer",
    binLabel: "BIN",
    ibanLabel: "IBAN",
    itemHeader: "Line item",
    qtyHeader: "Qty × price",
    sumHeader: "Total",
    subtotal: "Subtotal",
    vat12: "VAT (12%)",
    total: "Total due",
    verdictLabel: "Audit gate",
    verdictStatus: "Discrepancy · Accountant review (HITL)",
    items: [
      { name: "Document processing software license", qty: "8 × 49 000", total: "392 000 ₸" },
      { name: "Cloud data storage (1 TB / mo)", qty: "8 × 338 000", total: "2 704 000 ₸" },
      { name: "Payment gateway technical support", qty: "5 × 317 000", total: "1 585 000 ₸" },
    ],
    clickHint: "Click any step tab or zone on the invoice",
  },
};

function HandDrawnCircle({ color, activeKey }: { color: string; activeKey: string }) {
  return (
    <svg
      key={activeKey}
      viewBox="0 0 260 88"
      fill="none"
      preserveAspectRatio="none"
      className="pointer-events-none absolute -inset-x-2 -inset-y-1.5 z-20 h-[calc(100%+12px)] w-[calc(100%+16px)] overflow-visible"
      aria-hidden="true"
    >
      <path
        d="M 18 22 C 60 2, 208 2, 244 22 C 264 34, 258 68, 224 78 C 172 90, 44 88, 14 66 C -6 50, 6 20, 48 10"
        stroke={color}
        strokeWidth="2.8"
        strokeLinecap="round"
        pathLength={1}
        className="animate-hand-circle"
      />
      <path
        d="M 28 18 C 78 6, 196 8, 238 26 C 256 38, 248 70, 212 80 C 154 88, 48 84, 20 62"
        stroke={color}
        strokeOpacity="0.45"
        strokeWidth="1.4"
        strokeLinecap="round"
        pathLength={1}
        className="animate-hand-circle"
      />
    </svg>
  );
}

function StepCalloutBadge({ step }: { step: StepConfig }) {
  return (
    <span
      className="pointer-events-none absolute -right-1 -top-3.5 z-30 inline-flex items-center rounded-full border px-2 py-0.5 font-mono text-[12px] font-bold shadow-sm sm:-right-2"
      style={{
        backgroundColor: step.badgeBg,
        color: step.badgeInk,
        borderColor: step.markerColor,
      }}
    >
      {step.badgeText}
    </span>
  );
}

export function DocumentWalkthroughCard({ locale }: { locale: Locale }) {
  const [activeStep, setActiveStep] = useState<StepId>("dates");
  const steps = STEPS[locale];
  const s = SHEET_LABELS[locale];
  const current = steps.find((st) => st.id === activeStep) ?? steps[2];

  return (
    <div className="relative mx-auto w-full max-w-[600px]">
      {/* Subtle decorative 4-point outline star */}
      <svg
        viewBox="0 0 64 64"
        fill="none"
        className="pointer-events-none absolute -left-8 -top-6 hidden h-20 w-20 text-[var(--accent)] opacity-25 sm:block"
        aria-hidden
      >
        <path
          d="M32 2 L38 26 L62 32 L38 38 L32 62 L26 38 L2 32 L26 26 Z"
          stroke="currentColor"
          strokeWidth="1.3"
        />
      </svg>

      {/* Outer Dark Frosted Showcase Tray */}
      <div className="relative rounded-[26px] border border-[var(--glass-border)] bg-[var(--glass-bg)] p-3.5 shadow-[0_28px_56px_-22px_rgba(0,0,0,0.6)] backdrop-blur-xl sm:p-5">
        {/* Step Selector Tabs */}
        <div
          role="tablist"
          aria-label={s.eyebrow}
          className="mb-3.5 grid grid-cols-2 gap-1.5 sm:grid-cols-4"
        >
          {steps.map((st) => {
            const selected = st.id === activeStep;
            return (
              <button
                key={st.id}
                role="tab"
                type="button"
                aria-selected={selected}
                onClick={() => setActiveStep(st.id)}
                className={`rounded-xl border px-2.5 py-2 text-[12px] font-semibold leading-tight transition-all ${
                  selected
                    ? "bg-[var(--bg-elevated)] text-[var(--ink)] shadow-sm"
                    : "border-transparent bg-[var(--bg-subtle)]/55 text-[var(--ink-secondary)] hover:bg-[var(--bg-subtle)] hover:text-[var(--ink)]"
                }`}
                style={selected ? { borderColor: st.markerColor } : undefined}
              >
                <span className="inline-flex items-center gap-1.5">
                  <span
                    className="h-2 w-2 shrink-0 rounded-full"
                    style={{ backgroundColor: st.markerColor }}
                    aria-hidden
                  />
                  <span className="truncate">{st.tab}</span>
                </span>
              </button>
            );
          })}
        </div>

        {/* Authentic Generated PDF Sheet (KZ_INV_050.pdf) */}
        <div className="rounded-[18px] border border-[#cde3f2] bg-[#f8fcff] p-4 text-[#071924] shadow-[0_24px_50px_-20px_rgba(0,0,0,0.5)] sm:p-5">
          {/* Header: file name & ESF number */}
          <div className="flex flex-wrap items-start justify-between gap-2 border-b border-[#d9eaf5] pb-3">
            <div className="flex items-center gap-2.5">
              <span className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#e0f2fe] text-[#0284c7]">
                <FileText className="h-4 w-4" strokeWidth={2} />
              </span>
              <div>
                <div className="flex items-center gap-2">
                  <span className="font-mono text-[15px] font-bold tracking-[-0.01em] text-[#071924]">
                    {s.heading}
                  </span>
                  <span className="rounded bg-[#e6f3fb] px-1.5 py-0.5 font-mono text-[12px] font-semibold text-[#0369a1]">
                    KZ_INV_050.pdf
                  </span>
                </div>
                <div className="text-[12px] text-[#557487]">{s.eyebrow}</div>
              </div>
            </div>
            <span className="text-[12px] text-[#6d8a9c]">{s.clickHint}</span>
          </div>

          {/* Dates Strip — Zone: "dates" */}
          <div className="mt-3 grid grid-cols-1 gap-2 text-[12.5px] sm:grid-cols-3">
            <div className="rounded-lg bg-white px-2.5 py-2 border border-[#e3eff7]">
              <div className="text-[12px] text-[#638092]">{s.issueDate}</div>
              <div className="mt-0.5 font-mono font-semibold text-[#071924] tabular-nums">
                2026-11-16
              </div>
            </div>
            <div className="rounded-lg bg-white px-2.5 py-2 border border-[#e3eff7]">
              <div className="text-[12px] text-[#638092]">{s.deliveryDate}</div>
              <div className="mt-0.5 font-mono font-semibold text-[#071924] tabular-nums">
                2026-11-14
              </div>
            </div>
            <button
              type="button"
              onClick={() => setActiveStep("dates")}
              data-active-circle={activeStep === "dates" ? "dates" : undefined}
              className={`relative rounded-lg border px-2.5 py-2 text-left transition-colors ${
                activeStep === "dates"
                  ? "border-[#fda4af] bg-[#fff1f2]"
                  : "border-[#e3eff7] bg-white hover:border-[#fda4af]/70"
              }`}
            >
              {activeStep === "dates" ? (
                <>
                  <HandDrawnCircle color={current.markerColor} activeKey="circle-dates" />
                  <StepCalloutBadge step={current} />
                </>
              ) : null}
              <div className="text-[12px] text-[#638092]">{s.dueDate}</div>
              <div className="mt-0.5 font-mono font-bold text-[#be123c] tabular-nums">
                2026-11-08
              </div>
            </button>
          </div>

          {/* Supplier & Buyer Requisites — Zone: "pii" */}
          <button
            type="button"
            onClick={() => setActiveStep("pii")}
            data-active-circle={activeStep === "pii" ? "pii" : undefined}
            className={`relative mt-3.5 block w-full rounded-xl border p-3 text-left transition-colors ${
              activeStep === "pii"
                ? "border-[#7dd3fc] bg-[#f0f9ff]"
                : "border-[#e1edf5] bg-white hover:border-[#bae6fd]"
            }`}
          >
            {activeStep === "pii" ? (
              <>
                <HandDrawnCircle color={current.markerColor} activeKey="circle-pii" />
                <StepCalloutBadge step={current} />
              </>
            ) : null}
            <div className="grid grid-cols-1 gap-2.5 text-[12.5px] sm:grid-cols-2">
              <div className="min-w-0">
                <div className="text-[12px] font-medium uppercase tracking-wider text-[#668496]">
                  {s.supplier}
                </div>
                <div className="truncate font-semibold text-[#071924]">ТОО Астана Дата Лаб</div>
                <div className="mt-1 space-y-0.5 font-mono text-[12px] tabular-nums">
                  <div className="flex items-center gap-1">
                    <span className="text-[#668496]">{s.binLabel}:</span>
                    {activeStep === "pii" ? (
                      <span className="inline-flex items-center gap-0.5 rounded bg-[#bae6fd]/70 px-1 py-0.5 font-semibold text-[#0369a1]">
                        <Lock className="h-2.5 w-2.5" strokeWidth={2.2} />
                        [KZ_BIN_IIN_1]
                      </span>
                    ) : (
                      <span className="text-[#284456]">060360200367</span>
                    )}
                  </div>
                  <div className="flex items-center gap-1">
                    <span className="text-[#668496]">{s.ibanLabel}:</span>
                    {activeStep === "pii" ? (
                      <span className="inline-flex items-center gap-0.5 rounded bg-[#bae6fd]/70 px-1 py-0.5 font-semibold text-[#0369a1]">
                        <Lock className="h-2.5 w-2.5" strokeWidth={2.2} />
                        [KZ_IBAN_1]
                      </span>
                    ) : (
                      <span className="truncate text-[#284456]">KZ06NURK830921351388</span>
                    )}
                  </div>
                </div>
              </div>
              <div className="min-w-0">
                <div className="text-[12px] font-medium uppercase tracking-wider text-[#668496]">
                  {s.buyer}
                </div>
                <div className="truncate font-semibold text-[#071924]">ТОО Степь Логистик Групп</div>
                <div className="mt-1 space-y-0.5 font-mono text-[12px] tabular-nums">
                  <div className="flex items-center gap-1">
                    <span className="text-[#668496]">{s.binLabel}:</span>
                    {activeStep === "pii" ? (
                      <span className="inline-flex items-center gap-0.5 rounded bg-[#bae6fd]/70 px-1 py-0.5 font-semibold text-[#0369a1]">
                        <Lock className="h-2.5 w-2.5" strokeWidth={2.2} />
                        [KZ_BIN_IIN_2]
                      </span>
                    ) : (
                      <span className="text-[#284456]">241140232184</span>
                    )}
                  </div>
                  <div className="flex items-center gap-1">
                    <span className="text-[#668496]">{s.ibanLabel}:</span>
                    {activeStep === "pii" ? (
                      <span className="inline-flex items-center gap-0.5 rounded bg-[#bae6fd]/70 px-1 py-0.5 font-semibold text-[#0369a1]">
                        <Lock className="h-2.5 w-2.5" strokeWidth={2.2} />
                        [KZ_IBAN_2]
                      </span>
                    ) : (
                      <span className="truncate text-[#284456]">KZ69NURK622263658623</span>
                    )}
                  </div>
                </div>
              </div>
            </div>
          </button>

          {/* Line Items Table (3 real items from KZ_INV_050.json) */}
          <div className="mt-3.5 overflow-x-auto rounded-xl border border-[#e1edf5] bg-white">
            <div className="min-w-[360px]">
              <div className="grid grid-cols-12 gap-1 bg-[#f0f7fc] px-3 py-1.5 text-[12px] font-semibold text-[#557487]">
                <span className="col-span-6">{s.itemHeader}</span>
                <span className="col-span-3 text-right">{s.qtyHeader}</span>
                <span className="col-span-3 text-right">{s.sumHeader}</span>
              </div>
              <div className="divide-y divide-[#ebf3f8]">
                {s.items.map((item) => (
                  <div
                    key={item.name}
                    className="grid grid-cols-12 items-center gap-1 px-3 py-1.5 text-[12px]"
                  >
                    <span className="col-span-6 truncate text-[#1f3b4d]">{item.name}</span>
                    <span className="col-span-3 text-right font-mono text-[12px] text-[#5e7c8f] tabular-nums">
                      {item.qty}
                    </span>
                    <span className="col-span-3 text-right font-mono font-semibold text-[#071924] tabular-nums">
                      {item.total}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* Totals Block — Zone: "math" */}
          <button
            type="button"
            onClick={() => setActiveStep("math")}
            data-active-circle={activeStep === "math" ? "math" : undefined}
            className={`relative mt-3.5 block w-full rounded-xl border px-3 py-2.5 text-left transition-colors ${
              activeStep === "math"
                ? "border-[#6ee7b7] bg-[#ecfdf5]"
                : "border-[#e1edf5] bg-white hover:border-[#a7f3d0]"
            }`}
          >
            {activeStep === "math" ? (
              <>
                <HandDrawnCircle color={current.markerColor} activeKey="circle-math" />
                <StepCalloutBadge step={current} />
              </>
            ) : null}
            <div className="grid grid-cols-1 gap-2 text-[12.5px] sm:grid-cols-3">
              <div>
                <div className="text-[12px] text-[#5e7c8f]">{s.subtotal}</div>
                <div className="font-mono font-semibold text-[#071924] tabular-nums">
                  4 681 000.00 ₸
                </div>
              </div>
              <div>
                <div className="text-[12px] text-[#5e7c8f]">{s.vat12}</div>
                <div className="font-mono font-semibold text-[#071924] tabular-nums">
                  561 720.00 ₸
                </div>
              </div>
              <div className="sm:text-right">
                <div className="text-[12px] text-[#5e7c8f]">{s.total}</div>
                <div className="font-mono font-bold text-[#047857] tabular-nums">
                  5 242 720.00 ₸
                </div>
              </div>
            </div>
          </button>

          {/* Bottom Audit Gate Verdict Strip — Zone: "verdict" */}
          <button
            type="button"
            onClick={() => setActiveStep("verdict")}
            data-active-circle={activeStep === "verdict" ? "verdict" : undefined}
            className={`relative mt-3.5 flex w-full items-center justify-between gap-2 rounded-xl border px-3 py-2.5 text-left transition-colors ${
              activeStep === "verdict"
                ? "border-[#fcd34d] bg-[#fffbeb]"
                : "border-[#fde68a]/80 bg-[#fffdf5] hover:border-[#fbbf24]"
            }`}
          >
            {activeStep === "verdict" ? (
              <>
                <HandDrawnCircle color={current.markerColor} activeKey="circle-verdict" />
                <StepCalloutBadge step={current} />
              </>
            ) : null}
            <div className="flex min-w-0 items-center gap-2">
              <AlertTriangle className="h-4 w-4 shrink-0 text-[#d97706]" strokeWidth={2.2} />
              <div className="min-w-0">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-[#92400e]">
                  {s.verdictLabel}
                </div>
                <div className="truncate text-[13px] font-bold text-[#78350f]">
                  {s.verdictStatus}
                </div>
              </div>
            </div>
            <CheckCircle2
              className={`h-4 w-4 shrink-0 ${
                activeStep === "math" ? "text-[#059669]" : "text-[#d97706]/40"
              }`}
              strokeWidth={2}
              aria-hidden
            />
          </button>
        </div>

        {/* Dynamic Step Explanation Strip below the Invoice */}
        <div
          className="mt-3.5 rounded-2xl border bg-[var(--bg-elevated)]/90 px-4 py-3 text-left transition-colors"
          style={{ borderColor: current.markerColor }}
        >
          <div className="flex flex-wrap items-center gap-2">
            <span
              className="h-2.5 w-2.5 shrink-0 rounded-full"
              style={{ backgroundColor: current.markerColor }}
              aria-hidden
            />
            <span className="text-[14.5px] font-semibold text-[var(--ink)]">
              {current.noteTitle}
            </span>
          </div>
          <p className="mt-1 text-[13.5px] leading-relaxed text-[var(--ink-secondary)]">
            {current.noteDetail}
          </p>
        </div>
      </div>
    </div>
  );
}
