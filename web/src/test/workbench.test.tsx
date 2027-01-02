import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import LandingPage from "@/app/page";
import { WorkbenchClient } from "@/components/WorkbenchClient";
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

function mockWorkbenchApi(
  fetchMock: ReturnType<typeof vi.fn<typeof fetch>>,
  doc1: DocumentSummary,
  doc2: DocumentSummary,
) {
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
      return Response.json(makeDetail({ document_id: "doc-1", filename: doc1.filename }));
    }
    if (url === "/api/documents/doc-2") {
      return Response.json(
        makeDetail({
          document_id: "doc-2",
          filename: doc2.filename,
          review_status: "auto_accepted",
          validation_summary: { is_valid: true, discrepancy_count: 0, human_readable: "VALID" },
        }),
      );
    }
    return new Response(null, { status: 404 });
  });
}

describe("KZ FinDoc workbench UI (RU / KK / EN)", () => {
  const fetchMock = vi.fn<typeof fetch>();

  beforeEach(() => {
    window.history.replaceState(null, "", "/");
    localStorage.clear();
    vi.stubGlobal("fetch", fetchMock);
    fetchMock.mockReset();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("shows Не запускалась on PipelineRibbon when guardrail.is_safe is null (RU default)", () => {
    render(<PipelineRibbon doc={makeDetail()} />);
    expect(screen.getByText("Не запускалась")).toBeInTheDocument();
  });

  it("renders Russian review_status badges, dates, 16% VAT, no false quarantine, review validation, and delete", async () => {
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

    expect(screen.getByText("Автопринято")).toBeInTheDocument();
    expect(screen.getAllByText("НДС 16%").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("2026-11-14")).toBeInTheDocument();
    expect(screen.getByText("2026-11-08")).toBeInTheDocument();
    expect(screen.queryByText(/заблокирован службой безопасности/i)).not.toBeInTheDocument();

    // Two-step delete calls DELETE /api/documents/doc-1
    fireEvent.click(screen.getByLabelText("Удалить документ"));
    fireEvent.click(screen.getByRole("button", { name: "Удалить" }));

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
    fireEvent.click(screen.getByRole("button", { name: "Изменить сумму" }));
    fireEvent.click(screen.getByRole("button", { name: "Сохранить решение" }));
    expect(
      screen.getByText("Укажите новую итоговую сумму перед сохранением исправления."),
    ).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("does not trigger list/health refetch loop on rapid document switching and renders Расхождение badge", async () => {
    const doc1 = makeSummary({ document_id: "doc-1", filename: "first.pdf", is_valid: false });
    const doc2 = makeSummary({ document_id: "doc-2", filename: "second.pdf", is_valid: true });
    mockWorkbenchApi(fetchMock, doc1, doc2);

    render(<WorkbenchClient />);

    await waitFor(() => {
      expect(screen.getByText("Расхождение")).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /first\.pdf/i })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /second\.pdf/i })).toBeInTheDocument();
    });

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

  it("switches languages cleanly between RU, KK, and EN and persists to localStorage", async () => {
    const doc1 = makeSummary({ document_id: "doc-1", filename: "first.pdf", is_valid: false });
    const doc2 = makeSummary({ document_id: "doc-2", filename: "second.pdf", is_valid: true });
    mockWorkbenchApi(fetchMock, doc1, doc2);

    render(<WorkbenchClient />);

    await waitFor(() => {
      expect(screen.getByPlaceholderText("Поиск документов")).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Загрузить PDF" })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "Қазақша" }));
    expect(screen.getByPlaceholderText("Құжаттарды іздеу")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "PDF жүктеу" })).toBeInTheDocument();
    expect(localStorage.getItem("kz-findoc-lang")).toBe("kk");
    expect(document.documentElement.lang).toBe("kk");

    fireEvent.click(screen.getByRole("button", { name: "English" }));
    expect(screen.getByPlaceholderText("Search documents")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Upload PDF" })).toBeInTheDocument();
    expect(localStorage.getItem("kz-findoc-lang")).toBe("en");
    expect(document.documentElement.lang).toBe("en");
  });

  it("explains VAT mismatch, date order, guardrail findings, and scanned PDFs in Russian", () => {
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
        locale="ru"
      />,
    );
    expect(screen.getByText("Ошибка суммы НДС")).toBeInTheDocument();
    expect(screen.getByText(/\+7\s500\.00\sKZT/)).toBeInTheDocument();
    expect(screen.getByText("Технические детали")).toBeInTheDocument();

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
        locale="ru"
      />,
    );
    expect(screen.getByText("Срок оплаты раньше даты счёта")).toBeInTheDocument();
    expect(screen.getByText(/на 8 дней раньше/i)).toBeInTheDocument();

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
        locale="ru"
      />,
    );
    expect(screen.getByText("Документ заблокирован службой безопасности")).toBeInTheDocument();
    expect(screen.getByText(/Попытка отменить инструкции ИИ/)).toBeInTheDocument();
    expect(screen.getByText(/Попытка подмены суммы/)).toBeInTheDocument();
    expect(screen.getByText("Технические коды правил")).toBeInTheDocument();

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
        locale="ru"
      />,
    );
    expect(screen.getByText("Отсканированный документ — нужен OCR")).toBeInTheDocument();
  });

  it("renders editorial landing page with live processed files links to /workspace and switches languages", async () => {
    const doc1 = makeSummary({ document_id: "doc-1", filename: "KZ_INV_050.pdf", is_valid: false });
    const doc2 = makeSummary({ document_id: "doc-2", filename: "KZ_INV_051.pdf", is_valid: true });
    mockWorkbenchApi(fetchMock, doc1, doc2);

    render(<LandingPage />);

    expect(
      screen.getByRole("heading", { name: "Аудит счетов и договоров Казахстана" }),
    ).toBeInTheDocument();
    const cta = screen.getByRole("link", { name: "Перейти к обработанным файлам" });
    expect(cta).toHaveAttribute("href", "/workspace");

    await waitFor(() => {
      const docLink = screen.getByRole("link", { name: /KZ_INV_050\.pdf/i });
      expect(docLink).toHaveAttribute("href", "/workspace?doc=doc-1");
    });

    // Interactive X-Ray scenario switcher updates live preview
    fireEvent.click(screen.getByRole("tab", { name: "Защита" }));
    expect(screen.getByText("Инъекция остановлена до ИИ")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Қазақша" }));
    expect(
      screen.getByRole("heading", { name: "Қазақстан шоттары мен шарттарының аудиті" }),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "English" }));
    expect(
      screen.getByRole("heading", { name: "Kazakhstan invoice & contract audit" }),
    ).toBeInTheDocument();
  });

  it("ignores stale Q&A response when switching documents while request is in flight", async () => {
    const doc1 = makeSummary({ document_id: "doc-1", filename: "first.pdf", is_valid: true });
    const doc2 = makeSummary({ document_id: "doc-2", filename: "second.pdf", is_valid: true });
    let resolveQa!: (res: Response) => void;
    const qaPromise = new Promise<Response>((resolve) => {
      resolveQa = resolve;
    });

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
          auto_accept_rate: 1,
          validation_pass_rate: 1,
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
        return Response.json(makeDetail({ document_id: "doc-2", filename: "second.pdf" }));
      }
      if (url === "/api/documents/doc-1/qa") {
        return qaPromise;
      }
      return new Response(null, { status: 404 });
    });

    render(<WorkbenchClient />);

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "first.pdf" })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("tab", { name: /Вопросы|Q&A/i }));
    fireEvent.change(screen.getByRole("textbox", { name: "Задать вопрос по документу" }), {
      target: { value: "Какая итоговая сумма?" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Спросить/i }));

    // Switch to doc-2 before doc-1 Q&A resolves
    fireEvent.click(screen.getByRole("button", { name: /second\.pdf/i }));
    await waitFor(() => {
      expect(screen.getByRole("heading", { name: "second.pdf" })).toBeInTheDocument();
    });

    resolveQa(
      Response.json({
        document_id: "doc-1",
        question: "Какая итоговая сумма?",
        answered: true,
        answer: "СЕКРЕТНЫЙ_ОТВЕТ_ДОКУМЕНТА_1",
        citations: [],
        retrieval_mode: "hybrid_pgvector",
        model: "gemini-3.5-flash-lite",
        latency_ms: 120,
        grounding_verified: true,
      }),
    );

    await Promise.resolve();
    expect(screen.queryByText("СЕКРЕТНЫЙ_ОТВЕТ_ДОКУМЕНТА_1")).not.toBeInTheDocument();
  });

  it("displays human_overrides total_amount and translates unknown vat_mode", () => {
    render(
      <DocumentInspector
        doc={makeDetail({
          human_review_decision: "edited",
          human_overrides: { total_amount: "999999.00" },
          extracted: {
            invoice_number: "ЭСФ-2026-0099",
            invoice_date: "2026-11-16",
            currency: "KZT",
            subtotal: "100000.00",
            vat_mode: "unknown",
            vat_amount: "0.00",
            total_amount: "116000.00",
          },
        })}
        activeTab="audit"
        onTabChange={vi.fn()}
        onUpdated={vi.fn()}
        onRequestUpload={vi.fn()}
        retryBusy={false}
        locale="ru"
      />,
    );

    expect(screen.getByText(/999\s999\.00\sKZT/)).toBeInTheDocument();
    expect(screen.getAllByText("Не указан").length).toBeGreaterThanOrEqual(1);
  });

  it("counts needs_review documents in actionableCount and shows review badge in sidebar", async () => {
    const docReview = makeSummary({
      document_id: "doc-1",
      filename: "review_me.pdf",
      status: "processed",
      is_valid: true,
      review_status: "needs_review",
      human_review_decision: null,
    });
    const docOk = makeSummary({
      document_id: "doc-2",
      filename: "ok_doc.pdf",
      status: "processed",
      is_valid: true,
      review_status: "auto_accepted",
      human_review_decision: null,
    });
    mockWorkbenchApi(fetchMock, docReview, docOk);

    render(<WorkbenchClient />);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /review_me\.pdf/i })).toBeInTheDocument();
      expect(screen.getByText("1 требуют внимания")).toBeInTheDocument();
      expect(screen.getAllByText("Нужна проверка").length).toBeGreaterThanOrEqual(1);
    });
  });

  it("explains VAT_RATE_DATE_MISMATCH warning in Russian", () => {
    render(
      <DocumentInspector
        doc={makeDetail({
          validation_summary: {
            is_valid: false,
            discrepancy_count: 1,
            human_readable: "INVALID",
            discrepancies: [
              {
                code: "VAT_RATE_DATE_MISMATCH",
                severity: "warning",
                field: "vat_mode",
                message: "Legacy VAT mode 'standard_12' used on or after 2026-01-01",
                expected: "standard_16 / included_16",
                actual: "standard_12",
              },
            ],
          },
        })}
        activeTab="audit"
        onTabChange={vi.fn()}
        onUpdated={vi.fn()}
        onRequestUpload={vi.fn()}
        retryBusy={false}
        locale="ru"
      />,
    );

    expect(
      screen.getByText("Ставка НДС может не соответствовать дате документа"),
    ).toBeInTheDocument();
  });

  it("shows warning-only discrepancies when is_valid is true", () => {
    render(
      <DocumentInspector
        doc={makeDetail({
          review_status: "needs_review",
          validation_summary: {
            is_valid: true,
            discrepancy_count: 1,
            human_readable: "Invoice ESF-1: VALID (1 warnings)",
            discrepancies: [
              {
                code: "DUPLICATE_DOCUMENT",
                severity: "warning",
                field: "invoice_number",
                message: "Duplicate invoice",
                expected: "unique",
                actual: "ESF-1",
              },
            ],
          },
        })}
        activeTab="audit"
        onTabChange={vi.fn()}
        onUpdated={vi.fn()}
        onRequestUpload={vi.fn()}
        retryBusy={false}
        locale="ru"
      />,
    );

    expect(screen.getByText("Проверка пройдена с предупреждениями")).toBeInTheDocument();
    expect(screen.getByText("Обнаружен дубликат документа")).toBeInTheDocument();
  });

  it("localizes landing hero chips and shows needs_review badge in recent ledger", async () => {
    const docReview = makeSummary({
      document_id: "doc-r",
      filename: "needs_check.pdf",
      status: "processed",
      is_valid: true,
      review_status: "needs_review",
      human_review_decision: null,
    });
    const docOk = makeSummary({
      document_id: "doc-ok",
      filename: "clean.pdf",
      status: "processed",
      is_valid: true,
      review_status: "auto_accepted",
      human_review_decision: null,
    });
    mockWorkbenchApi(fetchMock, docReview, docOk);

    render(<LandingPage />);

    await waitFor(() => {
      expect(screen.getByText("Нужна проверка")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "English" }));
    expect(screen.getByText("VAT 16% / 12% / 5% / 10%")).toBeInTheDocument();
    expect(screen.getByText("BIN mod-11")).toBeInTheDocument();
  });

  it("renders separate accepted documents and numbered pipeline tiles alongside trilingual FAQ", async () => {
    const doc1 = makeSummary({ document_id: "doc-1", filename: "KZ_INV_050.pdf", is_valid: false });
    const doc2 = makeSummary({ document_id: "doc-2", filename: "KZ_INV_051.pdf", is_valid: true });
    mockWorkbenchApi(fetchMock, doc1, doc2);

    render(<LandingPage />);

    expect(
      screen.getByRole("heading", { name: "Как устроена проверка документов" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "Какие документы принимаем" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "Как документ проходит проверку" }),
    ).toBeInTheDocument();
    expect(screen.getByText("№ 1 · Загрузка")).toBeInTheDocument();
    expect(screen.getByText("№ 5 · Отчёт")).toBeInTheDocument();
    expect(screen.queryByText("01")).not.toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "FAQ — всё, что важно знать" })).toBeInTheDocument();

    const firstFaqBtn = screen.getByRole("button", {
      name: "Какие документы и форматы поддерживаются?",
    });
    const secondFaqBtn = screen.getByRole("button", {
      name: "Почему проверке можно доверять — разве ИИ не ошибается в математике?",
    });
    expect(firstFaqBtn).toHaveAttribute("aria-expanded", "true");
    expect(secondFaqBtn).toHaveAttribute("aria-expanded", "false");

    fireEvent.click(secondFaqBtn);
    expect(secondFaqBtn).toHaveAttribute("aria-expanded", "true");
    expect(firstFaqBtn).toHaveAttribute("aria-expanded", "false");
    expect(screen.getByText(/ИИ здесь не считает и не выносит вердикт/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Қазақша" }));
    expect(screen.getByRole("heading", { name: "FAQ — маңызды жауаптар" })).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Қандай құжаттар мен форматтар қолдау көрсетіледі?" }),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "English" }));
    expect(screen.getByRole("heading", { name: "FAQ — what matters most" })).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Which documents and formats are supported?" }),
    ).toBeInTheDocument();
  });

  it("renders direct Telegram contact links with localized labels in RU, KK, and EN", () => {
    const doc1 = makeSummary({ document_id: "doc-1", filename: "KZ_INV_050.pdf", is_valid: false });
    const doc2 = makeSummary({ document_id: "doc-2", filename: "KZ_INV_051.pdf", is_valid: true });
    mockWorkbenchApi(fetchMock, doc1, doc2);

    render(<LandingPage />);

    const ruLinks = screen.getAllByRole("link", { name: /Связаться в Telegram/i });
    expect(ruLinks.length).toBeGreaterThanOrEqual(2);
    for (const link of ruLinks) {
      expect(link).toHaveAttribute("href", "https://t.me/rauanyan");
      expect(link).toHaveAttribute("target", "_blank");
      expect(link).toHaveAttribute("rel", "noreferrer");
    }

    fireEvent.click(screen.getByRole("button", { name: "Қазақша" }));
    expect(
      screen.getAllByRole("link", { name: /Telegram арқылы байланысу/i }).length,
    ).toBeGreaterThanOrEqual(2);

    fireEvent.click(screen.getByRole("button", { name: "English" }));
    expect(
      screen.getAllByRole("link", { name: /Contact on Telegram/i }).length,
    ).toBeGreaterThanOrEqual(2);
  });

  it("renders interactive single-document walkthrough for KZ_INV_050.pdf with contrasting hand-drawn step highlights", () => {
    const doc1 = makeSummary({ document_id: "doc-1", filename: "KZ_INV_050.pdf", is_valid: false });
    const doc2 = makeSummary({ document_id: "doc-2", filename: "KZ_INV_051.pdf", is_valid: true });
    mockWorkbenchApi(fetchMock, doc1, doc2);

    const { container } = render(<LandingPage />);

    expect(screen.getByText("KZ_INV_050.pdf")).toBeInTheDocument();
    expect(screen.getByText("ЭСФ-2026-0050")).toBeInTheDocument();
    expect(container.querySelector('[data-active-circle="dates"]')).toBeInTheDocument();
    expect(screen.getByText(/DATE_ORDER_INVALID/)).toBeInTheDocument();
    expect(screen.getAllByText("2026-11-08").length).toBeGreaterThanOrEqual(1);

    fireEvent.click(screen.getByRole("tab", { name: "1. Маскировка" }));
    expect(container.querySelector('[data-active-circle="pii"]')).toBeInTheDocument();
    expect(screen.getAllByText("[KZ_BIN_IIN_1]").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("[KZ_IBAN_1]")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "2. Суммы и НДС" }));
    expect(container.querySelector('[data-active-circle="math"]')).toBeInTheDocument();
    expect(screen.getAllByText(/4 681 000\.00/).length).toBeGreaterThanOrEqual(1);

    fireEvent.click(screen.getByRole("tab", { name: "4. Вердикт" }));
    expect(container.querySelector('[data-active-circle="verdict"]')).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Қазақша" }));
    expect(screen.getByRole("tab", { name: "1. Бүркемелеу" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "English" }));
    expect(screen.getByRole("tab", { name: "1. PII Mask" })).toBeInTheDocument();
  });

  it("renders clean Variant 1 empty workspace with a single upload button and no top-bar model badge", async () => {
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
          total_documents: 0,
          by_status: {},
          by_document_type: {},
          by_review_status: {},
          by_human_decision: {},
          auto_accept_rate: 0,
          validation_pass_rate: 0,
          avg_llm_latency_ms: null,
          avg_ocr_latency_ms: null,
          total_estimated_cost_usd: 0,
        });
      }
      if (url.startsWith("/api/documents?")) {
        return Response.json({ total: 0, items: [] });
      }
      return new Response(null, { status: 404 });
    });

    render(<WorkbenchClient />);

    await waitFor(() => {
      expect(screen.getByText("Загрузите первый PDF для аудита")).toBeInTheDocument();
      expect(screen.getByText("Загруженные файлы появятся здесь")).toBeInTheDocument();
    });

    expect(screen.getByRole("button", { name: "Выбрать PDF" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Загрузить PDF" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Загрузить PDF (до 4 МБ)" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Экспорт" })).not.toBeInTheDocument();
    expect(screen.queryByText("gemini-3.5-flash-lite")).not.toBeInTheDocument();
    expect(screen.queryByText("ЭСФ / Счета")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Защита ПДн" }));
    expect(screen.getByText("Защита персональных данных")).toBeInTheDocument();
    expect(screen.queryByText(/Gemini Free Tier/i)).not.toBeInTheDocument();
  });

  it("shows export dropdown with Excel and CSV links when documents are loaded", async () => {
    const doc1 = makeSummary({ document_id: "doc-1", filename: "first.pdf", is_valid: true });
    const doc2 = makeSummary({ document_id: "doc-2", filename: "second.pdf", is_valid: false });
    mockWorkbenchApi(fetchMock, doc1, doc2);

    render(<WorkbenchClient />);

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "Экспорт" })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "Экспорт" }));
    expect(screen.getByRole("menuitem", { name: "Excel (.xlsx) — все файлы" })).toHaveAttribute(
      "href",
      "/api/documents/export?format=xlsx&scope=all",
    );
    expect(screen.getByRole("menuitem", { name: "Excel (.xlsx) — одобренные" })).toHaveAttribute(
      "href",
      "/api/documents/export?format=xlsx&scope=approved",
    );
    expect(screen.getByRole("menuitem", { name: "CSV — таблица для 1С" })).toHaveAttribute(
      "href",
      "/api/documents/export?format=csv&scope=all",
    );
  });

  it("hides internal LLM model and stack names from the landing page and footer", () => {
    const doc1 = makeSummary({ document_id: "doc-1", filename: "KZ_INV_050.pdf", is_valid: false });
    const doc2 = makeSummary({ document_id: "doc-2", filename: "KZ_INV_051.pdf", is_valid: true });
    mockWorkbenchApi(fetchMock, doc1, doc2);

    const { container } = render(<LandingPage />);
    const text = container.textContent ?? "";
    expect(text).not.toMatch(/Gemini Free Tier|FastAPI|Next\.js 16|Neon pgvector|Ollama|Qwen3-4B|3\.5-flash-lite/i);
    expect(screen.getByRole("contentinfo")).toHaveTextContent("KZ FinDoc");
  });
});
