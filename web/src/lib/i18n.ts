export type Locale = "ru" | "kk" | "en";

export const DEFAULT_LOCALE: Locale = "ru";
export const LOCALE_STORAGE_KEY = "kz-findoc-lang";

export function isLocale(raw: unknown): raw is Locale {
  return raw === "ru" || raw === "kk" || raw === "en";
}

export interface UiMessages {
  topBar: {
    docsCount: (n: number) => string;
    needAttention: (n: number) => string;
    allClear: string;
    avgLatency: (s: string) => string;
    piiShield: string;
    privacyDialogLabel: string;
    privacyTitle: string;
    privacyBody: string;
    closePrivacy: string;
    switchToLight: string;
    switchToDark: string;
    languageGroupLabel: string;
    uploadPdf: string;
    processing: string;
    refreshLabel: string;
  };
  register: {
    ariaLabel: string;
    searchPlaceholder: string;
    searchAria: string;
    filterStatusAria: string;
    filterTypeAria: string;
    sortAria: string;
    allStatus: string;
    allTypes: string;
    actionFirst: string;
    newest: string;
    statusFailed: string;
    statusQuarantined: string;
    statusProcessing: string;
    statusProcessed: string;
    statusNeedsOcr: string;
    typeInvoice: string;
    typeContract: string;
    typeAct: string;
    noDocsTitle: string;
    noMatchTitle: string;
    noDocsHint: string;
    noMatchHint: string;
    uploadPdfMax: string;
    unclassified: string;
    dismissMessage: string;
  };
  emptyState: {
    dossierAria: string;
    title: string;
    subtitle: string;
    uploadPdfMax: string;
  };
  banners: {
    onlyPdfError: string;
    fileTooLargeError: string;
    uploadFailedError: string;
    apiUnreachableError: string;
    loadDossierError: string;
    idempotentReplay: (name: string, status: string) => string;
    processedFile: (name: string, status: string) => string;
    deletedFile: (name: string) => string;
  };
  badges: {
    gatePrefix: string;
    auditPrefix: string;
    labels: Record<string, string>;
  };
  pipeline: {
    ariaLabel: string;
    ingest: string;
    guardrail: string;
    piiShield: string;
    extraction: string;
    kzAudit: string;
    untyped: string;
    pageShort: (n: number) => string;
    safe: string;
    quarantined: string;
    quarantinedWithRisk: (risk: string) => string;
    notRun: string;
    redacted: (n: number) => string;
    noneFound: string;
    failed: string;
    inProgress: string;
    needsOcr: string;
    blocked: string;
    skipped: string;
    zeroIssues: string;
    issuesCount: (n: number) => string;
    held: string;
    pending: string;
  };
  inspector: {
    pagesCount: (n: number) => string;
    deleteDoc: string;
    confirmDelete: string;
    deleting: string;
    cancel: string;
    deleteFailed: string;
    tabsAria: string;
    tabAudit: string;
    tabReview: string;
    tabQa: string;
    recommendedAction: string;
    actionLabel: string;
    expectedLabel: string;
    inDocumentLabel: string;
    differenceLabel: string;
    technicalDetails: string;
    technicalRuleIds: string;
    uploadToRetry: string;
    allChecksPassed: string;
    allChecksPassedBody: string;
    warningsFound: string;
    discrepanciesFound: string;
    issuesCount: (n: number) => string;
    fallbackDiscrepancyHint: string;
    extractedRecord: string;
    docNumber: string;
    date: string;
    deliveryDate: string;
    dueDate: string;
    currency: string;
    subtotal: string;
    vatMode: string;
    vatAmount: string;
    supplier: string;
    buyer: string;
    binIin: string;
    iban: string;
    vatModes: Record<string, string>;
    lineItemsTitle: (n: number) => string;
    colDescription: string;
    colQty: string;
    colUnitPrice: string;
    colLineTotal: string;
    piiMaskedTitle: string;
    fieldEvidence: string;
    pagePrefix: string;
    noExtractedYet: string;
    hitlTitle: string;
    currentStamp: string;
    unknown: string;
    overridePrefix: string;
    decisionLegend: string;
    optApprove: string;
    optOverride: string;
    optReject: string;
    reviewerLabel: string;
    overrideTotalLabel: string;
    auditNotesLabel: string;
    auditNotesPlaceholder: string;
    saveDecision: string;
    saving: string;
    savedDecision: (d: string) => string;
    saveDecisionError: string;
    overrideRequiredError: string;
    extractionRunsTitle: (n: number) => string;
    noRunsYet: string;
    colVersion: string;
    colModel: string;
    colLatency: string;
    colTokens: string;
    immutableNote: string;
    qaPlaceholder: string;
    qaAria: string;
    askDoc: string;
    searching: string;
    qaProcessedOnly: string;
    qaMinLengthError: string;
    qaFailedError: string;
    qaEmptyHint: string;
    quickQuestions: string[];
  };
  landing: {
    navPipeline: string;
    navCompliance: string;
    openWorkspace: string;
    backToHome: string;
    statusOnline: (model: string) => string;
    statusOffline: string;
    heroTitle: string;
    heroLead: string;
    primaryCta: string;
    secondaryCta: string;
    ledgerTitle: string;
    ledgerLive: string;
    viewAll: string;
    loadingLedger: string;
    emptyLedger: string;
    openPanelCta: string;
    statDocs: string;
    statAvgTime: string;
    statModel: string;
    secUnit: string;
    heroChips: string[];
    pipelineHeading: string;
    pipelineSubheading: string;
    pipelineStages: Array<{ num: string; title: string; desc: string }>;
    complianceHeading: string;
    complianceChecks: Array<{ title: string; desc: string }>;
    benchmarksHeading: string;
    benchmarksSubheading: string;
    benchmarks: Array<{ value: string; label: string; context: string }>;
    closingTitle: string;
    closingSubtitle: string;
    closingCta: string;
    footerNote: string;
    recentSectionTitle: string;
    recentSectionSubtitle: string;
    piiCardTitle: string;
    piiCardSubtitle: string;
    taxCardTitle: string;
    taxCardSubtitle: string;
    taxStandardBadge: string;
    dropzoneHint: string;
    dropzoneSubhint: string;
  };
}

function ruPluralIssues(n: number): string {
  const mod10 = n % 10;
  const mod100 = n % 100;
  if (mod10 === 1 && mod100 !== 11) return `${n} расхождение`;
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return `${n} расхождения`;
  return `${n} расхождений`;
}

function ruPluralPages(n: number): string {
  const mod10 = n % 10;
  const mod100 = n % 100;
  if (mod10 === 1 && mod100 !== 11) return `${n} страница`;
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return `${n} страницы`;
  return `${n} страниц`;
}

function ruPluralDocs(n: number): string {
  const mod10 = n % 10;
  const mod100 = n % 100;
  if (mod10 === 1 && mod100 !== 11) return `${n} документ`;
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return `${n} документа`;
  return `${n} документов`;
}

