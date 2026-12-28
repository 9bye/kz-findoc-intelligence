"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Database, FileUp, RefreshCw, ShieldCheck, Sparkles } from "lucide-react";
import {
  getDocumentDetail,
  getHealth,
  getMetricsSummary,
  listDocuments,
  seedDemoDocuments,
  uploadPdfDocument,
  type DocumentDetail,
  type DocumentSummary,
  type HealthResponse,
  type MetricsSummary,
} from "@/lib/api";
import { Badge } from "@/components/Badge";
import { DocumentInspector } from "@/components/DocumentInspector";

export default function HomePage() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [metrics, setMetrics] = useState<MetricsSummary | null>(null);
  const [docs, setDocs] = useState<DocumentSummary[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [selectedDoc, setSelectedDoc] = useState<DocumentDetail | null>(null);
  const [statusFilter, setStatusFilter] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [busy, setBusy] = useState(false);
  const [banner, setBanner] = useState<{ kind: "ok" | "err"; text: string } | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const refresh = useCallback(
    async (preferId?: string) => {
      try {
        const [h, m, list] = await Promise.all([
          getHealth(),
          getMetricsSummary(),
          listDocuments({
            status: statusFilter || undefined,
            document_type: typeFilter || undefined,
            limit: 50,
          }),
        ]);
        setHealth(h);
        setMetrics(m);
        setDocs(list.items);
        const target = preferId ?? selectedId ?? list.items[0]?.document_id ?? null;
        if (target) {
          setSelectedId(target);
          try {
            const detail = await getDocumentDetail(target);
            setSelectedDoc(detail);
          } catch {
            setSelectedDoc(null);
          }
        }
      } catch (err) {
        setBanner({
          kind: "err",
          text: err instanceof Error ? err.message : "Failed to load API state.",
        });
      }
    },
    [selectedId, statusFilter, typeFilter],
  );

  useEffect(() => {
    void refresh();
  }, [refresh]);

  async function handleSelect(id: string) {
    setSelectedId(id);
    try {
      const detail = await getDocumentDetail(id);
      setSelectedDoc(detail);
    } catch (err) {
      setBanner({
        kind: "err",
        text: err instanceof Error ? err.message : "Failed to load document.",
      });
    }
  }

  async function handleSeedDemo() {
    setBusy(true);
    setBanner(null);
    try {
      const res = await seedDemoDocuments();
      const firstId = res.seeded[0]?.document_id;
      setBanner({
        kind: "ok",
        text: `Seeded ${res.total} synthetic KZ demo PDFs (idempotent).`,
      });
      await refresh(firstId);
    } catch (err) {
      setBanner({
        kind: "err",
        text: err instanceof Error ? err.message : "Failed to seed demo documents.",
      });
    } finally {
      setBusy(false);
    }
  }

  async function handleUpload(file: File | null) {
    if (!file) return;
    if (file.size > 4 * 1024 * 1024) {
      setBanner({
        kind: "err",
        text: "File exceeds 4 MB Vercel Function upload limit.",
      });
      return;
    }
    setBusy(true);
    setBanner(null);
    try {
      const uploaded = await uploadPdfDocument(file);
      setBanner({
        kind: "ok",
        text: uploaded.idempotent_replay
          ? `Idempotent replay: ${file.name} (${uploaded.status})`
          : `Processed ${file.name} → ${uploaded.status}`,
      });
      await refresh(uploaded.document_id);
    } catch (err) {
      setBanner({
        kind: "err",
        text: err instanceof Error ? err.message : "Upload failed.",
      });
    } finally {
      setBusy(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-[1440px] flex-col gap-4 p-4 sm:p-6">
      {/* Header */}
      <header className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-800 bg-slate-900/75 p-4 backdrop-blur">
        <div>
          <div className="flex items-center gap-2">
            <span className="inline-flex h-7 w-7 items-center justify-center rounded-lg bg-teal-500/20 text-xs font-bold text-teal-300 ring-1 ring-teal-500/40">
              KZ
            </span>
            <h1 className="text-lg font-bold tracking-tight text-white">
              KZ FinDoc Intelligence
            </h1>
            {health ? (
              <span className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 font-mono text-[11px] text-emerald-300">
                ● {health.provider} · {health.model}
              </span>
            ) : (
              <span className="rounded-full border border-slate-700 bg-slate-800 px-2.5 py-0.5 text-[11px] text-slate-400">
                connecting...
              </span>
            )}
          </div>
          <p className="mt-1 text-xs text-slate-400">
            Invoice &amp; Contract Compliance Engine · BIN/IBAN/VAT · HITL Audit · Hybrid RAG
            (Neon pgvector + Gemini API)
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={handleSeedDemo}
            disabled={busy}
            className="inline-flex items-center gap-1.5 rounded-lg border border-teal-500/40 bg-teal-500/15 px-3 py-2 text-xs font-semibold text-teal-200 transition hover:bg-teal-500/25 disabled:opacity-50"
          >
            <Sparkles className="h-3.5 w-3.5" />
            Seed 3 KZ Demo Docs
          </button>

          <input
            ref={fileInputRef}
            type="file"
            accept="application/pdf"
            className="hidden"
            onChange={(e) => void handleUpload(e.target.files?.[0] ?? null)}
          />
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            disabled={busy}
            className="inline-flex items-center gap-1.5 rounded-lg bg-teal-600 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-teal-500 disabled:opacity-50"
          >
            <FileUp className="h-3.5 w-3.5" />
            {busy ? "Processing..." : "Upload PDF (≤ 4 MB)"}
          </button>

          <button
            type="button"
            onClick={() => void refresh()}
            className="inline-flex items-center rounded-lg border border-slate-700 bg-slate-800/80 p-2 text-slate-300 transition hover:text-white"
            aria-label="Refresh"
          >
            <RefreshCw className="h-4 w-4" />
          </button>
        </div>
      </header>

      {/* Privacy Notice */}
      <div className="flex flex-wrap items-center gap-2 rounded-xl border border-indigo-500/25 bg-indigo-500/10 px-4 py-2 text-xs text-indigo-200">
        <ShieldCheck className="h-4 w-4 shrink-0 text-indigo-300" />
        <span>
          <strong>Public Demo (Gemini Free Tier):</strong> Do not upload confidential production
          data. PII masking automatically redacts KZ BIN/IIN, IBAN, phone, and email before LLM &amp;
          RAG embedding calls.
        </span>
      </div>

      {banner && (
        <div
          className={`rounded-xl border px-4 py-2 text-xs ${
            banner.kind === "ok"
              ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-200"
              : "border-rose-500/30 bg-rose-500/10 text-rose-200"
          }`}
        >
          {banner.text}
        </div>
      )}

      {/* KPI Strip */}
      <section className="grid grid-cols-2 gap-3 sm:grid-cols-5">
        {[
          ["Total Docs", metrics ? String(metrics.total_documents) : "—"],
          ["Processed", metrics ? String(metrics.by_status.processed ?? 0) : "—"],
          [
            "Auto-Accepted",
            metrics ? `${Math.round((metrics.auto_accept_rate ?? 0) * 100)}%` : "—",
          ],
          [
            "Validation Pass",
            metrics ? `${Math.round((metrics.validation_pass_rate ?? 0) * 100)}%` : "—",
          ],
          [
            "Avg Latency",
            metrics?.avg_llm_latency_ms
              ? `${(metrics.avg_llm_latency_ms / 1000).toFixed(1)} s`
              : "—",
          ],
        ].map(([label, val]) => (
          <div
            key={label}
            className="rounded-xl border border-slate-800 bg-slate-900/65 px-4 py-3"
          >
            <div className="text-[11px] uppercase tracking-wider text-slate-400">{label}</div>
            <div className="mt-1 font-mono text-xl font-bold text-white">{val}</div>
          </div>
        ))}
      </section>

      {/* Main Split Workspace */}
      <section className="grid flex-1 grid-cols-1 gap-4 lg:grid-cols-12">
        {/* Left Queue */}
        <div className="flex flex-col rounded-2xl border border-slate-800 bg-slate-900/70 lg:col-span-4">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 p-3">
            <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-200">
              <Database className="h-3.5 w-3.5 text-teal-400" />
              Documents ({docs.length})
            </span>
            <div className="flex gap-1.5">
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="rounded-md border border-slate-700 bg-slate-950 px-2 py-1 text-[11px] text-slate-300"
              >
                <option value="">All status</option>
                <option value="processed">processed</option>
                <option value="quarantined">quarantined</option>
                <option value="failed">failed</option>
                <option value="scanned_needs_ocr">scanned_needs_ocr</option>
              </select>
              <select
                value={typeFilter}
                onChange={(e) => setTypeFilter(e.target.value)}
                className="rounded-md border border-slate-700 bg-slate-950 px-2 py-1 text-[11px] text-slate-300"
              >
                <option value="">All types</option>
                <option value="invoice">invoice</option>
                <option value="contract">contract</option>
                <option value="act">act</option>
              </select>
            </div>
          </div>

          <div className="flex-1 divide-y divide-slate-800/70 overflow-y-auto">
            {docs.length === 0 ? (
              <div className="p-6 text-center text-xs text-slate-400">
                No documents yet. Click <strong>Seed 3 KZ Demo Docs</strong> or upload a PDF.
              </div>
            ) : (
              docs.map((item) => (
                <button
                  key={item.document_id}
                  type="button"
                  onClick={() => void handleSelect(item.document_id)}
                  className={`block w-full p-3 text-left transition ${
                    selectedId === item.document_id
                      ? "bg-teal-500/10 ring-1 ring-inset ring-teal-500/30"
                      : "hover:bg-slate-800/50"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-xs font-semibold text-white">
                      {item.filename}
                    </span>
                    <span className="shrink-0 font-mono text-[11px] text-slate-300">
                      {item.total_amount ? `${item.total_amount} ${item.currency ?? ""}` : "—"}
                    </span>
                  </div>
                  <div className="mt-1.5 flex flex-wrap gap-1">
                    <Badge value={item.status} />
                    {item.document_type ? <Badge value={item.document_type} /> : null}
                    {item.review_status ? <Badge value={item.review_status} /> : null}
                  </div>
                </button>
              ))
            )}
          </div>
        </div>

        {/* Right Inspector */}
        <div className="min-h-[520px] lg:col-span-8">
          {selectedDoc ? (
            <DocumentInspector
              doc={selectedDoc}
              onUpdated={(updated) => {
                setSelectedDoc(updated);
                void refresh(updated.document_id);
              }}
            />
          ) : (
            <div className="flex h-full items-center justify-center rounded-2xl border border-dashed border-slate-800 bg-slate-900/40 p-8 text-center text-sm text-slate-400">
              Select a document on the left, click <strong>Seed 3 KZ Demo Docs</strong>, or upload
              a PDF to inspect compliance, HITL review, and grounded Hybrid RAG Q&amp;A.
            </div>
          )}
        </div>
      </section>
    </main>
  );
}
