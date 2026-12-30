"use client";

import { useId } from "react";

export function TelegramIcon({ className = "h-4 w-4" }: { className?: string }) {
  const gradId = `tg-grad-${useId().replace(/[^a-zA-Z0-9_-]/g, "")}`;
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden="true">
      <defs>
        <linearGradient id={gradId} x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#37AEE2" />
          <stop offset="100%" stopColor="#1E96C8" />
        </linearGradient>
      </defs>
      <circle cx="12" cy="12" r="12" fill={`url(#${gradId})`} />
      <path
        d="M17.47 7.36c.22-.92-.34-1.28-.96-1.05L5.32 10.62c-.76.3-.75.73-.13.92l2.86.89 6.64-4.19c.31-.19.6-.09.36.12l-5.38 4.86-.2 2.97c.3 0 .43-.14.59-.3l1.43-1.39 2.97 2.19c.55.3.94.15 1.08-.51l1.93-8.82Z"
        fill="#ffffff"
      />
    </svg>
  );
}
