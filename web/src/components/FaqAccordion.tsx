"use client";

import { useState } from "react";
import { ChevronDown } from "lucide-react";

export interface FaqItem {
  q: string;
  a: string;
}

export function FaqAccordion({
  items,
  ariaLabel,
}: {
  items: FaqItem[];
  ariaLabel?: string;
}) {
  const [openIndex, setOpenIndex] = useState<number | null>(0);

  return (
    <div className="space-y-3" aria-label={ariaLabel}>
      {items.map((item, idx) => {
        const isOpen = openIndex === idx;
        const panelId = `faq-panel-${idx}`;
        const buttonId = `faq-button-${idx}`;
        return (
          <div
            key={item.q}
            className={`surface-card overflow-hidden rounded-2xl transition-colors duration-150 ${
              isOpen ? "border-[var(--accent)]/55" : "hover:border-[var(--border-strong)]"
            }`}
          >
            <button
              id={buttonId}
              type="button"
              aria-expanded={isOpen}
              aria-controls={panelId}
              onClick={() => setOpenIndex((prev) => (prev === idx ? null : idx))}
              className="flex w-full items-center justify-between gap-4 px-5 py-4 text-left sm:px-6 sm:py-5"
            >
              <span className="text-[15px] font-semibold leading-snug text-[var(--ink)] sm:text-[16px]">
                {item.q}
              </span>
              <span
                className={`inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full border transition-all duration-200 ${
                  isOpen
                    ? "rotate-180 border-[var(--accent)]/40 bg-[var(--accent-wash)] text-[var(--accent-ink)]"
                    : "border-[var(--border)] bg-[var(--bg-subtle)] text-[var(--ink-muted)]"
                }`}
                aria-hidden
              >
                <ChevronDown className="h-4 w-4" strokeWidth={2} />
              </span>
            </button>

            {isOpen ? (
              <div
                id={panelId}
                role="region"
                aria-labelledby={buttonId}
                className="border-t border-[var(--border)] bg-[var(--bg-subtle)]/40 px-5 py-4 sm:px-6 sm:py-5"
              >
                <p className="text-[14px] leading-relaxed text-[var(--ink-secondary)]">{item.a}</p>
              </div>
            ) : null}
          </div>
        );
      })}
    </div>
  );
}
