export interface HealthResponse {
  status: string;
  provider: string;
  model: string;
  app_env: string;
}

export interface MetricsSummary {
  total_documents: number;
  by_status: Record<string, number>;
  by_document_type: Record<string, number>;
  by_review_status: Record<string, number>;
  by_human_decision: Record<string, number>;
  auto_accept_rate: number;
  validation_pass_rate: number;
  avg_llm_latency_ms: number | null;
  avg_ocr_latency_ms: number | null;
  total_estimated_cost_usd: number;
}

export interface DocumentSummary {
  document_id: string;
  filename: string;
  content_sha256: string;
  status: string;
  document_type: string | null;
  review_status: string | null;
  human_review_decision: string | null;
  reviewed_by: string | null;
  reviewed_at: string | null;
  invoice_number: string | null;
  invoice_date: string | null;
  currency: string | null;
  supplier_name: string | null;
  total_amount: string | null;
  is_valid: boolean | null;
  created_at: string;
  updated_at: string;
}

export interface DocumentListResponse {
  total: number;
  limit: number;
  offset: number;
  items: DocumentSummary[];
}

export interface ExtractionRun {
  provider: string;
  model: string;
  latency_ms: number;
  prompt_tokens: number;
  completion_tokens: number;
  estimated_cost_usd: number;
  attempts: number;
  run_version: number;
  pipeline_version: string;
  is_current: boolean;
  ocr_engine: string | null;
  ocr_dpi: number | null;
  ocr_latency_ms: number | null;
  ocr_avg_confidence: number | null;
  created_at: string;
}

export interface DocumentDetail {
  document_id: string;
  filename: string;
  content_sha256: string;
  status: string;
  document_type: string | null;
  review_status: string | null;
  human_review_decision: string | null;
  reviewed_by: string | null;
  reviewed_at: string | null;
  review_notes: string | null;
  human_overrides: Record<string, unknown> | null;
  page_count: number;
  is_scanned_likely: boolean;
  ocr_applied: boolean;
  guardrail: {
    is_safe: boolean;
    risk_level: string;
    findings: string[];
  };
  pii_counts: Record<string, number>;
  extracted: Record<string, unknown> | null;
  evidence: Record<string, unknown> | null;
  validation_summary: {
    is_valid: boolean;
    discrepancy_count: number;
    human_readable: string;
  } | null;
  extraction_runs: ExtractionRun[];
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface QACitation {
  chunk_index: number;
  page_number: number;
  section_heading: string | null;
  quote: string;
  rrf_score: number;
  vector_score: number | null;
  lexical_score: number | null;
}

export interface ContractQAResponse {
  document_id: string;
  question: string;
  answered: boolean;
  answer: string;
  citations: QACitation[];
  retrieval_mode: string;
  model: string;
  latency_ms: number;
  grounding_verified: boolean;
}

export interface SeedDemoResponse {
  seeded: Array<{
    filename: string;
    scenario: string;
    document_id: string;
    status: string;
    idempotent_replay: boolean;
  }>;
  total: number;
}

const API_BASE = "/api";

async function parseJson<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = res.statusText || `HTTP ${res.status}`;
    try {
      const body = await res.json();
      if (body && typeof body.detail === "string") {
        detail = body.detail;
      }
    } catch {
      // keep fallback detail
    }
    throw new Error(detail);
  }
  return (await res.json()) as T;
}

export async function getHealth(): Promise<HealthResponse> {
  const res = await fetch(`${API_BASE}/health`, { cache: "no-store" });
  return parseJson<HealthResponse>(res);
}

export async function getMetricsSummary(): Promise<MetricsSummary> {
  const res = await fetch(`${API_BASE}/metrics/summary`, { cache: "no-store" });
  return parseJson<MetricsSummary>(res);
}

export async function listDocuments(filters?: {
  status?: string;
  document_type?: string;
  review_status?: string;
  limit?: number;
}): Promise<DocumentListResponse> {
  const params = new URLSearchParams();
  params.set("limit", String(filters?.limit ?? 50));
  if (filters?.status) params.set("status", filters.status);
  if (filters?.document_type) params.set("document_type", filters.document_type);
  if (filters?.review_status) params.set("review_status", filters.review_status);
  const res = await fetch(`${API_BASE}/documents?${params.toString()}`, { cache: "no-store" });
  return parseJson<DocumentListResponse>(res);
}

export async function getDocumentDetail(documentId: string): Promise<DocumentDetail> {
  const res = await fetch(`${API_BASE}/documents/${encodeURIComponent(documentId)}`, {
    cache: "no-store",
  });
  return parseJson<DocumentDetail>(res);
}

export async function uploadPdfDocument(file: File): Promise<{
  document_id: string;
  status: string;
  idempotent_replay: boolean;
}> {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(`${API_BASE}/documents?sync=true&retry=true`, {
    method: "POST",
    body: form,
  });
  return parseJson(res);
}

export async function seedDemoDocuments(): Promise<SeedDemoResponse> {
  const res = await fetch(`${API_BASE}/demo/seed`, { method: "POST" });
  return parseJson<SeedDemoResponse>(res);
}

export async function submitReview(
  documentId: string,
  payload: {
    decision: "approved" | "edited" | "rejected";
    reviewer: string;
    notes?: string;
    overrides?: Record<string, string | null>;
  },
): Promise<DocumentDetail> {
  const res = await fetch(`${API_BASE}/documents/${encodeURIComponent(documentId)}/review`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return parseJson<DocumentDetail>(res);
}

export async function askDocumentQA(
  documentId: string,
  question: string,
  topK = 5,
): Promise<ContractQAResponse> {
  const res = await fetch(`${API_BASE}/documents/${encodeURIComponent(documentId)}/qa`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, top_k: topK }),
  });
  return parseJson<ContractQAResponse>(res);
}