export const MESSAGES: Record<Locale, UiMessages> = {
  ru: {
    topBar: {
      docsCount: ruPluralDocs,
      needAttention: (n) => `${n} требуют внимания`,
      allClear: "всё в порядке",
      avgLatency: (s) => `ср. ${s} с`,
      piiShield: "Защита ПДн",
      privacyDialogLabel: "Сведения о конфиденциальности и маскировании ПДн",
      privacyTitle: "Конфиденциальность Gemini Free Tier",
      privacyBody:
        "Не загружайте конфиденциальные рабочие файлы. Маскирование автоматически скрывает БИН/ИИН, IBAN, телефоны и email перед отправкой в LLM и RAG.",
      closePrivacy: "Закрыть сведения о конфиденциальности",
      switchToLight: "Переключить на светлую тему",
      switchToDark: "Переключить на тёмную тему",
      languageGroupLabel: "Выбор языка интерфейса",
      uploadPdf: "Загрузить PDF",
      processing: "Обработка…",
      refreshLabel: "Обновить список документов и метрики",
    },
    register: {
      ariaLabel: "Реестр документов",
      searchPlaceholder: "Поиск документов",
      searchAria: "Поиск документов",
      filterStatusAria: "Фильтр по статусу",
      filterTypeAria: "Фильтр по типу документа",
      sortAria: "Сортировка документов",
      allStatus: "Все статусы",
      allTypes: "Все типы",
      actionFirst: "Сначала проблемные",
      newest: "Сначала новые",
      statusFailed: "Ошибка",
      statusQuarantined: "Карантин",
      statusProcessing: "В обработке",
      statusProcessed: "Обработан",
      statusNeedsOcr: "Нужен OCR",
      typeInvoice: "Счёт",
      typeContract: "Договор",
      typeAct: "Акт",
      noDocsTitle: "Документы не загружены",
      noMatchTitle: "Ничего не найдено",
      noDocsHint: "Перетащите PDF (до 4 МБ) в этот список или выберите файл с диска.",
      noMatchHint: "Измените поисковый запрос или фильтры.",
      uploadPdfMax: "Загрузить PDF (до 4 МБ)",
      unclassified: "Без типа",
      dismissMessage: "Закрыть уведомление",
    },
    emptyState: {
      dossierAria: "Карточка документа",
      title: "Панель аудита финансовых документов",
      subtitle:
        "Проверяйте извлечение счетов и договоров, БИН/ИИН, IBAN и НДС РК (16% / 12% / 5% / 10%), фиксируйте решения аудитора и задавайте вопросы по документам через Hybrid RAG.",
      uploadPdfMax: "Загрузить PDF (до 4 МБ)",
    },
    banners: {
      onlyPdfError: "Поддерживаются только PDF-файлы. Выберите файл .pdf и повторите попытку.",
      fileTooLargeError: "Файл превышает лимит 4 МБ. Сожмите или разделите PDF перед загрузкой.",
      uploadFailedError: "Не удалось загрузить PDF. Попробуйте ещё раз.",
      apiUnreachableError: "Сервер API временно недоступен. Повторите попытку позже.",
      loadDossierError: "Не удалось загрузить карточку документа.",
      idempotentReplay: (name, status) => `Документ уже был загружен: ${name} (${status}).`,
      processedFile: (name, status) => `Обработан файл ${name} (${status}).`,
      deletedFile: (name) => `Удалён документ ${name}.`,
    },
    badges: {
      gatePrefix: "Проверка:",
      auditPrefix: "Аудит:",
      labels: {
        processed: "Обработан",
        auto_accepted: "Автопринято",
        approved: "Одобрено",
        grounded: "Подтверждено",
        valid: "Корректно",
        verified: "Проверено",
        edited: "Исправлено",
        scanned_needs_ocr: "Нужен OCR",
        processing: "В обработке",
        hybrid_pgvector: "Hybrid pgvector",
        hybrid_sqlite: "Гибридный поиск",
        lexical_only: "Текстовый поиск",
        needs_review: "Нужна проверка",
        ambiguous: "Неоднозначно",
        quarantined: "Карантин",
        refused: "Отказ (нет данных)",
        failed: "Ошибка",
        rejected: "Отклонено",
        discrepancy: "Расхождение",
        pending: "Ожидает",
        missing: "Отсутствует",
        invoice: "Счёт",
        contract: "Договор",
        act: "Акт",
      },
    },
    pipeline: {
      ariaLabel: "Этапы обработки документа",
      ingest: "Приём",
      guardrail: "Защита",
      piiShield: "Маскировка ПДн",
      extraction: "Извлечение",
      kzAudit: "Аудит РК",
      untyped: "без типа",
      pageShort: (n) => `${n} стр.`,
      safe: "Безопасно",
      quarantined: "Карантин",
      quarantinedWithRisk: (risk) => `Карантин (${risk})`,
      notRun: "Не запускалась",
      redacted: (n) => `скрыто: ${n}`,
      noneFound: "Не найдено",
      failed: "Сбой",
      inProgress: "В работе",
      needsOcr: "Нужен OCR",
      blocked: "Заблокировано",
      skipped: "Пропущено",
      zeroIssues: "0 ошибок",
      issuesCount: ruPluralIssues,
      held: "На паузе",
      pending: "Ожидает",
    },
    inspector: {
      pagesCount: ruPluralPages,
      deleteDoc: "Удалить документ",
      confirmDelete: "Удалить",
      deleting: "Удаление…",
      cancel: "Отмена",
      deleteFailed: "Не удалось удалить документ.",
      tabsAria: "Разделы карточки документа",
      tabAudit: "Аудит",
      tabReview: "Решение аудитора",
      tabQa: "Вопросы по документу",
      recommendedAction: "Что делать:",
      actionLabel: "Действие:",
      expectedLabel: "Ожидалось:",
      inDocumentLabel: "В документе:",
      differenceLabel: "Разница:",
      technicalDetails: "Технические детали",
      technicalRuleIds: "Технические коды правил",
      uploadToRetry: "Загрузить PDF повторно",
      allChecksPassed: "Все проверки пройдены",
      allChecksPassedBody:
        "Арифметика, расчёт НДС, порядок дат и контрольные суммы БИН/IBAN Казахстана прошли без замечаний.",
      warningsFound: "Проверка пройдена с предупреждениями",
      discrepanciesFound: "Обнаружены расхождения при проверке",
      issuesCount: ruPluralIssues,
      fallbackDiscrepancyHint:
        "Одна или несколько проверок выявили проблему. Откройте «Технические детали» ниже для полного вывода.",
      extractedRecord: "Извлечённые данные",
      docNumber: "Номер документа",
      date: "Дата",
      deliveryDate: "Дата поставки",
      dueDate: "Срок оплаты",
      currency: "Валюта",
      subtotal: "Подытог",
      vatMode: "Режим НДС",
      vatAmount: "Сумма НДС",
      supplier: "Поставщик",
      buyer: "Покупатель",
      binIin: "БИН/ИИН",
      iban: "IBAN",
      vatModes: {
        standard_16: "НДС 16%",
        included_16: "В т.ч. НДС 16%",
        standard_12: "НДС 12%",
        included_12: "В т.ч. НДС 12%",
        standard_10: "Льготный НДС 10%",
        included_10: "В т.ч. НДС 10%",
        standard_5: "Льготный НДС 5%",
        included_5: "В т.ч. НДС 5%",
        zero_0: "НДС 0%",
        exempt: "Без НДС",
        other_tax: "Иной налог",
        unknown: "Не указан",
      },
      lineItemsTitle: (n) => `Позиции (${n})`,
      colDescription: "Наименование",
      colQty: "Кол-во",
      colUnitPrice: "Цена",
      colLineTotal: "Сумма",
      piiMaskedTitle: "ПДн замаскированы перед отправкой в LLM и RAG",
      fieldEvidence: "Подтверждение полей",
      pagePrefix: "стр.",
      noExtractedYet: "Структурированные данные для этого документа ещё не извлечены.",
      hitlTitle: "Решение аудитора (HITL)",
      currentStamp: "Текущее решение",
      unknown: "неизвестно",
      overridePrefix: "Исправление:",
      decisionLegend: "Решение",
      optApprove: "Одобрить",
      optOverride: "Изменить сумму",
      optReject: "Отклонить",
      reviewerLabel: "Аудитор",
      overrideTotalLabel: "Новая итоговая сумма",
      auditNotesLabel: "Комментарий аудитора",
      auditNotesPlaceholder: "Причина одобрения, корректировки или отклонения",
      saveDecision: "Сохранить решение",
      saving: "Сохранение…",
      savedDecision: (d) => `Решение сохранено: ${d}.`,
      saveDecisionError: "Не удалось сохранить решение аудитора.",
      overrideRequiredError: "Укажите новую итоговую сумму перед сохранением исправления.",
      extractionRunsTitle: (n) => `Запуски извлечения (${n})`,
      noRunsYet: "Запусков LLM-извлечения для этого документа пока нет.",
      colVersion: "Версия",
      colModel: "Модель",
      colLatency: "Время",
      colTokens: "Токены",
      immutableNote: "Исходный вывод модели не изменяется. Ручные правки хранятся отдельно.",
      qaPlaceholder: "Спросите про суммы, даты, штрафы, НДС (RU / KK / EN)",
      qaAria: "Задать вопрос по документу",
      askDoc: "Спросить",
      searching: "Поиск…",
      qaProcessedOnly:
        "Hybrid RAG Q&A доступен только после успешной обработки документа (статус «Обработан»).",
      qaMinLengthError: "Введите минимум 3 символа для вопроса.",
      qaFailedError: "Не удалось выполнить запрос Q&A.",
      qaEmptyHint:
        "Ответы строятся через гибридный поиск pgvector + текст с проверкой цитат и отказом при отсутствии фактов в документе.",
      quickQuestions: [
        "Какая итоговая сумма и режим НДС?",
        "Какой срок оплаты и есть ли пени/штрафы?",
        "Орындаушы қызмет көрсетуге қай күннен бастап кіріседі?",
        "Упоминается ли в документе оплата криптовалютой?",
      ],
    },
    landing: {
      navPipeline: "Конвейер",
      navCompliance: "Проверки и цифры",
      openWorkspace: "Панель файлов",
      backToHome: "На главную",
      statusOnline: (model) => `Онлайн · ${model} · Neon pgvector`,
      statusOffline: "Демо-режим · Neon pgvector",
      heroTitle: "Аудит счетов и договоров Казахстана",
      heroLead:
        "ИИ извлекает реквизиты из PDF, а детерминированный код проверяет арифметику, НДС 2026 (16% / 12% / 5% / 10%), БИН/ИИН и IBAN. Никаких слепых догадок: защита от инъекций, маскировка ПДн и цитаты из текста.",
      primaryCta: "Перейти к обработанным файлам",
      secondaryCta: "GitHub",
      ledgerTitle: "Текущие обработанные файлы",
      ledgerLive: "живой реестр",
      viewAll: "Открыть все",
      loadingLedger: "Загрузка последних записей…",
      emptyLedger: "В базе пока нет файлов. Откройте панель и загрузите первый PDF.",
      openPanelCta: "Открыть панель обработки",
      statDocs: "Документов",
      statAvgTime: "Среднее время",
      statModel: "Модель",
      secUnit: "с",
      heroChips: ["НДС 16% / 12% / 5% / 10%", "БИН mod-11", "IBAN mod-97", "PII Shield", "Hybrid RAG"],
      pipelineHeading: "Как проходит каждый PDF",
      pipelineSubheading:
        "Пять последовательных этапов отделяют вероятностное извлечение от строгой финансовой проверки.",
      pipelineStages: [
        {
          num: "01",
          title: "Приём и SHA-256",
          desc: "Быстрый разбор текста, детектор сканов и битого OCR, атомарная защита от дубликатов.",
        },
        {
          num: "02",
          title: "Безопасность и ПДн",
          desc: "Карантин prompt-injection до вызова модели и маскировка БИН/ИИН, IBAN, телефонов и email.",
        },
        {
          num: "03",
          title: "Маршрут и извлечение",
          desc: "Определение типа (счёт, договор, акт) и строгий JSON через Gemini API или локальный Qwen3-4B.",
        },
        {
          num: "04",
          title: "Детерминированный аудит",
          desc: "Проверка БИН/ИИН mod-11, KZ IBAN mod-97, арифметики строк, порядка дат и ставок НДС РК.",
        },
        {
          num: "05",
          title: "HITL и Hybrid RAG",
          desc: "Человекочитаемые объяснения, история решений аудитора и вопросы по пунктам с проверкой цитат.",
        },
      ],
      complianceHeading: "Что проверяет система",
      complianceChecks: [
        {
          title: "НДС РК 2026+ (Закон № 214-VIII ЗРК)",
          desc: "Стандартная ставка 16%, льготные 5% и 10%, а также историческая 12%, 0% и «Без НДС».",
        },
        {
          title: "Официальные контрольные суммы",
          desc: "Валидация 12-значных БИН/ИИН (mod-11) и 20-значных счетов KZ IBAN (ISO 13616 mod-97).",
        },
        {
          title: "Арифметика и хронология",
          desc: "Сверка «кол-во × цена = сумма», подытога, итога и порядка дат выписки, поставки и оплаты.",
        },
        {
          title: "Контроль угроз и приватности",
          desc: "Блокировка скрытых команд и обнуления сумм до обращения к ИИ, обратимое маскирование ПДн.",
        },
      ],
      benchmarksHeading: "Подтверждённые показатели",
      benchmarksSubheading:
        "Результаты из локальных отчётов репозитория (каждая метрика привязана к своей модели и выборке).",
      benchmarks: [
        {
          value: "99.2%",
          label: "Точность полей Golden Set",
          context: "Синтетика: 50 PDF счетов РК, Qwen2.5-3B (16/17 полей — 100%)",
        },
        {
          value: "12/12",
          label: "Hybrid RAG Recall@5 и цитирование",
          context: "Локальный BM25 + bge-m3: 3 реальных RU+KK договора, 4/4 отказов",
        },
        {
          value: "0.0%",
          label: "Ложнопринятых ошибок (doc_FAR)",
          context: "Blind Sample 4: 21 реальный PDF, Qwen3-4B (0/3 auto_accepted, 38.1% exact)",
        },
        {
          value: "1.6 с",
          label: "Латентность облачной экстракции",
          context: "Одиночный тест KZ_INV_050: Gemini 3.5 Flash-Lite (Vercel + Neon)",
        },
      ],
      closingTitle: "Готовы проверить документ?",
      closingSubtitle:
        "Откройте рабочую панель, чтобы просмотреть текущие обработанные файлы, разобрать расхождения или загрузить новый PDF до 4 МБ.",
      closingCta: "Открыть панель документов",
      footerNote: "KZ FinDoc · FastAPI · Next.js 16 · Neon pgvector · Gemini API / Ollama Qwen3-4B",
      recentSectionTitle: "Живой реестр обработанных документов",
      recentSectionSubtitle:
        "Реальные записи из базы Neon Postgres — нажмите на любую строку, чтобы открыть полный аудит в панели.",
      piiCardTitle: "Щит персональных данных (PII)",
      piiCardSubtitle:
        "До отправки текста в облачную LLM или векторную БД конфиденциальные значения заменяются безопасными маркерами.",
      taxCardTitle: "Налоговый кодекс РК 2026+",
      taxCardSubtitle: "Актуальные ставки НДС с 1 января 2026 года и обратная совместимость с историческими счетами.",
      taxStandardBadge: "стандарт 2026",
      dropzoneHint: "Перетащите PDF сюда",
      dropzoneSubhint: "до 4 МБ · мгновенный аудит",
    },
  },
  kk: {
    topBar: {
      docsCount: (n) => `${n} құжат`,
      needAttention: (n) => `${n} назар аударуды қажет етеді`,
      allClear: "бәрі дұрыс",
      avgLatency: (s) => `орт. ${s} с`,
      piiShield: "ДҚ қорғау",
      privacyDialogLabel: "Құпиялылық және дербес деректерді жасыру туралы",
      privacyTitle: "Gemini Free Tier құпиялылығы",
      privacyBody:
        "Құпия жұмыс файлдарын жүктемеңіз. Жүйе LLM мен RAG шақыруларынан бұрын БСН/ЖСН, IBAN, телефон және email деректерін автоматты түрде жасырады.",
      closePrivacy: "Құпиялылық хабарламасын жабу",
      switchToLight: "Жарық тақырыпқа ауысу",
      switchToDark: "Қараңғы тақырыпқа ауысу",
      languageGroupLabel: "Интерфейс тілін таңдау",
      uploadPdf: "PDF жүктеу",
      processing: "Өңделуде…",
      refreshLabel: "Құжаттар тізімі мен көрсеткіштерді жаңарту",
    },
    register: {
      ariaLabel: "Құжаттар тізілімі",
      searchPlaceholder: "Құжаттарды іздеу",
      searchAria: "Құжаттарды іздеу",
      filterStatusAria: "Мәртебе бойынша сүзгі",
      filterTypeAria: "Құжат түрі бойынша сүзгі",
      sortAria: "Құжаттарды сұрыптау",
      allStatus: "Барлық мәртебе",
      allTypes: "Барлық түрлер",
      actionFirst: "Алдымен мәселелі",
      newest: "Алдымен жаңалары",
      statusFailed: "Қате",
      statusQuarantined: "Карантин",
      statusProcessing: "Өңделуде",
      statusProcessed: "Өңделді",
      statusNeedsOcr: "OCR қажет",
      typeInvoice: "Шот",
      typeContract: "Шарт",
      typeAct: "Акт",
      noDocsTitle: "Құжаттар жүктелмеген",
      noMatchTitle: "Сәйкес құжат жоқ",
      noDocsHint: "PDF файлын (4 МБ дейін) осында апарыңыз немесе дискіден таңдаңыз.",
      noMatchHint: "Іздеу сұрауын немесе сүзгілерді өзгертіп көріңіз.",
      uploadPdfMax: "PDF жүктеу (4 МБ дейін)",
      unclassified: "Түрі белгісіз",
      dismissMessage: "Хабарламаны жабу",
    },
    emptyState: {
      dossierAria: "Құжат карточкасы",
      title: "Қаржылық құжаттар аудитінің панелі",
      subtitle:
        "Шоттар мен шарттардан деректерді шығаруды, ҚР БСН/ЖСН, IBAN және ҚҚС (16% / 12% / 5% / 10%) есебін тексеріңіз, аудитор шешімін тіркеп, Hybrid RAG арқылы сұрақ қойыңыз.",
      uploadPdfMax: "PDF жүктеу (4 МБ дейін)",
    },
    banners: {
      onlyPdfError: "Тек PDF файлдары қолдау көрсетіледі. .pdf файлын таңдап, қайта көріңіз.",
      fileTooLargeError: "Файл 4 МБ шегінен асып кетті. PDF-ті қысып немесе бөліп жүктеңіз.",
      uploadFailedError: "PDF жүктеу сәтсіз аяқталды. Қайта байқап көріңіз.",
      apiUnreachableError: "API сервері уақытша қолжетімсіз. Кейінірек қайталаңыз.",
      loadDossierError: "Құжат карточкасын жүктеу мүмкін болмады.",
      idempotentReplay: (name, status) => `Құжат бұрын жүктелген: ${name} (${status}).`,
      processedFile: (name, status) => `${name} файлы өңделді (${status}).`,
      deletedFile: (name) => `${name} құжаты жойылды.`,
    },
    badges: {
      gatePrefix: "Тексеру:",
      auditPrefix: "Аудит:",
      labels: {
        processed: "Өңделді",
        auto_accepted: "Автоқабылданды",
        approved: "Мақұлданды",
        grounded: "Расталды",
        valid: "Дұрыс",
        verified: "Тексерілді",
        edited: "Түзетілді",
        scanned_needs_ocr: "OCR қажет",
        processing: "Өңделуде",
        hybrid_pgvector: "Hybrid pgvector",
        hybrid_sqlite: "Гибридті іздеу",
        lexical_only: "Мәтіндік іздеу",
        needs_review: "Тексеру қажет",
        ambiguous: "Екіұшты",
        quarantined: "Карантин",
        refused: "Бас тартылды",
        failed: "Қате",
        rejected: "Қабылданбады",
        discrepancy: "Сәйкессіздік",
        pending: "Күтуде",
        missing: "Жоқ",
        invoice: "Шот",
        contract: "Шарт",
        act: "Акт",
      },
    },
    pipeline: {
      ariaLabel: "Құжатты өңдеу кезеңдері",
      ingest: "Қабылдау",
      guardrail: "Қорғау",
      piiShield: "ДҚ жасыру",
      extraction: "Шығару",
      kzAudit: "ҚР аудиті",
      untyped: "түрсіз",
      pageShort: (n) => `${n} бет`,
      safe: "Қауіпсіз",
      quarantined: "Карантин",
      quarantinedWithRisk: (risk) => `Карантин (${risk})`,
      notRun: "Іске қосылмады",
      redacted: (n) => `жасырылды: ${n}`,
      noneFound: "Табылмады",
      failed: "Ақау",
      inProgress: "Орындалуда",
      needsOcr: "OCR қажет",
      blocked: "Бұғатталды",
      skipped: "Өткізілді",
      zeroIssues: "0 қате",
      issuesCount: (n) => `${n} сәйкессіздік`,
      held: "Тоқтатылды",
      pending: "Күтуде",
    },
    inspector: {
      pagesCount: (n) => `${n} бет`,
      deleteDoc: "Құжатты жою",
      confirmDelete: "Жою",
      deleting: "Жойылуда…",
      cancel: "Бас тарту",
      deleteFailed: "Құжатты жою мүмкін болмады.",
      tabsAria: "Құжат карточкасының бөлімдері",
      tabAudit: "Аудит",
      tabReview: "Аудитор шешімі",
      tabQa: "Құжат бойынша сұрақтар",
      recommendedAction: "Не істеу керек:",
      actionLabel: "Әрекет:",
      expectedLabel: "Күтілген:",
      inDocumentLabel: "Құжатта:",
      differenceLabel: "Айырмашылық:",
      technicalDetails: "Техникалық мәліметтер",
      technicalRuleIds: "Ережелердің техникалық кодтары",
      uploadToRetry: "PDF қайта жүктеу",
      allChecksPassed: "Барлық тексерулер өтті",
      allChecksPassedBody:
        "Арифметика, ҚҚС есебі, күндер реті және Қазақстанның БСН/IBAN бақылау сандары сәтті тексерілді.",
      warningsFound: "Ескертулермен өтті",
      discrepanciesFound: "Тексеру кезінде сәйкессіздіктер табылды",
      issuesCount: (n) => `${n} сәйкессіздік`,
      fallbackDiscrepancyHint:
        "Бір немесе бірнеше тексеру мәселе анықтады. Толық ақпарат төмендегі «Техникалық мәліметтер» бөлімінде.",
      extractedRecord: "Шығарылған деректер",
      docNumber: "Құжат нөмірі",
      date: "Күні",
      deliveryDate: "Жеткізу күні",
      dueDate: "Төлем мерзімі",
      currency: "Валюта",
      subtotal: "Аралық сома",
      vatMode: "ҚҚС режимі",
      vatAmount: "ҚҚС сомасы",
      supplier: "Жеткізуші",
      buyer: "Сатып алушы",
      binIin: "БСН/ЖСН",
      iban: "IBAN",
      vatModes: {
        standard_16: "ҚҚС 16%",
        included_16: "ҚҚС 16% қоса",
        standard_12: "ҚҚС 12%",
        included_12: "ҚҚС 12% қоса",
        standard_10: "Жеңілдікті ҚҚС 10%",
        included_10: "ҚҚС 10% қоса",
        standard_5: "Жеңілдікті ҚҚС 5%",
        included_5: "ҚҚС 5% қоса",
        zero_0: "ҚҚС 0%",
        exempt: "ҚҚС-сыз",
        other_tax: "Басқа салық",
        unknown: "Көрсетілмеген",
      },
      lineItemsTitle: (n) => `Тауар/қызмет жолдары (${n})`,
      colDescription: "Атауы",
      colQty: "Саны",
      colUnitPrice: "Бағасы",
      colLineTotal: "Сомасы",
      piiMaskedTitle: "Дербес деректер LLM және RAG-ке жіберер алдында жасырылды",
      fieldEvidence: "Өрістер дәлелі",
      pagePrefix: "бет",
      noExtractedYet: "Бұл құжаттан құрылымдалған деректер әлі шығарылмаған.",
      hitlTitle: "Аудитор шешімі (HITL)",
      currentStamp: "Ағымдағы шешім",
      unknown: "белгісіз",
      overridePrefix: "Түзету:",
      decisionLegend: "Шешім",
      optApprove: "Мақұлдау",
      optOverride: "Соманы өзгерту",
      optReject: "Қабылдамау",
      reviewerLabel: "Аудитор",
      overrideTotalLabel: "Жаңа қорытынды сома",
      auditNotesLabel: "Аудитор пікірі",
      auditNotesPlaceholder: "Мақұлдау, түзету немесе қабылдамау себебі",
      saveDecision: "Шешімді сақтау",
      saving: "Сақталуда…",
      savedDecision: (d) => `Шешім сақталды: ${d}.`,
      saveDecisionError: "Аудитор шешімін сақтау мүмкін болмады.",
      overrideRequiredError: "Түзетуді сақтамас бұрын жаңа қорытынды соманы енгізіңіз.",
      extractionRunsTitle: (n) => `Шығару әрекеттері (${n})`,
      noRunsYet: "Бұл құжат бойынша LLM іске қосылмаған.",
      colVersion: "Нұсқа",
      colModel: "Модель",
      colLatency: "Уақыт",
      colTokens: "Токендер",
      immutableNote: "Модельдің бастапқы нәтижесі өзгермейді. Қолмен енгізілген түзетулер бөлек сақталады.",
      qaPlaceholder: "Сома, күн, айыппұл, ҚҚС туралы сұраңыз (RU / KK / EN)",
      qaAria: "Құжат бойынша сұрақ қою",
      askDoc: "Сұрау",
      searching: "Іздеу…",
      qaProcessedOnly:
        "Hybrid RAG Q&A тек құжат сәтті өңделгеннен кейін қолжетімді («Өңделді» мәртебесі).",
      qaMinLengthError: "Сұрақ үшін кемінде 3 таңба енгізіңіз.",
      qaFailedError: "Q&A сұрауын орындау мүмкін болмады.",
      qaEmptyHint:
        "Жауаптар pgvector гибридті іздеуі мен дәйексөзді тексеру арқылы беріледі, дерек жоқ болса жүйе жауап беруден бас тартады.",
      quickQuestions: [
        "Қорытынды сомасы мен ҚҚС режимі қандай?",
        "Орындаушы қызмет көрсетуге қай күннен бастап кіріседі?",
        "Төлем мерзімі мен айыппұл/өсімпұл шарттары бар ма?",
        "Құжатта криптовалютамен төлеу туралы жазылған ба?",
      ],
    },
    landing: {
      navPipeline: "Конвейер",
      navCompliance: "Тексерулер мен сандар",
      openWorkspace: "Файлдар панелі",
      backToHome: "Басты бетке",
      statusOnline: (model) => `Онлайн · ${model} · Neon pgvector`,
      statusOffline: "Демо-режим · Neon pgvector",
      heroTitle: "Қазақстан шоттары мен шарттарының аудиті",
      heroLead:
        "ЖИ PDF құжатынан деректемелерді шығарады, ал детерминирленген код арифметиканы, 2026 ҚҚС (16% / 12% / 5% / 10%), БСН/ЖСН және IBAN тексереді. Инъекциядан қорғау, ДҚ жасыру және мәтіннен дәйексөздер.",
      primaryCta: "Өңделген файлдарға өту",
      secondaryCta: "GitHub",
      ledgerTitle: "Өңделген ағымдағы файлдар",
      ledgerLive: "тірі тізілім",
      viewAll: "Барлығын ашу",
      loadingLedger: "Соңғы жазбалар жүктелуде…",
      emptyLedger: "Дерекқорда әзірге файлдар жоқ. Панельді ашып, алғашқы PDF жүктеңіз.",
      openPanelCta: "Өңдеу панелін ашу",
      statDocs: "Құжаттар",
      statAvgTime: "Орташа уақыт",
      statModel: "Модель",
      secUnit: "с",
      heroChips: ["ҚҚС 16% / 12% / 5% / 10%", "БСН mod-11", "IBAN mod-97", "PII Shield", "Hybrid RAG"],
      pipelineHeading: "Әрбір PDF қалай өтеді",
      pipelineSubheading:
        "Бес кезең ықтималдық шығаруды қатаң қаржылық тексеруден ажыратады.",
      pipelineStages: [
        {
          num: "01",
          title: "Қабылдау және SHA-256",
          desc: "Мәтінді жылдам оқу, сканер мен ақаулы OCR анықтау, қайталамалардан қорғау.",
        },
        {
          num: "02",
          title: "Қауіпсіздік және ДҚ",
          desc: "Модельге дейін prompt-injection карантині, БСН/ЖСН, IBAN, телефон мен email жасыру.",
        },
        {
          num: "03",
          title: "Бағыттау және шығару",
          desc: "Түрін анықтау (шот, шарт, акт) және Gemini API не локальді Qwen3-4B арқылы JSON алу.",
        },
        {
          num: "04",
          title: "Детерминирленген аудит",
          desc: "БСН/ЖСН mod-11, KZ IBAN mod-97, жол арифметикасы, күндер реті мен ҚҚС тексеруі.",
        },
        {
          num: "05",
          title: "HITL және Hybrid RAG",
          desc: "Түсінікті қате сипаттамалары, аудитор шешімдері және дәйексөзбен жауап беретін Q&A.",
        },
      ],
      complianceHeading: "Жүйе нені тексереді",
      complianceChecks: [
        {
          title: "ҚР ҚҚС 2026+ (№ 214-VIII ЗРК Заңы)",
          desc: "Стандартты 16%, жеңілдікті 5% және 10%, сондай-ақ тарихи 12%, 0% және «ҚҚС-сыз».",
        },
        {
          title: "Ресми бақылау сандары",
          desc: "12 таңбалы БСН/ЖСН (mod-11) және 20 таңбалы KZ IBAN (ISO 13616 mod-97) валидациясы.",
        },
        {
          title: "Арифметика және мерзімдер",
          desc: "«Саны × бағасы = сома», аралық/қорытынды сома және шот, жеткізу, төлем күндерін салыстыру.",
        },
        {
          title: "Қауіпсіздік және құпиялылық",
          desc: "Жасырын бұйрықтар мен соманы нөлдеуді ЖИ-ге жеткізбей бұғаттау, ДҚ қайтымды жасыру.",
        },
      ],
      benchmarksHeading: "Расталған көрсеткіштер",
      benchmarksSubheading:
        "Репозиторий есептерінен алынған нәтижелер (әр көрсеткіш өз моделі мен іріктемесіне бекітілген).",
      benchmarks: [
        {
          value: "99.2%",
          label: "Golden Set өрістер дәлдігі",
          context: "Синтетика: 50 ҚР PDF шот, Qwen2.5-3B (16/17 өріс — 100%)",
        },
        {
          value: "12/12",
          label: "Hybrid RAG Recall@5 және дәйексөз",
          context: "Локальді BM25 + bge-m3: 3 нақты RU+KK шарт, 4/4 бас тарту",
        },
        {
          value: "0.0%",
          label: "Қате автоқабылдау (doc_FAR)",
          context: "Blind Sample 4: 21 нақты PDF, Qwen3-4B (0/3 auto_accepted, 38.1% exact)",
        },
        {
          value: "1.6 с",
          label: "Бұлттық шығару жылдамдығы",
          context: "Бір шот KZ_INV_050 сынағы: Gemini 3.5 Flash-Lite (Vercel + Neon)",
        },
      ],
      closingTitle: "Құжатты тексеруге дайынсыз ба?",
      closingSubtitle:
        "Ағымдағы өңделген файлдарды көру, сәйкессіздіктерді талдау немесе 4 МБ дейінгі жаңа PDF жүктеу үшін панельді ашыңыз.",
      closingCta: "Құжаттар панелін ашу",
      footerNote: "KZ FinDoc · FastAPI · Next.js 16 · Neon pgvector · Gemini API / Ollama Qwen3-4B",
      recentSectionTitle: "Өңделген құжаттардың тірі тізілімі",
      recentSectionSubtitle:
        "Neon Postgres дерекқорынан нақты жазбалар — толық аудитті ашу үшін кез келген жолды басыңыз.",
      piiCardTitle: "Дербес деректер қалқаны (PII)",
      piiCardSubtitle:
        "Мәтінді бұлттық LLM немесе векторлық ДҚ-ға жібермес бұрын құпия өрістер қауіпсіз белгілермен ауыстырылады.",
      taxCardTitle: "ҚР Салық кодексі 2026+",
      taxCardSubtitle: "2026 жылғы 1 қаңтардан бастап өзекті ҚҚС мөлшерлемелері және бұрынғы шоттармен үйлесімділік.",
      taxStandardBadge: "2026 стандарты",
      dropzoneHint: "PDF файлын осында апарыңыз",
      dropzoneSubhint: "4 МБ дейін · жедел аудит",
    },
  },
  en: {
    topBar: {
      docsCount: (n) => `${n} docs`,
      needAttention: (n) => `${n} need attention`,
      allClear: "all clear",
      avgLatency: (s) => `avg ${s}s`,
      piiShield: "PII shield",
      privacyDialogLabel: "Privacy and PII masking details",
      privacyTitle: "Gemini Free Tier privacy",
      privacyBody:
        "Do not upload confidential production files. PII masking automatically redacts KZ BIN/IIN, IBAN, phone numbers, and emails before LLM and RAG embedding calls.",
      closePrivacy: "Close privacy details",
      switchToLight: "Switch to light mode",
      switchToDark: "Switch to dark mode",
      languageGroupLabel: "Interface language selector",
      uploadPdf: "Upload PDF",
      processing: "Processing…",
      refreshLabel: "Refresh documents and metrics",
    },
    register: {
      ariaLabel: "Document register",
      searchPlaceholder: "Search documents",
      searchAria: "Search documents",
      filterStatusAria: "Filter by status",
      filterTypeAria: "Filter by document type",
      sortAria: "Sort documents",
      allStatus: "All status",
      allTypes: "All types",
      actionFirst: "Action first",
      newest: "Newest",
      statusFailed: "Failed",
      statusQuarantined: "Quarantined",
      statusProcessing: "Processing",
      statusProcessed: "Processed",
      statusNeedsOcr: "Needs OCR",
      typeInvoice: "Invoice",
      typeContract: "Contract",
      typeAct: "Act",
      noDocsTitle: "No documents loaded",
      noMatchTitle: "No matching documents",
      noDocsHint: "Drop a PDF (4 MB max) into this register or choose a file to start.",
      noMatchHint: "Adjust search or filters to view other records.",
      uploadPdfMax: "Upload PDF (4 MB max)",
      unclassified: "Unclassified",
      dismissMessage: "Dismiss message",
    },
    emptyState: {
      dossierAria: "Document dossier",
      title: "Financial document compliance workbench",
      subtitle:
        "Inspect invoice and contract extractions, check Kazakhstan BIN/IIN, IBAN, and KZ VAT (16% / 12% / 5% / 10%) math, log immutable HITL decisions, and query clauses with grounded Hybrid RAG.",
      uploadPdfMax: "Upload PDF (4 MB max)",
    },
    banners: {
      onlyPdfError: "Only PDF files are supported. Choose a .pdf document and try again.",
      fileTooLargeError:
        "File exceeds the 4 MB upload limit. Compress or split the PDF before uploading.",
      uploadFailedError: "PDF upload failed. Please retry.",
      apiUnreachableError: "Unable to reach the backend API. Retry in a moment.",
      loadDossierError: "Failed to load document dossier.",
      idempotentReplay: (name, status) => `Idempotent replay: ${name} (${status}).`,
      processedFile: (name, status) => `Processed ${name} (${status}).`,
      deletedFile: (name) => `Deleted ${name}.`,
    },
    badges: {
      gatePrefix: "Gate:",
      auditPrefix: "Audit:",
      labels: {
        processed: "Processed",
        auto_accepted: "Auto-accepted",
        approved: "Approved",
        grounded: "Grounded",
        valid: "Valid",
        verified: "Verified",
        edited: "Edited",
        scanned_needs_ocr: "Needs OCR",
        processing: "Processing",
        hybrid_pgvector: "Hybrid pgvector",
        hybrid_sqlite: "Hybrid lexical",
        lexical_only: "Lexical only",
        needs_review: "Needs review",
        ambiguous: "Ambiguous",
        quarantined: "Quarantined",
        refused: "Refused",
        failed: "Failed",
        rejected: "Rejected",
        discrepancy: "Discrepancy",
        pending: "Pending",
        missing: "Missing",
        invoice: "Invoice",
        contract: "Contract",
        act: "Act",
      },
    },
    pipeline: {
      ariaLabel: "Document processing pipeline stages",
      ingest: "Ingest",
      guardrail: "Guardrail",
      piiShield: "PII shield",
      extraction: "Extraction",
      kzAudit: "KZ audit",
      untyped: "untyped",
      pageShort: (n) => `${n}p`,
      safe: "Safe",
      quarantined: "Quarantined",
      quarantinedWithRisk: (risk) => `Quarantined (${risk})`,
      notRun: "Not run",
      redacted: (n) => `${n} redacted`,
      noneFound: "None found",
      failed: "Failed",
      inProgress: "In progress",
      needsOcr: "Needs OCR",
      blocked: "Blocked",
      skipped: "Skipped",
      zeroIssues: "0 issues",
      issuesCount: (n) => `${n} ${n === 1 ? "issue" : "issues"}`,
      held: "Held",
      pending: "Pending",
    },
    inspector: {
      pagesCount: (n) => `${n} ${n === 1 ? "page" : "pages"}`,
      deleteDoc: "Delete document",
      confirmDelete: "Confirm delete",
      deleting: "Deleting…",
      cancel: "Cancel",
      deleteFailed: "Failed to delete document.",
      tabsAria: "Document dossier views",
      tabAudit: "Audit sheet",
      tabReview: "HITL decision",
      tabQa: "Contract Q&A",
      recommendedAction: "Recommended action:",
      actionLabel: "Action:",
      expectedLabel: "Expected:",
      inDocumentLabel: "In document:",
      differenceLabel: "Difference:",
      technicalDetails: "Technical details",
      technicalRuleIds: "Technical rule IDs",
      uploadToRetry: "Upload PDF to retry",
      allChecksPassed: "All compliance checks passed",
      allChecksPassedBody:
        "Arithmetic, VAT calculation, date order, and Kazakhstan BIN/IBAN checks all passed with no issues.",
      warningsFound: "Passed with warnings",
      discrepanciesFound: "Discrepancies found during audit",
      issuesCount: (n) => `${n} ${n === 1 ? "issue" : "issues"}`,
      fallbackDiscrepancyHint:
        "One or more compliance checks flagged this document. Open Technical details below for the full rule output.",
      extractedRecord: "Extracted record",
      docNumber: "Document no.",
      date: "Date",
      deliveryDate: "Delivery date",
      dueDate: "Due date",
      currency: "Currency",
      subtotal: "Subtotal",
      vatMode: "VAT mode",
      vatAmount: "VAT amount",
      supplier: "Supplier",
      buyer: "Buyer",
      binIin: "BIN/IIN",
      iban: "IBAN",
      vatModes: {
        standard_16: "Standard 16%",
        included_16: "Included 16%",
        standard_12: "Standard 12%",
        included_12: "Included 12%",
        standard_10: "Reduced 10%",
        included_10: "Included 10%",
        standard_5: "Reduced 5%",
        included_5: "Included 5%",
        zero_0: "0% VAT",
        exempt: "Exempt",
        other_tax: "Other tax",
        unknown: "Not specified",
      },
      lineItemsTitle: (n) => `Line items (${n})`,
      colDescription: "Description",
      colQty: "Qty",
      colUnitPrice: "Unit price",
      colLineTotal: "Line total",
      piiMaskedTitle: "PII masked before LLM and RAG calls",
      fieldEvidence: "Field evidence",
      pagePrefix: "p.",
      noExtractedYet: "No structured financial record has been extracted for this document yet.",
      hitlTitle: "Human-in-the-loop decision",
      currentStamp: "Current audit stamp",
      unknown: "unknown",
      overridePrefix: "Override:",
      decisionLegend: "Decision",
      optApprove: "Approve",
      optOverride: "Override total",
      optReject: "Reject",
      reviewerLabel: "Reviewer",
      overrideTotalLabel: "Override total amount",
      auditNotesLabel: "Audit notes",
      auditNotesPlaceholder: "Reason for approval, correction, or rejection",
      saveDecision: "Save audit decision",
      saving: "Saving…",
      savedDecision: (d) => `Saved audit decision: ${d}.`,
      saveDecisionError: "Failed to save audit decision.",
      overrideRequiredError: "Enter an override total amount before saving an edited decision.",
      extractionRunsTitle: (n) => `Extraction runs (${n})`,
      noRunsYet: "No LLM extraction runs recorded for this document.",
      colVersion: "Version",
      colModel: "Model",
      colLatency: "Latency",
      colTokens: "Tokens",
      immutableNote:
        "Original extraction outputs stay immutable. Human overrides are recorded separately.",
      qaPlaceholder: "Ask about amounts, dates, penalties, VAT (RU / KK / EN)",
      qaAria: "Ask a question about this document",
      askDoc: "Ask document",
      searching: "Searching…",
      qaProcessedOnly:
        "Hybrid RAG Q&A is available only after a document finishes with status Processed.",
      qaMinLengthError: "Enter at least 3 characters to ask a question.",
      qaFailedError: "Q&A request failed.",
      qaEmptyHint:
        "Answers run hybrid pgvector and lexical retrieval with deterministic quote verification, refusing when the document has no supporting text.",
      quickQuestions: [
        "What is the total amount and VAT mode?",
        "Какой срок оплаты и есть ли пени/штрафы?",
        "Орындаушы қызмет көрсетуге қай күннен бастап кіріседі?",
        "Does this document mention Bitcoin or cryptocurrency payments?",
      ],
    },
    landing: {
      navPipeline: "Pipeline",
      navCompliance: "Checks & metrics",
      openWorkspace: "Workspace",
      backToHome: "Back to overview",
      statusOnline: (model) => `Online · ${model} · Neon pgvector`,
      statusOffline: "Demo mode · Neon pgvector",
      heroTitle: "Kazakhstan invoice & contract audit",
      heroLead:
        "AI extracts structured fields from PDFs while deterministic code verifies arithmetic, 2026 KZ VAT (16% / 12% / 5% / 10%), BIN/IIN, and IBAN. Guardrailed against prompt injection, PII-masked, and citation-grounded.",
      primaryCta: "Open processed files",
      secondaryCta: "GitHub",
      ledgerTitle: "Recent processed files",
      ledgerLive: "live ledger",
      viewAll: "View all",
      loadingLedger: "Loading latest documents…",
      emptyLedger: "No documents stored yet. Open the workspace to upload your first PDF.",
      openPanelCta: "Open audit workspace",
      statDocs: "Documents",
      statAvgTime: "Avg latency",
      statModel: "Model",
      secUnit: "s",
      heroChips: ["VAT 16% / 12% / 5% / 10%", "BIN mod-11", "IBAN mod-97", "PII Shield", "Hybrid RAG"],
      pipelineHeading: "How every PDF is processed",
      pipelineSubheading:
        "Five stages keep probabilistic extraction strictly separated from financial verification.",
      pipelineStages: [
        {
          num: "01",
          title: "Ingest & SHA-256",
          desc: "Fast text-layer parse, scan and garbled-OCR detection, atomic duplicate protection.",
        },
        {
          num: "02",
          title: "Guardrail & PII",
          desc: "Prompt-injection quarantine before the LLM plus BIN/IIN, IBAN, phone, and email redaction.",
        },
        {
          num: "03",
          title: "Route & extract",
          desc: "Classify invoice, contract, or act and emit strict JSON via Gemini API or local Qwen3-4B.",
        },
        {
          num: "04",
          title: "Deterministic audit",
          desc: "BIN/IIN mod-11, KZ IBAN mod-97, row math, date chronology, and KZ VAT rate checks.",
        },
        {
          num: "05",
          title: "HITL & Hybrid RAG",
          desc: "Plain-language explanations, immutable audit trail, and citation-verified contract Q&A.",
        },
      ],
      complianceHeading: "What the engine verifies",
      complianceChecks: [
        {
          title: "KZ VAT 2026+ (Law No. 214-VIII ZRK)",
          desc: "Standard 16%, reduced 5% and 10%, plus legacy 12%, 0%, and VAT-exempt invoices.",
        },
        {
          title: "Official check digits",
          desc: "12-digit KZ BIN/IIN mod-11 validation and 20-char KZ IBAN ISO 13616 mod-97 checksums.",
        },
        {
          title: "Arithmetic & date order",
          desc: "Row qty × price = total, subtotal, grand total, and issue/delivery/due date ordering.",
        },
        {
          title: "Security & privacy gates",
          desc: "Blocks hidden directives and zero-total tampering prior to AI calls, masks PII reversibly.",
        },
      ],
      benchmarksHeading: "Measured benchmarks",
      benchmarksSubheading:
        "Numbers from repository reports (each metric lists its exact model and dataset scope).",
      benchmarks: [
        {
          value: "99.2%",
          label: "Golden Set field accuracy",
          context: "Synthetic: 50 KZ PDF invoices, Qwen2.5-3B (16/17 fields at 100%)",
        },
        {
          value: "12/12",
          label: "Hybrid RAG Recall@5 & grounding",
          context: "Local BM25 + bge-m3: 3 real RU+KK contracts, 4/4 honest refusals",
        },
        {
          value: "0.0%",
          label: "False acceptance rate (doc_FAR)",
          context: "Blind Sample 4: 21 real PDFs, Qwen3-4B (0/3 auto_accepted, 38.1% exact)",
        },
        {
          value: "1.6 s",
          label: "Cloud extraction latency",
          context: "Single live check KZ_INV_050: Gemini 3.5 Flash-Lite (Vercel + Neon)",
        },
      ],
      closingTitle: "Ready to inspect a document?",
      closingSubtitle:
        "Open the workspace to review processed files, inspect discrepancies, or upload a new PDF up to 4 MB.",
      closingCta: "Open document workspace",
      footerNote: "KZ FinDoc · FastAPI · Next.js 16 · Neon pgvector · Gemini API / Ollama Qwen3-4B",
      recentSectionTitle: "Live processed documents",
      recentSectionSubtitle:
        "Real records from Neon Postgres — click any row to jump directly into its full audit dossier.",
      piiCardTitle: "PII redaction shield",
      piiCardSubtitle:
        "Sensitive Kazakhstan identifiers are replaced with reversible placeholders before any cloud LLM or RAG call.",
      taxCardTitle: "Kazakhstan Tax Code 2026+",
      taxCardSubtitle: "Supports the updated 2026 VAT rates alongside legacy 12% historical invoices.",
      taxStandardBadge: "2026 standard",
      dropzoneHint: "Drop a PDF here",
      dropzoneSubhint: "4 MB max · instant audit",
    },
  },
};
