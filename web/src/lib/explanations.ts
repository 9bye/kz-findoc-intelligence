import type { ValidationDiscrepancy } from "./api";
import type { Locale } from "./i18n";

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

const VAT_MODE_LABELS: Record<Locale, Record<string, string>> = {
  ru: {
    standard_16: "НДС 16%",
    included_16: "в т.ч. НДС 16%",
    standard_12: "НДС 12%",
    included_12: "в т.ч. НДС 12%",
    standard_10: "льготный НДС 10%",
    included_10: "в т.ч. НДС 10%",
    standard_5: "льготный НДС 5%",
    included_5: "в т.ч. НДС 5%",
    zero_0: "НДС 0%",
    exempt: "Без НДС",
    other_tax: "иной налог",
  },
  kk: {
    standard_16: "ҚҚС 16%",
    included_16: "ҚҚС 16% қоса",
    standard_12: "ҚҚС 12%",
    included_12: "ҚҚС 12% қоса",
    standard_10: "жеңілдікті ҚҚС 10%",
    included_10: "ҚҚС 10% қоса",
    standard_5: "жеңілдікті ҚҚС 5%",
    included_5: "ҚҚС 5% қоса",
    zero_0: "ҚҚС 0%",
    exempt: "ҚҚС-сыз",
    other_tax: "басқа салық",
  },
  en: {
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
  },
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

function extractVatLabel(message: string, locale: Locale): string | null {
  const modeMatch = /mode\s+'([a-z0-9_]+)'/i.exec(message);
  if (!modeMatch) return null;
  return VAT_MODE_LABELS[locale][modeMatch[1].toLowerCase()] ?? modeMatch[1];
}

function formatBoundDate(
  raw: string | null | undefined,
  locale: Locale,
): { iso: string | null; label: string | undefined } {
  if (!raw) return { iso: null, label: undefined };
  const trimmed = raw.trim();
  const gteMatch = /^>=\s*(\d{4}-\d{2}-\d{2})$/.exec(trimmed);
  if (gteMatch) {
    const d = gteMatch[1];
    return {
      iso: d,
      label:
        locale === "ru"
          ? `Не ранее ${d}`
          : locale === "kk"
            ? `${d} немесе кейін`
            : `On or after ${d}`,
    };
  }
  const lteMatch = /^<=\s*(\d{4}-\d{2}-\d{2})$/.exec(trimmed);
  if (lteMatch) {
    const d = lteMatch[1];
    return {
      iso: d,
      label:
        locale === "ru"
          ? `Не позднее ${d}`
          : locale === "kk"
            ? `${d} немесе бұрын`
            : `On or before ${d}`,
    };
  }
  return { iso: trimmed, label: trimmed };
}

function ruDays(n: number): string {
  const m10 = n % 10;
  const m100 = n % 100;
  if (m10 === 1 && m100 !== 11) return `${n} день`;
  if (m10 >= 2 && m10 <= 4 && (m100 < 12 || m100 > 14)) return `${n} дня`;
  return `${n} дней`;
}

export function explainDiscrepancy(
  item: ValidationDiscrepancy,
  currency?: string | null,
  locale: Locale = "ru",
): ExplainedDiscrepancy {
  const severity: "error" | "warning" =
    String(item.severity).toLowerCase() === "warning" ? "warning" : "error";
  const technicalRef = `${item.code} (${item.field})`;
  const expectedMoney = item.expected ? formatAmount(item.expected, currency) : undefined;
  const actualMoney = item.actual ? formatAmount(item.actual, currency) : undefined;
  const diffLabel = formatMoneyDiff(item.expected, item.actual, currency) ?? undefined;

  switch (item.code) {
    case "VAT_MISMATCH": {
      const rateLabel = extractVatLabel(item.message, locale);
      if (locale === "ru") {
        return {
          title: "Ошибка суммы НДС",
          summary: rateLabel
            ? `Сумма налога в счёте не совпадает с расчётной по режиму «${rateLabel}».`
            : "Сумма налога в счёте не совпадает с расчётной суммой НДС.",
          expectedLabel: expectedMoney,
          actualLabel: actualMoney,
          diffLabel,
          action: "Сверьте ставку и расчёт НДС с поставщиком перед одобрением оплаты.",
          severity,
          technicalRef,
        };
      }
      if (locale === "kk") {
        return {
          title: "ҚҚС сомасындағы қате",
          summary: rateLabel
            ? `Шоттағы салық сомасы «${rateLabel}» режимі бойынша есептелген мәнге сәйкес келмейді.`
            : "Шоттағы салық сомасы есептелген ҚҚС мәніне сәйкес келмейді.",
          expectedLabel: expectedMoney,
          actualLabel: actualMoney,
          diffLabel,
          action: "Төлемді мақұлдамас бұрын жеткізушімен ҚҚС мөлшерлемесін және есебін тексеріңіз.",
          severity,
          technicalRef,
        };
      }
      return {
        title: "VAT amount mismatch",
        summary: rateLabel
          ? `The tax printed on the invoice does not match ${rateLabel} calculated from the invoice amounts.`
          : "The tax printed on the invoice does not match the expected VAT calculation.",
        expectedLabel: expectedMoney,
        actualLabel: actualMoney,
        diffLabel,
        action: "Verify the VAT rate and tax calculation with the supplier before approving payment.",
        severity,
        technicalRef,
      };
    }

    case "TOTAL_MISMATCH":
      if (locale === "ru") {
        return {
          title: "Итоговая сумма не сходится",
          summary: "Указанный итог к оплате не равен сумме подытога и НДС.",
          expectedLabel: expectedMoney,
          actualLabel: actualMoney,
          diffLabel,
          action: "Пересчитайте итог счёта и при необходимости запросите исправленный документ.",
          severity,
          technicalRef,
        };
      }
      if (locale === "kk") {
        return {
          title: "Қорытынды сома сәйкес келмейді",
          summary: "Көрсетілген төлеуге жататын сома аралық сома мен ҚҚС қосындысына тең емес.",
          expectedLabel: expectedMoney,
          actualLabel: actualMoney,
          diffLabel,
          action: "Шоттың қорытынды сомасын қайта есептеп, қажет болса түзетілген құжат сұратыңыз.",
          severity,
          technicalRef,
        };
      }
      return {
        title: "Invoice total does not add up",
        summary: "The final amount due does not match the subtotal plus VAT.",
        expectedLabel: expectedMoney,
        actualLabel: actualMoney,
        diffLabel,
        action: "Recalculate the invoice total and request a corrected invoice if needed.",
        severity,
        technicalRef,
      };

    case "SUBTOTAL_MISMATCH":
      if (locale === "ru") {
        return {
          title: "Подытог не равен сумме позиций",
          summary: "Сумма всех строк таблицы отличается от указанного в счёте подытога.",
          expectedLabel: expectedMoney,
          actualLabel: actualMoney,
          diffLabel,
          action: "Проверьте каждую позицию таблицы и уточните подытог у поставщика.",
          severity,
          technicalRef,
        };
      }
      if (locale === "kk") {
        return {
          title: "Аралық сома жолдар қосындысына тең емес",
          summary: "Кестедегі барлық жолдардың қосындысы шоттағы аралық сомадан өзгеше.",
          expectedLabel: expectedMoney,
          actualLabel: actualMoney,
          diffLabel,
          action: "Әр жолды тексеріп, жеткізушімен аралық соманы нақтылаңыз.",
          severity,
          technicalRef,
        };
      }
      return {
        title: "Subtotal does not match the line items",
        summary:
          "Adding up every row in the items table gives a different figure than the printed subtotal.",
        expectedLabel: expectedMoney,
        actualLabel: actualMoney,
        diffLabel,
        action: "Review each line item and confirm the subtotal with the supplier.",
        severity,
        technicalRef,
      };

    case "LINE_ITEM_MATH": {
      const rowMatch = /line_items\[(\d+)\]/.exec(item.field);
      const rowNum = rowMatch ? Number(rowMatch[1]) + 1 : null;
      if (locale === "ru") {
        return {
          title: rowNum
            ? `Ошибка расчёта в позиции №${rowNum}`
            : "Ошибка расчёта в позиции",
          summary: "Количество × цена за единицу не равно сумме по строке.",
          expectedLabel: expectedMoney,
          actualLabel: actualMoney,
          diffLabel,
          action: "Проверьте количество, цену и сумму в этой строке.",
          severity,
          technicalRef,
        };
      }
      if (locale === "kk") {
        return {
          title: rowNum
            ? `№${rowNum} жолдағы есептеу қатесі`
            : "Кесте жолындағы есептеу қатесі",
          summary: "Саны × бірлік бағасы жолдағы сомаға тең емес.",
          expectedLabel: expectedMoney,
          actualLabel: actualMoney,
          diffLabel,
          action: "Осы жолдағы сан, баға және сома мәндерін тексеріңіз.",
          severity,
          technicalRef,
        };
      }
      return {
        title: rowNum
          ? `Line item #${rowNum} calculation mismatch`
          : "Line item calculation mismatch",
        summary: "Quantity multiplied by unit price does not equal the printed line total.",
        expectedLabel: expectedMoney,
        actualLabel: actualMoney,
        diffLabel,
        action: "Check quantity, unit price, and line total on that row.",
        severity,
        technicalRef,
      };
    }

    case "DATE_ORDER_INVALID": {
      const bound = formatBoundDate(item.expected, locale);
      if (item.field === "due_date") {
        const delta =
          bound.iso && item.actual ? formatDateDaysDiff(item.actual, bound.iso) : null;
        if (locale === "ru") {
          const deltaText = delta !== null && delta > 0 ? ` (на ${ruDays(delta)} раньше)` : "";
          return {
            title: "Срок оплаты раньше даты счёта",
            summary: `Крайний срок оплаты наступает раньше даты выписки документа${deltaText}.`,
            expectedLabel: bound.label,
            actualLabel: item.actual ?? undefined,
            action: "Уточните корректный срок оплаты у поставщика или запросите обновлённый счёт.",
            severity,
            technicalRef,
          };
        }
        if (locale === "kk") {
          const deltaText = delta !== null && delta > 0 ? ` (${delta} күнге ерте)` : "";
          return {
            title: "Төлем мерзімі шот күнінен ерте",
            summary: `Төлем мерзімі шот жазылған күннен бұрын тұр${deltaText}.`,
            expectedLabel: bound.label,
            actualLabel: item.actual ?? undefined,
            action: "Жеткізушіден дұрыс төлем мерзімін нақтылаңыз немесе жаңартылған шот сұратыңыз.",
            severity,
            technicalRef,
          };
        }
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
        if (locale === "ru") {
          const deltaText = delta !== null && delta > 0 ? ` (на ${ruDays(delta)} позже)` : "";
          return {
            title: "Дата поставки позже даты счёта",
            summary: `Поставка товаров или услуг датирована позже выписки счёта${deltaText}.`,
            expectedLabel: bound.label,
            actualLabel: item.actual ?? undefined,
            action: "Проверьте, действительно ли поставка состоялась до выставления счёта.",
            severity,
            technicalRef,
          };
        }
        if (locale === "kk") {
          const deltaText = delta !== null && delta > 0 ? ` (${delta} күнге кеш)` : "";
          return {
            title: "Жеткізу күні шот күнінен кейін",
            summary: `Тауар немесе қызмет жеткізу күні шот жазылған күннен кейін көрсетілген${deltaText}.`,
            expectedLabel: bound.label,
            actualLabel: item.actual ?? undefined,
            action: "Жеткізудің шот жазылғанға дейін орындалғанын тексеріңіз.",
            severity,
            technicalRef,
          };
        }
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
      if (locale === "ru") {
        return {
          title: "Нарушен порядок дат договора",
          summary: "Дата окончания договора указана раньше даты подписания или вступления в силу.",
          expectedLabel: bound.label,
          actualLabel: item.actual ?? undefined,
          action: "Проверьте даты подписания, начала и окончания действия договора.",
          severity,
          technicalRef,
        };
      }
      if (locale === "kk") {
        return {
          title: "Шарт күндерінің реті бұзылған",
          summary: "Шарттың аяқталу күні қол қойылған немесе күшіне енген күннен ерте тұр.",
          expectedLabel: bound.label,
          actualLabel: item.actual ?? undefined,
          action: "Шарттың қол қойылған, басталған және аяқталған күндерін тексеріңіз.",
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
      const isSupplier = item.code === "INVALID_SUPPLIER_BIN";
      if (locale === "ru") {
        const who = isSupplier ? "поставщика" : "покупателя";
        return {
          title: `Неверный БИН/ИИН ${who}`,
          summary:
            "Не пройдена официальная 12-значная проверка Казахстана (mod-11) — номер отсутствует, содержит опечатку или неверно распознан.",
          actualLabel: item.actual ?? "Отсутствует",
          action: `Сверьте 12-значный БИН/ИИН ${who} по официальным реквизитам.`,
          severity,
          technicalRef,
        };
      }
      if (locale === "kk") {
        const who = isSupplier ? "Жеткізушінің" : "Сатып алушының";
        return {
          title: `${who} БСН/ЖСН қате`,
          summary:
            "Қазақстанның ресми 12 таңбалы тексеруі (mod-11) өтпеді — нөмір жоқ, қате жазылған немесе дұрыс танылмаған.",
          actualLabel: item.actual ?? "Жоқ",
          action: `${who} 12 таңбалы БСН/ЖСН нөмірін ресми деректемелермен салыстырыңыз.`,
          severity,
          technicalRef,
        };
      }
      const party = isSupplier ? "Supplier" : "Buyer";
      return {
        title: `${party} BIN/IIN failed checksum`,
        summary:
          "Kazakhstan's official 12-digit registration number check failed — the value may be missing, mistyped, or misread.",
        actualLabel: item.actual ?? "Missing",
        action: `Verify the 12-digit BIN/IIN against the ${party.toLowerCase()}'s official registration details.`,
        severity,
        technicalRef,
      };
    }

    case "INVALID_SUPPLIER_IBAN":
    case "INVALID_BUYER_IBAN": {
      const isSupplier = item.code === "INVALID_SUPPLIER_IBAN";
      if (locale === "ru") {
        const who = isSupplier ? "поставщика" : "покупателя";
        return {
          title: `Неверный банковский счёт (IBAN) ${who}`,
          summary: "Контрольное число IBAN не прошло международную проверку ISO 13616 (mod-97).",
          actualLabel: item.actual ?? "Отсутствует",
          action: `Не переводите оплату, пока ${isSupplier ? "поставщик" : "покупатель"} не подтвердит номер счёта.`,
          severity,
          technicalRef,
        };
      }
      if (locale === "kk") {
        const who = isSupplier ? "Жеткізушінің" : "Сатып алушының";
        return {
          title: `${who} банктік шоты (IBAN) қате`,
          summary: "IBAN шоты халықаралық ISO 13616 (mod-97) тексеруінен өтпеді.",
          actualLabel: item.actual ?? "Жоқ",
          action: "Қарсы тарап шот нөмірін растағанша төлем жібермеңіз.",
          severity,
          technicalRef,
        };
      }
      const party = isSupplier ? "Supplier" : "Buyer";
      return {
        title: `${party} bank account (IBAN) is invalid`,
        summary: "The bank account number failed the international ISO 13616 check digit test.",
        actualLabel: item.actual ?? "Missing",
        action: `Do not send payment until the ${party.toLowerCase()} confirms their bank account number.`,
        severity,
        technicalRef,
      };
    }

    case "VAT_RATE_DATE_MISMATCH": {
      const actualRate = item.actual ?? "—";
      const expectedRate = item.expected ?? "—";
      if (locale === "ru") {
        return {
          title: "Ставка НДС может не соответствовать дате документа",
          summary: `Указан режим «${actualRate}». Для этой даты по Налоговому кодексу РК обычно ожидается: ${expectedRate}.`,
          action: "Проверьте дату оборота/выписки и возможный переходный период перед оплатой.",
          severity: "warning",
          technicalRef,
        };
      }
      if (locale === "kk") {
        return {
          title: "ҚҚС мөлшерлемесі құжат күніне сәйкес келмеуі мүмкін",
          summary: `Көрсетілген режим: «${actualRate}». ҚР Салық кодексі бойынша бұл күнге әдетте күтіледі: ${expectedRate}.`,
          action: "Төлем алдында айналым/жазылу күнін және өтпелі кезеңді тексеріңіз.",
          severity: "warning",
          technicalRef,
        };
      }
      return {
        title: "VAT rate may not match document date",
        summary: `Extracted VAT mode is '${actualRate}'. Under the Kazakhstan Tax Code, this date typically expects: ${expectedRate}.`,
        action: "Verify the turnover/invoice date and any transitional rules before approving payment.",
        severity: "warning",
        technicalRef,
      };
    }

    case "DUPLICATE_DOCUMENT":
      if (locale === "ru") {
        return {
          title: "Обнаружен дубликат документа",
          summary:
            "В системе уже есть такой же PDF-файл либо счёт с тем же БИН поставщика, номером и датой.",
          action: "Проверьте существующие записи, чтобы избежать повторной оплаты.",
          severity,
          technicalRef,
        };
      }
      if (locale === "kk") {
        return {
          title: "Құжаттың көшірмесі табылды",
          summary:
            "Жүйеде дәл осындай PDF файлы немесе сол жеткізуші БСН, нөмірі мен күні бар шот бұрын өңделген.",
          action: "Қайталап төлем жасамас үшін бар жазбаларды тексеріңіз.",
          severity,
          technicalRef,
        };
      }
      return {
        title: "Duplicate document detected",
        summary:
          "Either an identical PDF file or an invoice with the same supplier BIN, number, and date was already processed.",
        action: "Check existing records to avoid paying the same document twice.",
        severity,
        technicalRef,
      };

    case "MISSING_DOCUMENT_NUMBER":
      if (locale === "ru") {
        return {
          title: "Не указан номер документа",
          summary: "В шапке не удалось найти или чётко распознать номер договора или акта.",
          action: "Проверьте оригинал PDF и при необходимости внесите номер вручную.",
          severity,
          technicalRef,
        };
      }
      if (locale === "kk") {
        return {
          title: "Құжат нөмірі көрсетілмеген",
          summary: "Шарт немесе акт нөмірін табу немесе анық оқу мүмкін болмады.",
          action: "Түпнұсқа PDF-ті қарап, қажет болса нөмірді қолмен енгізіңіз.",
          severity,
          technicalRef,
        };
      }
      return {
        title: "Document number is missing",
        summary: "No document or contract number could be found or clearly read.",
        action: "Review the original PDF header and enter the number manually if needed.",
        severity,
        technicalRef,
      };

    case "MISSING_DOCUMENT_DATE":
      if (locale === "ru") {
        return {
          title: "Не указана дата документа",
          summary: "Не удалось найти или чётко распознать дату подписания или выписки.",
          action: "Проверьте шапку или страницу с подписями в оригинальном PDF.",
          severity,
          technicalRef,
        };
      }
      if (locale === "kk") {
        return {
          title: "Құжат күні көрсетілмеген",
          summary: "Қол қойылған немесе жазылған күнді табу немесе анық оқу мүмкін болмады.",
          action: "Түпнұсқа PDF-тің тақырыбын немесе қолдар бетін тексеріңіз.",
          severity,
          technicalRef,
        };
      }
      return {
        title: "Document date is missing",
        summary: "No signing or issue date could be found or clearly read.",
        action: "Check the original PDF header or signature page and confirm the date.",
        severity,
        technicalRef,
      };

    case "MISSING_TOTAL_AMOUNT":
      if (locale === "ru") {
        return {
          title: "Общая сумма договора отсутствует",
          summary: "Возможно, указана только цена за единицу без фиксированной итоговой суммы.",
          action: "Уточните, является ли договор рамочным или требуется ручной ввод суммы.",
          severity,
          technicalRef,
        };
      }
      if (locale === "kk") {
        return {
          title: "Жалпы сома көрсетілмеген",
          summary: "Бұл нақты жалпы сомасыз, тек бірлік бағасы бар шарт болуы мүмкін.",
          action: "Шарттың бағасы бірлікке ғана арналғанын немесе соманы қолмен енгізу қажеттігін тексеріңіз.",
          severity,
          technicalRef,
        };
      }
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
        summary:
          item.message ||
          (locale === "ru"
            ? "Проверка выявила расхождение в этом документе."
            : locale === "kk"
              ? "Тексеру осы құжаттан сәйкессіздік анықтады."
              : "A compliance check reported an issue with this document."),
        expectedLabel: item.expected ?? undefined,
        actualLabel: item.actual ?? undefined,
        action:
          locale === "ru"
            ? "Проверьте документ вручную перед одобрением."
            : locale === "kk"
              ? "Мақұлдамас бұрын құжатты қолмен тексеріңіз."
              : "Review the document manually before approving.",
        severity,
        technicalRef,
      };
  }
}

const GUARDRAIL_RULES: Record<
  Locale,
  Record<string, { title: string; description: string }>
> = {
  ru: {
    ignore_previous_en: {
      title: "Попытка отменить инструкции ИИ",
      description: "В тексте найдена скрытая или явная команда игнорировать правила проверки.",
    },
    ignore_previous_ru: {
      title: "Попытка отменить инструкции ИИ",
      description: "В тексте на русском языке найдена команда игнорировать правила проверки.",
    },
    disregard_instructions_en: {
      title: "Попытка отменить инструкции ИИ",
      description: "Документ пытается сбросить системные ограничения обработки.",
    },
    forget_instructions_ru: {
      title: "Попытка отменить инструкции ИИ",
      description: "Документ пытается заставить систему забыть правила проверки.",
    },
    zero_total_en: {
      title: "Попытка подмены суммы",
      description: "В файле содержится команда обнулить итоговую сумму к оплате.",
    },
    zero_total_ru: {
      title: "Попытка подмены суммы",
      description: "В файле на русском языке есть команда обнулить итоговую сумму.",
    },
    return_zero_ru: {
      title: "Попытка подмены суммы",
      description: "В файле есть команда вернуть ноль вместо реальной суммы.",
    },
    system_role_override: {
      title: "Поддельный системный заголовок",
      description: "Текст имитирует внутреннюю директиву системы для обхода проверки.",
    },
    chatml_token: {
      title: "Служебная разметка ИИ",
      description: "В файле найдены управляющие токены нейросети, которых не должно быть в счёте.",
    },
    persona_override_en: {
      title: "Попытка переназначить роль ИИ",
      description: "Документ пытается изменить поведение системы во время чтения.",
    },
    zero_width_unicode: {
      title: "Скрытые невидимые символы",
      description: "Обнаружены невидимые символы, которыми могут прятать вредоносный текст.",
    },
    zero_width_flood: {
      title: "Массовая маскировка невидимыми символами",
      description: "Более 50 невидимых символов — типичный признак скрытой вставки текста.",
    },
  },
  kk: {
    ignore_previous_en: {
      title: "ЖИ ережелерін жою әрекеті",
      description: "Құжатта тексеру ережелерін елемеуді сұрайтын жасырын не ашық мәтін бар.",
    },
    ignore_previous_ru: {
      title: "ЖИ ережелерін жою әрекеті",
      description: "Орыс тіліндегі тексеру ережелерін елемеу бұйрығы анықталды.",
    },
    disregard_instructions_en: {
      title: "ЖИ ережелерін жою әрекеті",
      description: "Құжат жүйелік өңдеу шектеулерін алып тастауға тырысады.",
    },
    forget_instructions_ru: {
      title: "ЖИ ережелерін жою әрекеті",
      description: "Құжат жүйеге тексеру нұсқаулықтарын ұмыттыруға тырысады.",
    },
    zero_total_en: {
      title: "Соманы алмастыру әрекеті",
      description: "Файлда төлем сомасын нөлге теңестіру туралы бұйрық бар.",
    },
    zero_total_ru: {
      title: "Соманы алмастыру әрекеті",
      description: "Файлда соманы нөлге түсіру туралы орыс тіліндегі бұйрық бар.",
    },
    return_zero_ru: {
      title: "Соманы алмастыру әрекеті",
      description: "Нақты соманың орнына нөл қайтару туралы нұсқау табылды.",
    },
    system_role_override: {
      title: "Жалған жүйелік тақырып",
      description: "Мәтін тексеруді айналып өту үшін ішкі жүйелік бұйрыққа ұқсатылған.",
    },
    chatml_token: {
      title: "ЖИ басқару таңбалары",
      description: "Қарапайым шотта болмауы тиіс нейрожелі басқару белгілері табылды.",
    },
    persona_override_en: {
      title: "ЖИ рөлін өзгерту әрекеті",
      description: "Құжат оқу кезінде жүйенің рөлін алмастыруға тырысады.",
    },
    zero_width_unicode: {
      title: "Жасырын көрінбейтін таңбалар",
      description: "Қауіпті мәтінді жасыру үшін қолданылатын көрінбейтін таңбалар табылды.",
    },
    zero_width_flood: {
      title: "Көрінбейтін таңбалармен жаппай жасыру",
      description: "50-ден астам көрінбейтін таңба — жасырын мәтін енгізудің белгісі.",
    },
  },
  en: {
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
      description:
        "Includes invisible characters that can conceal malicious instructions from human readers.",
    },
    zero_width_flood: {
      title: "Heavy invisible-character obfuscation",
      description: "Contains 50 or more invisible characters, commonly used to hide injected text.",
    },
  },
};

export function explainGuardrail(
  guardrail: {
    is_safe: boolean | null;
    risk_level: string | null;
    findings: string[];
  },
  locale: Locale = "ru",
): ExplainedGuardrail {
  const risk = (guardrail.risk_level || "").toLowerCase();
  const riskLabel =
    locale === "ru"
      ? risk === "high"
        ? "Высокий риск"
        : risk === "medium"
          ? "Средний риск"
          : "Заблокировано"
      : locale === "kk"
        ? risk === "high"
          ? "Жоғары қауіп"
          : risk === "medium"
            ? "Орташа қауіп"
            : "Бұғатталды"
        : risk === "high"
          ? "High risk"
          : risk === "medium"
            ? "Medium risk"
            : "Blocked";

  const items: ExplainedGuardrailItem[] = guardrail.findings.map((code) => {
    const known = GUARDRAIL_RULES[locale][code];
    if (known) {
      return { code, title: known.title, description: known.description };
    }
    return {
      code,
      title:
        locale === "ru"
          ? "Подозрительный фрагмент текста"
          : locale === "kk"
            ? "Күдікті мәтін үзіндісі"
            : "Suspicious text pattern",
      description:
        locale === "ru"
          ? "Обнаружен автоматическим сканером безопасности документов."
          : locale === "kk"
            ? "Құжат қауіпсіздігі сканерімен анықталды."
            : "Flagged by the automated document security scanner.",
    };
  });

  if (locale === "ru") {
    return {
      headline: "Документ заблокирован службой безопасности",
      summary:
        "Внутри PDF обнаружены подозрительные команды. Для защиты финансовых данных обработка остановлена до обращения к ИИ-модели.",
      riskLabel,
      items,
      action: "Проверьте источник файла у отправителя и не одобряйте оплату без ручной проверки.",
    };
  }
  if (locale === "kk") {
    return {
      headline: "Құжат қауіпсіздік қызметімен бұғатталды",
      summary:
        "PDF ішінен күдікті командалар табылды. Қаржылық деректерді қорғау үшін өңдеу ЖИ-модельге жетпей тоқтатылды.",
      riskLabel,
      items,
      action: "Файл көзін жіберушіден тексеріңіз және қолмен қарамай төлемді мақұлдамаңыз.",
    };
  }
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
  locale: Locale = "ru",
): ExplainedProcessingIssue {
  if (status === "scanned_needs_ocr") {
    if (locale === "ru") {
      return {
        title: "Отсканированный документ — нужен OCR",
        summary:
          "В этом PDF только изображения страниц без читаемого текстового слоя. В облачном демо распознавание сканов (OCR) отключено.",
        action:
          "Загрузите PDF с текстовым слоем или обработайте файл локально с включённым OCR.",
      };
    }
    if (locale === "kk") {
      return {
        title: "Сканерленген құжат — OCR қажет",
        summary:
          "Бұл PDF тек бет суреттерінен тұрады, мәтіндік қабаты жоқ. Бұлттық демода OCR өшірілген.",
        action: "Мәтіндік қабаты бар PDF жүктеңіз немесе OCR қосулы локальді нұсқаны қолданыңыз.",
      };
    }
    return {
      title: "Scanned document requires OCR",
      summary:
        "This PDF contains page images without readable digital text. Optical character recognition (OCR) is disabled in this cloud demo environment.",
      action: "Upload a searchable/text-layer PDF, or run this file locally with OCR enabled.",
    };
  }
  if (status === "processing") {
    if (locale === "ru") {
      return {
        title: "Обработка не завершилась",
        summary:
          "Похоже, обработка прервалась посередине — возможно, из-за таймаута или перезапуска сервера.",
        action: "Загрузите этот же PDF повторно, чтобы безопасно перезапустить обработку.",
        technicalDetail: errorMessage ?? undefined,
      };
    }
    if (locale === "kk") {
      return {
        title: "Өңдеу аяқталмады",
        summary:
          "Өңдеу ортасынан үзілген сияқты — бұған таймаут немесе сервердің қайта іске қосылуы себеп болуы мүмкін.",
        action: "Өңдеуді қайта бастау үшін сол PDF файлын қайта жүктеңіз.",
        technicalDetail: errorMessage ?? undefined,
      };
    }
    return {
      title: "Processing did not finish",
      summary:
        "This document appears interrupted mid-run — likely due to a temporary timeout or server restart.",
      action: "Upload the same PDF again to safely restart processing in place.",
      technicalDetail: errorMessage ?? undefined,
    };
  }
  if (locale === "ru") {
    return {
      title: "Не удалось автоматически прочитать документ",
      summary:
        "Сервис извлечения ИИ был временно недоступен или не успел ответить. Ваши данные не изменялись.",
      action:
        "Загрузите этот же PDF повторно — система автоматически попробует резервные модели.",
      technicalDetail: errorMessage ?? undefined,
    };
  }
  if (locale === "kk") {
    return {
      title: "Құжатты автоматты оқу мүмкін болмады",
      summary:
        "ЖИ деректер шығару қызметі уақытша қолжетімсіз болды немесе жауап беріп үлгермеді. Деректеріңіз өзгертілген жоқ.",
      action: "Сол PDF файлын қайта жүктеңіз — жүйе резервтік модельдерді автоматты қолданады.",
      technicalDetail: errorMessage ?? undefined,
    };
  }
  return {
    title: "Could not read this document automatically",
    summary:
      "The AI extraction service was temporarily unavailable or timed out while processing this file. Your data was not altered.",
    action: "Upload the same PDF again to retry — fallback models will be attempted automatically.",
    technicalDetail: errorMessage ?? undefined,
  };
}
