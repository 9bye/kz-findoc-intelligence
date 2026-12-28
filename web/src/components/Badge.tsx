const STYLES: Record<string, string> = {
  processed: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  auto_accepted: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  approved: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  edited: "bg-sky-500/15 text-sky-300 border-sky-500/30",
  needs_review: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  ambiguous: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  quarantined: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  scanned_needs_ocr: "bg-sky-500/15 text-sky-300 border-sky-500/30",
  failed: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  rejected: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  pending: "bg-slate-500/15 text-slate-300 border-slate-500/30",
  processing: "bg-indigo-500/15 text-indigo-300 border-indigo-500/30",
  invoice: "bg-teal-500/15 text-teal-300 border-teal-500/30",
  contract: "bg-indigo-500/15 text-indigo-300 border-indigo-500/30",
  act: "bg-violet-500/15 text-violet-300 border-violet-500/30",
};

export function Badge({ value, label }: { value: string | null | undefined; label?: string }) {
  const key = value || "unknown";
  const cls = STYLES[key] ?? "bg-slate-500/15 text-slate-300 border-slate-500/30";
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium ${cls}`}
    >
      {label ? <span className="opacity-70">{label}:</span> : null}
      <span>{value || "—"}</span>
    </span>
  );
}
