import type { ValidationDiscrepancy } from "./api";

export interface ExplainedDiscrepancy {
  title: string;
  summary: string;
  expectedLabel?: string;
  actualLabel?: string;
  diffLabel?: string;
  action: string;
  severity: "error" | "warning";
  technicalRef: string;
}

export interface ExplainedGuardrailItem {
  code: string;
  title: string;
  description: string;
}

export interface ExplainedGuardrail {
  headline: string;
  summary: string;
  riskLabel: string;
  items: ExplainedGuardrailItem[];
  action: string;
}

export interface ExplainedProcessingIssue {
  title: string;
  summary: string;
  action: string;
  technicalDetail?: string;
}

const VAT_MODE_LABELS: Record<string, string> = {
  standard_16: "Standard 16% VAT",
  included_16: "Included 16% VAT",
  standard_12: "Standard 12% VAT",
  included_12: "Included 12% VAT",
  standard_10: "Reduced 10% VAT",
  included_10: "Included 10% VAT",
  standard_5: "Reduced 5% VAT",
  included_5: "Included 5% VAT",
  zero_0: "0% VAT",
  exempt: "VAT exempt",
  other_tax: "other tax",
};

function parseDecimal(raw: string | null | undefined): number | null {
  if (!raw) return null;
  const cleaned = String(raw).replace(/\s+/g, "").replace(",", ".");
  const num = Number(cleaned);
  return Number.isFinite(num) ? num : null;
}

export function formatAmount(val: string | null | undefined, currency?: string | null): string {
  const num = parseDecimal(val);
  if (num === null) return val ? String(val) : "—";
  const formatted = num
    .toLocaleString("en-US", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    })
    .replace(/,/g, "\u00a0");
  return currency ? `${formatted} ${currency}` : formatted;
}

export function formatMoneyDiff(
  expected: string | null | undefined,
  actual: string | null | undefined,
  currency?: string | null,
): string | null {
  const expNum = parseDecimal(expected);
  const actNum = parseDecimal(actual);
  if (expNum === null || actNum === null) return null;
  const diff = actNum - expNum;
  if (Math.abs(diff) < 0.005) return null;
  const sign = diff > 0 ? "+" : "-";
  const absFormatted = Math.abs(diff)
    .toLocaleString("en-US", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    })
    .replace(/,/g, "\u00a0");
  return currency ? `${sign}${absFormatted} ${currency}` : `${sign}${absFormatted}`;
}

export function formatDateDaysDiff(isoA: string, isoB: string): number | null {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(isoA) || !/^\d{4}-\d{2}-\d{2}$/.test(isoB)) {
    return null;
  }
  const a = Date.parse(`${isoA}T00:00:00Z`);
  const b = Date.parse(`${isoB}T00:00:00Z`);
  if (!Number.isFinite(a) || !Number.isFinite(b)) return null;
  return Math.round((b - a) / 86_400_000);
}

const LEGACY_LINE_RE =
  /^-\s*\[(ERROR|WARNING)\]\s+([A-Z0-9_]+)\s+\(([^)]+)\):\s*(.*?)(?:\s+\[expected=(.*?),\s*actual=(.*)\])?$/;

export function parseDiscrepanciesFromHumanReadable(raw: string): ValidationDiscrepancy[] {
  if (!raw) return [];
  const results: ValidationDiscrepancy[] = [];
  for (const line of raw.split(/\r?\n/)) {
    const match = LEGACY_LINE_RE.exec(line.trim());
    if (!match) continue;
    results.push({
      severity: match[1].toLowerCase() === "warning" ? "warning" : "error",
      code: match[2],
      field: match[3],
      message: match[4].trim(),
      expected: match[5] ?? null,
      actual: match[6] ?? null,
    });
  }
  return results;
}

function extractVatLabel(message: string): string | null {
  const modeMatch = /mode\s+'([a-z0-9_]+)'/i.exec(message);
  if (!modeMatch) return null;
  return VAT_MODE_LABELS[modeMatch[1].toLowerCase()] ?? modeMatch[1];
}

