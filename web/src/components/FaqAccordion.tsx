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
    <div
      className="divide-y divide-[var(--border)] border-y border-[var(--border)]"
      aria-label={ariaLabel}
    >
      {items.map((item, idx) => {
        const isOpen = openIndex === idx;
        const panelId = `faq-panel-${idx}`;
        const buttonId = `faq-button-${idx}`;
        return (
          <div key={item.q}>
            <button
              id={buttonId}
              type="button"
              aria-expanded={isOpen}
              aria-controls={panelId}
              onClick={() => setOpenIndex((prev) => (prev === idx ? null : idx))}
              className="flex w-full items-center justify-between gap-6 py-5 text-left transition-colors hover:text-[var(--accent-ink)]"
            >
              <span className="text-[15px] font-semibold leading-snug text-[var(--ink)] sm:text-[16px]">
                {item.q}
              </span>
              <ChevronDown
                className={`h-4 w-4 shrink-0 text-[var(--ink-muted)] transition-transform duration-200 ${
                  isOpen ? "rotate-180 text-[var(--accent-ink)]" : ""
                }`}
                strokeWidth={2}
                aria-hidden
              />
            </button>

            {isOpen ? (
              <div
                id={panelId}
                role="region"
                aria-labelledby={buttonId}
                className="pb-5 pr-8"
              >
                <p className="max-w-[66ch] text-[14px] leading-relaxed text-[var(--ink-secondary)]">
                  {item.a}
                </p>
              </div>
            ) : null}
          </div>
        );
      })}
    </div>
  );
}
