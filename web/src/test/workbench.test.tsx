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

  it("explains VAT mismatch, date order, guardrail findings, and scanned PDFs in plain language", () => {
    // 1. VAT_MISMATCH structured discrepancy with monetary delta
    const vatDoc = makeDetail({
      validation_summary: {
        is_valid: false,
        discrepancy_count: 1,
        human_readable:
          "Invoice ESF-2: INVALID (1 issues)\n- [ERROR] VAT_MISMATCH (vat_amount): VAT amount does not match mode 'standard_12' [expected=416040.00, actual=423540.00]",
        discrepancies: [
          {
            code: "VAT_MISMATCH",
            severity: "error",
            field: "vat_amount",
            message: "VAT amount does not match mode 'standard_12'",
            expected: "416040.00",
            actual: "423540.00",
          },
        ],
      },
    });
    const { rerender } = render(
      <DocumentInspector
        doc={vatDoc}
        activeTab="audit"
        onTabChange={vi.fn()}
        onUpdated={vi.fn()}
        onRequestUpload={vi.fn()}
        retryBusy={false}
      />,
    );
    expect(screen.getByText("VAT amount mismatch")).toBeInTheDocument();
    expect(screen.getByText(/\+7\s500\.00\sKZT/)).toBeInTheDocument();
    expect(screen.getByText(/Technical details/i)).toBeInTheDocument();

    // 2. DATE_ORDER_INVALID parsed cleanly from legacy human_readable string
    rerender(
      <DocumentInspector
        doc={makeDetail({
          validation_summary: {
            is_valid: false,
            discrepancy_count: 1,
            human_readable:
              "Invoice KZ_INV_050: INVALID (1 issues)\n- [ERROR] DATE_ORDER_INVALID (due_date): Due date must not be earlier than invoice date [expected=>= 2026-11-16, actual=2026-11-08]",
          },
        })}
        activeTab="audit"
        onTabChange={vi.fn()}
        onUpdated={vi.fn()}
        onRequestUpload={vi.fn()}
        retryBusy={false}
      />,
    );
    expect(
      screen.getByText("Payment due date is earlier than invoice date"),
    ).toBeInTheDocument();
    expect(screen.getByText(/8 days before the invoice was issued/i)).toBeInTheDocument();

    // 3. Guardrail quarantine explains prompt injection rules clearly
    rerender(
      <DocumentInspector
        doc={makeDetail({
          status: "quarantined",
          guardrail: {
            is_safe: false,
            risk_level: "high",
            findings: ["ignore_previous_en", "zero_total_en"],
          },
          validation_summary: null,
          extracted: null,
        })}
        activeTab="audit"
        onTabChange={vi.fn()}
        onUpdated={vi.fn()}
        onRequestUpload={vi.fn()}
        retryBusy={false}
      />,
    );
    expect(screen.getByText("Document blocked for security")).toBeInTheDocument();
    expect(screen.getByText(/Instruction override attempt/)).toBeInTheDocument();
    expect(screen.getByText(/Amount tampering attempt/)).toBeInTheDocument();
    expect(screen.getByText("Technical rule IDs")).toBeInTheDocument();

    // 4. Scanned PDF explains OCR clearly without jargon
    rerender(
      <DocumentInspector
        doc={makeDetail({
          status: "scanned_needs_ocr",
          is_scanned_likely: true,
          guardrail: { is_safe: null, risk_level: null, findings: [] },
          validation_summary: null,
          extracted: null,
        })}
        activeTab="audit"
        onTabChange={vi.fn()}
        onUpdated={vi.fn()}
        onRequestUpload={vi.fn()}
        retryBusy={false}
      />,
    );
    expect(screen.getByText("Scanned document requires OCR")).toBeInTheDocument();
  });
});