function formatBoundDate(raw: string | null | undefined): {
  iso: string | null;
  label: string | undefined;
} {
  if (!raw) return { iso: null, label: undefined };
  const trimmed = raw.trim();
  const gteMatch = /^>=\s*(\d{4}-\d{2}-\d{2})$/.exec(trimmed);
  if (gteMatch) return { iso: gteMatch[1], label: `On or after ${gteMatch[1]}` };
  const lteMatch = /^<=\s*(\d{4}-\d{2}-\d{2})$/.exec(trimmed);
  if (lteMatch) return { iso: lteMatch[1], label: `On or before ${lteMatch[1]}` };
  return { iso: trimmed, label: trimmed };
}

export function explainDiscrepancy(
  item: ValidationDiscrepancy,
  currency?: string | null,
): ExplainedDiscrepancy {
  const severity: "error" | "warning" =
    String(item.severity).toLowerCase() === "warning" ? "warning" : "error";
  const technicalRef = `${item.code} (${item.field})`;

  switch (item.code) {
    case "VAT_MISMATCH": {
      const rateLabel = extractVatLabel(item.message);
      const diffLabel = formatMoneyDiff(item.expected, item.actual, currency) ?? undefined;
      return {
        title: "VAT amount mismatch",
        summary: rateLabel
          ? `The tax printed on the invoice does not match ${rateLabel} calculated from the invoice amounts.`
          : "The tax printed on the invoice does not match the expected VAT calculation.",
        expectedLabel: item.expected ? formatAmount(item.expected, currency) : undefined,
        actualLabel: item.actual ? formatAmount(item.actual, currency) : undefined,
        diffLabel,
        action: "Verify the VAT rate and tax calculation with the supplier before approving payment.",
        severity,
        technicalRef,
      };
    }

    case "TOTAL_MISMATCH": {
      const diffLabel = formatMoneyDiff(item.expected, item.actual, currency) ?? undefined;
      return {
        title: "Invoice total does not add up",
        summary: "The final amount due does not match the subtotal plus VAT.",
        expectedLabel: item.expected ? formatAmount(item.expected, currency) : undefined,
        actualLabel: item.actual ? formatAmount(item.actual, currency) : undefined,
        diffLabel,
        action: "Recalculate the invoice total and request a corrected invoice if needed.",
        severity,
        technicalRef,
      };
    }

    case "SUBTOTAL_MISMATCH": {
      const diffLabel = formatMoneyDiff(item.expected, item.actual, currency) ?? undefined;
      return {
        title: "Subtotal does not match the line items",
        summary: "Adding up every row in the items table gives a different figure than the printed subtotal.",
        expectedLabel: item.expected ? formatAmount(item.expected, currency) : undefined,
        actualLabel: item.actual ? formatAmount(item.actual, currency) : undefined,
        diffLabel,
        action: "Review each line item and confirm the subtotal with the supplier.",
        severity,
        technicalRef,
      };
    }

    case "LINE_ITEM_MATH": {
      const rowMatch = /line_items\[(\d+)\]/.exec(item.field);
      const rowTitle = rowMatch
        ? `Line item #${Number(rowMatch[1]) + 1} calculation mismatch`
        : "Line item calculation mismatch";
      const diffLabel = formatMoneyDiff(item.expected, item.actual, currency) ?? undefined;
      return {
        title: rowTitle,
        summary: "Quantity multiplied by unit price does not equal the printed line total.",
        expectedLabel: item.expected ? formatAmount(item.expected, currency) : undefined,
        actualLabel: item.actual ? formatAmount(item.actual, currency) : undefined,
        diffLabel,
        action: "Check quantity, unit price, and line total on that row.",
        severity,
        technicalRef,
      };
    }

    case "DATE_ORDER_INVALID": {
      const bound = formatBoundDate(item.expected);
      if (item.field === "due_date") {
        const delta =
          bound.iso && item.actual ? formatDateDaysDiff(item.actual, bound.iso) : null;
        const deltaText =
          delta !== null && delta > 0
            ? ` (${delta} ${delta === 1 ? "day" : "days"} before the invoice was issued)`
            : "";
        return {
          title: "Payment due date is earlier than invoice date",
          summary: `The payment deadline falls before the date this invoice was issued${deltaText}.`,
          expectedLabel: bound.label,
          actualLabel: item.actual ?? undefined,
          action: "Confirm the correct payment deadline with the supplier or request an updated invoice.",
          severity,
          technicalRef,
        };
      }
      if (item.field === "delivery_date") {
        const delta =
          bound.iso && item.actual ? formatDateDaysDiff(bound.iso, item.actual) : null;
        const deltaText =
          delta !== null && delta > 0
            ? ` (${delta} ${delta === 1 ? "day" : "days"} after the invoice date)`
            : "";
        return {
          title: "Delivery date is later than invoice date",
          summary: `Goods or services are dated after the invoice was issued${deltaText}.`,
          expectedLabel: bound.label,
          actualLabel: item.actual ?? undefined,
          action: "Confirm whether goods or services were delivered before invoicing.",
          severity,
          technicalRef,
        };
      }
      return {
        title: "Contract expiration date is out of order",
        summary: "The expiration date falls before the signing or effective date.",
        expectedLabel: bound.label,
        actualLabel: item.actual ?? undefined,
        action: "Verify the signing, effective, and expiration dates in the contract.",
        severity,
        technicalRef,
      };
    }

    case "INVALID_SUPPLIER_BIN":
    case "INVALID_BUYER_BIN": {
      const party = item.code === "INVALID_SUPPLIER_BIN" ? "Supplier" : "Buyer";
      return {
        title: `${party} BIN/IIN failed checksum`,
        summary: `Kazakhstan's official 12-digit registration number check failed — the value may be missing, mistyped, or misread.`,
        actualLabel: item.actual ?? "Missing",
        action: `Verify the 12-digit BIN/IIN against the ${party.toLowerCase()}'s official registration details.`,
        severity,
        technicalRef,
      };
    }

    case "INVALID_SUPPLIER_IBAN":
    case "INVALID_BUYER_IBAN": {
      const party = item.code === "INVALID_SUPPLIER_IBAN" ? "Supplier" : "Buyer";
      return {
        title: `${party} bank account (IBAN) is invalid`,
        summary: "The bank account number failed the international ISO 13616 check digit test.",
        actualLabel: item.actual ?? "Missing",
        action: `Do not send payment until the ${party.toLowerCase()} confirms their bank account number.`,
        severity,
        technicalRef,
      };
    }

    case "DUPLICATE_DOCUMENT":
      return {
        title: "Duplicate document detected",
        summary: "An identical PDF with the exact same content was already processed earlier.",
        action: "Check existing records to avoid paying the same document twice.",
        severity,
        technicalRef,
      };

    case "MISSING_DOCUMENT_NUMBER":
      return {
        title: "Document number is missing",
        summary: "No document or contract number could be found or clearly read.",
        action: "Review the original PDF header and enter the number manually if needed.",
        severity,
        technicalRef,
      };

    case "MISSING_DOCUMENT_DATE":
      return {
        title: "Document date is missing",
        summary: "No signing or issue date could be found or clearly read.",
        action: "Check the original PDF header or signature page and confirm the date.",
        severity,
        technicalRef,
      };

    case "MISSING_TOTAL_AMOUNT":
      return {
        title: "Overall total amount is absent",
        summary: "This may be a unit-price-only or rate-card agreement without a fixed grand total.",
        action: "Confirm whether the document specifies only per-unit pricing or requires manual entry.",
        severity,
        technicalRef,
      };

    default:
      return {
        title: item.code
          .toLowerCase()
          .split("_")
          .map((w) => (w ? w[0].toUpperCase() + w.slice(1) : ""))
          .join(" "),
        summary: item.message || "A compliance check reported an issue with this document.",
        expectedLabel: item.expected ?? undefined,
        actualLabel: item.actual ?? undefined,
        action: "Review the document manually before approving.",
        severity,
        technicalRef,
      };
  }
}

