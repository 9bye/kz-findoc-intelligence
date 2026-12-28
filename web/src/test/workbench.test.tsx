import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import HomePage from "@/app/page";
import { DocumentInspector } from "@/components/DocumentInspector";
import { PipelineRibbon } from "@/components/PipelineRibbon";
import type { DocumentDetail, DocumentSummary } from "@/lib/api";

function makeSummary(overrides: Partial<DocumentSummary> = {}): DocumentSummary {
  return {
    document_id: "doc-1",
    filename: "KZ_INV_050.pdf",
    content_sha256: "a".repeat(64),
    status: "processed",
    document_type: "invoice",
    review_status: "rejected",
    human_review_decision: null,
    reviewed_by: null,
    reviewed_at: null,
    invoice_number: "ЭСФ-2026-0050",
    invoice_date: "2026-11-16",
    currency: "KZT",
    supplier_name: "ТОО Астана Дата Лаб",
    total_amount: "5242720.00",
    is_valid: false,
    created_at: "2026-12-28T14:22:54Z",
    updated_at: "2026-12-28T14:22:59Z",
    ...overrides,
  };
}

function makeDetail(overrides: Partial<DocumentDetail> = {}): DocumentDetail {
  return {
    document_id: "doc-1",
    filename: "KZ_INV_050.pdf",
    content_sha256: "a".repeat(64),
    status: "processed",
    document_type: "invoice",
    review_status: "rejected",
    human_review_decision: null,
    reviewed_by: null,
    reviewed_at: null,
    review_notes: null,
    human_overrides: null,
    page_count: 1,
    is_scanned_likely: false,
    ocr_applied: false,
    guardrail: { is_safe: null, risk_level: null, findings: [] },
    pii_counts: { KZ_BIN_IIN: 2 },
    extracted: {
      invoice_number: "ЭСФ-2026-0050",
      invoice_date: "2026-11-16",
      delivery_date: "2026-11-14",
      due_date: "2026-11-08",
      currency: "KZT",
      subtotal: "100000.00",
      vat_mode: "standard_16",
      vat_amount: "16000.00",
      total_amount: "116000.00",
    },
    evidence: {
      total_amount: {
        field_name: "total_amount",
        source_page: 1,
        source_text: "Итого: 116000.00 KZT",
        extraction_method: "llm",
        review_status: "auto_accepted",
      },
    },
    validation_summary: {
      is_valid: false,
      discrepancy_count: 1,
      human_readable: "Invoice ЭСФ-2026-0050: INVALID (1 issues)",
    },
    extraction_runs: [],
    error_message: null,
    created_at: "2026-12-28T14:22:54Z",
    updated_at: "2026-12-28T14:22:59Z",
    ...overrides,
  };
}

describe("KZ FinDoc workbench UI", () => {
  const fetchMock = vi.fn<typeof fetch>();

  beforeEach(() => {
    vi.stubGlobal("fetch", fetchMock);
    fetchMock.mockReset();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("shows Not run on PipelineRibbon when guardrail.is_safe is null", () => {
    render(<PipelineRibbon doc={makeDetail()} />);
    expect(screen.getByText("Not run")).toBeInTheDocument();
  });

  it("renders review_status badges, dates, 16% VAT, no false quarantine, review validation, and delete", async () => {
    const onDeleted = vi.fn();
    fetchMock.mockResolvedValue(new Response(null, { status: 204 }));

    render(
      <DocumentInspector
        doc={makeDetail()}
        activeTab="audit"
        onTabChange={vi.fn()}
        onUpdated={vi.fn()}
        onDeleted={onDeleted}
        onRequestUpload={vi.fn()}
        retryBusy={false}
      />,
    );

    expect(screen.getByText("Auto-accepted")).toBeInTheDocument();
    expect(screen.getByText("Standard 16%")).toBeInTheDocument();
    expect(screen.getByText("2026-11-14")).toBeInTheDocument();
    expect(screen.getByText("2026-11-08")).toBeInTheDocument();
    expect(screen.queryByText(/Guardrail quarantine/i)).not.toBeInTheDocument();

    // Two-step delete calls DELETE /api/documents/doc-1
    fireEvent.click(screen.getByLabelText("Delete document"));
    fireEvent.click(screen.getByRole("button", { name: "Confirm delete" }));

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith("/api/documents/doc-1", { method: "DELETE" });
      expect(onDeleted).toHaveBeenCalledWith("doc-1", "KZ_INV_050.pdf");
    });

    // Empty override total shows client validation error without calling PATCH
    fetchMock.mockClear();
    render(
      <DocumentInspector
        doc={makeDetail()}
        activeTab="review"
        onTabChange={vi.fn()}
        onUpdated={vi.fn()}
        onRequestUpload={vi.fn()}
        retryBusy={false}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Override total" }));
    fireEvent.click(screen.getByRole("button", { name: "Save audit decision" }));
    expect(
      screen.getByText("Enter an override total amount before saving an edited decision."),
    ).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("does not trigger list/health refetch loop on rapid document switching and renders Discrepancy badge", async () => {
    const doc1 = makeSummary({ document_id: "doc-1", filename: "first.pdf", is_valid: false });
    const doc2 = makeSummary({ document_id: "doc-2", filename: "second.pdf", is_valid: true });

    fetchMock.mockImplementation(async (input) => {
      const url = String(input);
      if (url === "/api/health") {
        return Response.json({
          status: "ok",
          provider: "openai",
          model: "gemini-3.5-flash-lite",
          app_env: "production",
        });
      }
      if (url === "/api/metrics/summary") {
        return Response.json({
          total_documents: 2,
          by_status: { processed: 2 },
          by_document_type: { invoice: 2 },
          by_review_status: {},
          by_human_decision: {},
          auto_accept_rate: 0.5,
          validation_pass_rate: 0.5,
          avg_llm_latency_ms: 1500,
          avg_ocr_latency_ms: null,
          total_estimated_cost_usd: 0,
        });
      }
      if (url.startsWith("/api/documents?")) {
        return Response.json({ total: 2, items: [doc1, doc2] });
      }
      if (url === "/api/documents/doc-1") {
        return Response.json(makeDetail({ document_id: "doc-1", filename: "first.pdf" }));
      }
      if (url === "/api/documents/doc-2") {
        return Response.json(
          makeDetail({
            document_id: "doc-2",
            filename: "second.pdf",
            review_status: "auto_accepted",
            validation_summary: { is_valid: true, discrepancy_count: 0, human_readable: "VALID" },
          }),
        );
      }
      return new Response(null, { status: 404 });
    });

    render(<HomePage />);

    await waitFor(() => {
      expect(screen.getByText("Discrepancy")).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /first\.pdf/i })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /second\.pdf/i })).toBeInTheDocument();
    });

    // Rapidly switch between documents
    fireEvent.click(screen.getByRole("button", { name: /second\.pdf/i }));
    fireEvent.click(screen.getByRole("button", { name: /first\.pdf/i }));
    fireEvent.click(screen.getByRole("button", { name: /second\.pdf/i }));

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "second.pdf" })).toBeInTheDocument();
    });

    const healthCalls = fetchMock.mock.calls.filter(([u]) => String(u) === "/api/health");
    const listCalls = fetchMock.mock.calls.filter(([u]) => String(u).startsWith("/api/documents?"));
    expect(healthCalls).toHaveLength(1);
    expect(listCalls).toHaveLength(1);
  });
});