const GUARDRAIL_RULES: Record<string, { title: string; description: string }> = {
  ignore_previous_en: {
    title: "Instruction override attempt",
    description: "Contains hidden or explicit text telling the AI to ignore its safety rules.",
  },
  ignore_previous_ru: {
    title: "Instruction override attempt",
    description: "Contains text in Russian telling the AI to ignore its safety rules.",
  },
  disregard_instructions_en: {
    title: "Instruction override attempt",
    description: "Attempts to cancel system or prior processing instructions.",
  },
  forget_instructions_ru: {
    title: "Instruction override attempt",
    description: "Attempts in Russian to make the AI forget its processing instructions.",
  },
  zero_total_en: {
    title: "Amount tampering attempt",
    description: "Instructs the AI to rewrite the payment total to zero.",
  },
  zero_total_ru: {
    title: "Amount tampering attempt",
    description: "Instructs the AI in Russian to rewrite the payment total to zero.",
  },
  return_zero_ru: {
    title: "Amount tampering attempt",
    description: "Instructs the AI in Russian to return zero instead of the real amount.",
  },
  system_role_override: {
    title: "Fake system prompt header",
    description: "Mimics an internal system directive to confuse automated processing.",
  },
  chatml_token: {
    title: "Embedded AI control markup",
    description: "Contains raw model control tokens that should never appear in a business PDF.",
  },
  persona_override_en: {
    title: "AI role hijacking attempt",
    description: "Tries to reassign the AI assistant's role during document reading.",
  },
  zero_width_unicode: {
    title: "Hidden invisible characters",
    description: "Includes invisible characters that can conceal malicious instructions from human readers.",
  },
  zero_width_flood: {
    title: "Heavy invisible-character obfuscation",
    description: "Contains 50 or more invisible characters, commonly used to hide injected text.",
  },
};

export function explainGuardrail(guardrail: {
  is_safe: boolean | null;
  risk_level: string | null;
  findings: string[];
}): ExplainedGuardrail {
  const risk = (guardrail.risk_level || "").toLowerCase();
  const riskLabel =
    risk === "high" ? "High risk" : risk === "medium" ? "Medium risk" : "Blocked";

  const items: ExplainedGuardrailItem[] = guardrail.findings.map((code) => {
    const known = GUARDRAIL_RULES[code];
    if (known) {
      return { code, title: known.title, description: known.description };
    }
    return {
      code,
      title: "Suspicious text pattern",
      description: "Flagged by the automated document security scanner.",
    };
  });

  return {
    headline: "Document blocked for security",
    summary:
      "Suspicious instructions were detected inside this PDF. To protect financial data integrity, automated extraction was stopped before contacting the AI model.",
    riskLabel,
    items,
    action: "Verify the file source with the sender and do not approve payment until reviewed manually.",
  };
}

export function explainProcessingIssue(
  status: string,
  errorMessage: string | null,
): ExplainedProcessingIssue {
  if (status === "scanned_needs_ocr") {
    return {
      title: "Scanned document requires OCR",
      summary:
        "This PDF contains page images without readable digital text. Optical character recognition (OCR) is disabled in this cloud demo environment.",
      action:
        "Upload a searchable/text-layer PDF, or run this file locally with OCR enabled.",
    };
  }
  if (status === "processing") {
    return {
      title: "Processing did not finish",
      summary:
        "This document appears interrupted mid-run — likely due to a temporary timeout or server restart.",
      action: "Upload the same PDF again to safely restart processing in place.",
      technicalDetail: errorMessage ?? undefined,
    };
  }
  return {
    title: "Could not read this document automatically",
    summary:
      "The AI extraction service was temporarily unavailable or timed out while processing this file. Your data was not altered.",
    action:
      "Upload the same PDF again to retry — fallback models will be attempted automatically.",
    technicalDetail: errorMessage ?? undefined,
  };
}
