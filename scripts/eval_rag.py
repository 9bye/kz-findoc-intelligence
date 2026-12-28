"""Live RAG Evaluation Benchmark for Phase 7 (Hybrid RRF vs BM25 vs Vector-only).

Evaluates 16 verified RU/KK questions (12 answerable + 4 unanswerable) across 3 real
multi-page bilingual Kazakhstan contracts (52 pages total) using local Ollama
``bge-m3`` embeddings + ``qwen3:4b-instruct-2507-q4_K_M`` grounded Q&A.
"""

from __future__ import annotations

import json
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from invoice_intelligence.config import Settings  # noqa: E402
from invoice_intelligence.parser import parse_pdf  # noqa: E402
from invoice_intelligence.rag import (  # noqa: E402
    ContractQAEngine,
    OllamaEmbeddingProvider,
    chunk_parsed_document,
    cosine_similarity,
    hybrid_rank_chunks,
)

CONTRACTS: dict[str, Path] = {
    "uraloil": REPO_ROOT / "data/holdout_s4/pdfs/s4_a02_uraloil_shart_kz.pdf",
    "zakupsk": REPO_ROOT / "data/holdout_s4/pdfs/s4_a05_zakupsk_oferta_kzru.pdf",
    "vku": REPO_ROOT / "data/holdout_s3/pdfs/s3_a06_vku_egov_contract.pdf",
}

# 12 answerable (RU + KK) + 4 unanswerable questions verified directly from source PDFs.
EVAL_QUESTIONS: list[dict[str, Any]] = [
    # --- UralOil (24p RU+KK Samruk-Kazyna draft contract) ---
    {
        "id": "u_01",
        "doc": "uraloil",
        "lang": "ru",
        "answerable": True,
        "question": (
            "Какая пеня предусмотрена за просрочку сроков оказания услуг "
            "Исполнителем и какой максимум?"
        ),
        "expected_pages": [4, 16],
        "expected_facts": ["0,1", "10"],
    },
    {
        "id": "u_02",
        "doc": "uraloil",
        "lang": "ru",
        "answerable": True,
        "question": (
            "В течение скольких рабочих дней сторона должна письменно уведомить "
            "о Новых Санкциях?"
        ),
        "expected_pages": [8, 20],
        "expected_facts": ["2"],
    },
    {
        "id": "u_03",
        "doc": "uraloil",
        "lang": "ru",
        "answerable": True,
        "question": "Какая общая сумма закупки указана в Приложении №1?",
        "expected_pages": [10, 22],
        "expected_facts": ["3 451 734"],
    },
    {
        "id": "u_04",
        "doc": "uraloil",
        "lang": "kk",
        "answerable": True,
        "question": "Орындаушы қызмет көрсетуге қай күннен бастап кіріседі?",
        "expected_pages": [1, 13],
        "expected_facts": ["01.01.2024"],
    },
    {
        "id": "u_05",
        "doc": "uraloil",
        "lang": "ru",
        "answerable": True,
        "question": "Сколько экземпляров договора составлено на русском и казахском языках?",
        "expected_pages": [8, 20],
        "expected_facts": ["4"],
    },
    {
        "id": "u_06",
        "doc": "uraloil",
        "lang": "ru",
        "answerable": False,
        "question": "Какой номер банковской карты Visa директора Исполнителя указан в договоре?",
        "expected_pages": [],
        "expected_facts": [],
    },
    # --- Zakupsk / Intergas (10p RU+KK Samruk-Kazyna supplementary agreement) ---
    {
        "id": "z_01",
        "doc": "zakupsk",
        "lang": "ru",
        "answerable": True,
        "question": (
            "На основании какой генеральной доверенности действует директор "
            "УМГ Атырау Еримбетов?"
        ),
        "expected_pages": [1, 6],
        "expected_facts": ["120-068/23"],
    },
    {
        "id": "z_02",
        "doc": "zakupsk",
        "lang": "ru",
        "answerable": True,
        "question": "Какая сумма указана в Приложении №1 и предусмотрена ли предоплата?",
        "expected_pages": [2, 7],
        "expected_facts": ["475", "0%"],
    },
    {
        "id": "z_03",
        "doc": "zakupsk",
        "lang": "kk",
        "answerable": True,
        "question": "Полиграфиялық қызмет көрсетудің мерзімі қай күнге дейін белгіленген?",
        "expected_pages": [2, 3, 7, 8],
        "expected_facts": ["30.09.2024"],
    },
    {
        "id": "z_04",
        "doc": "zakupsk",
        "lang": "ru",
        "answerable": True,
        "question": (
            "Кто занимает должность начальника юридического отдела среди "
            "подписывающих лиц?"
        ),
        "expected_pages": [10],
        "expected_facts": ["Махм"],
    },
    {
        "id": "z_05",
        "doc": "zakupsk",
        "lang": "ru",
        "answerable": False,
        "question": (
            "Какая процентная ставка банковского кредита и срок ипотеки "
            "указаны в соглашении?"
        ),
        "expected_pages": [],
        "expected_facts": [],
    },
    # --- VKU e-gov contract (18p RU+KK) ---
    {
        "id": "v_01",
        "doc": "vku",
        "lang": "ru",
        "answerable": True,
        "question": "Какова общая сумма договора по пункту 2.1?",
        "expected_pages": [2, 10],
        "expected_facts": ["1 500 000"],
    },
    {
        "id": "v_02",
        "doc": "vku",
        "lang": "ru",
        "answerable": True,
        "question": "В течение скольких календарных дней Заказчик производит оплату по пункту 2.2?",
        "expected_pages": [2, 10],
        "expected_facts": ["30"],
    },
    {
        "id": "v_03",
        "doc": "vku",
        "lang": "ru",
        "answerable": True,
        "question": "До какой даты действует договор согласно пункту 8.1?",
        "expected_pages": [6, 14],
        "expected_facts": ["2024-12-31"],
    },
    {
        "id": "v_04",
        "doc": "vku",
        "lang": "ru",
        "answerable": False,
        "question": (
            "Какой размер годовой дивидендной выплаты акционерам установлен "
            "этим договором?"
        ),
        "expected_pages": [],
        "expected_facts": [],
    },
    {
        "id": "v_05",
        "doc": "vku",
        "lang": "kk",
        "answerable": False,
        "question": "Осы шартта криптовалютамен (Bitcoin) төлеу мүмкіндігі көрсетілген бе?",
        "expected_pages": [],
        "expected_facts": [],
    },
]


def _gpu_info() -> str:
    proc = subprocess.run(
        [
            "nvidia-smi",
            "--query-gpu=name,memory.total,memory.free",
            "--format=csv,noheader",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.stdout.strip()


def _vector_only_top_k(
    chunks: list[dict[str, Any]],
    q_vec: list[float],
    top_k: int,
) -> list[int]:
    scored = [
        (
            cosine_similarity(q_vec, c["embedding_json"]),
            int(c["page_number"]),
            int(c["chunk_index"]),
        )
        for c in chunks
    ]
    scored.sort(key=lambda x: (-x[0], x[2]))
    return [page for _, page, _ in scored[:top_k]]


def _fact_hit(answer_text: str, expected_facts: list[str]) -> bool:
    if not expected_facts:
        return False
    norm_ans = " ".join(answer_text.lower().replace("\u00a0", " ").split())
    norm_ans_nospace = norm_ans.replace(" ", "")
    for fact in expected_facts:
        f_low = fact.lower()
        f_nospace = f_low.replace(" ", "")
        if f_low not in norm_ans and f_nospace not in norm_ans_nospace:
            return False
    return True


def _p95(values: list[float]) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = min(len(s) - 1, max(0, int(round((len(s) - 1) * 0.95))))
    return round(s[idx], 2)


def main() -> int:
    settings = Settings(_env_file=None, llm_provider="local")
    embedder = OllamaEmbeddingProvider(
        base_url=settings.ollama_base_url,
        model=settings.ollama_embed_model,
        timeout=180.0,
        batch_size=16,
        unload_after_batch=True,
    )
    qa_engine = ContractQAEngine(settings)

    gpu_start = _gpu_info()
    print(f"[RAG-EVAL] gpu_start={gpu_start}", flush=True)
    print(f"[RAG-EVAL] embedder={embedder.model_name} llm={qa_engine.model_name}", flush=True)

    # Step 1: Parse, PII-mask, chunk, and embed all 3 real contracts.
    doc_chunks: dict[str, list[dict[str, Any]]] = {}
    doc_stats: dict[str, dict[str, Any]] = {}
    for doc_key, pdf_path in CONTRACTS.items():
        t0 = time.perf_counter()
        parsed = parse_pdf(pdf_path)
        chunks = chunk_parsed_document(
            parsed,
            chunk_size=settings.rag_chunk_size,
            chunk_overlap=settings.rag_chunk_overlap,
            mask_pii_enabled=True,
        )
        vecs = embedder.embed_texts([c.content for c in chunks])
        emb_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        doc_chunks[doc_key] = [
            {
                "id": c.chunk_index,
                "chunk_index": c.chunk_index,
                "page_number": c.page_number,
                "section_heading": c.section_heading,
                "content": c.content,
                "embedding_json": vecs[i],
            }
            for i, c in enumerate(chunks)
        ]
        doc_stats[doc_key] = {
            "filename": pdf_path.name,
            "pages": parsed.page_count,
            "chunks": len(chunks),
            "embed_dim": len(vecs[0]) if vecs else 0,
            "index_ms": emb_ms,
        }
        print(
            f"[RAG-EVAL] indexed {doc_key}: {parsed.page_count}p -> {len(chunks)} chunks "
            f"(dim={len(vecs[0]) if vecs else 0}) in {emb_ms/1000:.1f}s",
            flush=True,
        )

    gpu_after_embed = _gpu_info()
    # Embed all queries in one batch so bge-m3 unloads once before qwen3:4b generation!
    q_vecs = embedder.embed_texts([q["question"] for q in EVAL_QUESTIONS])
    gpu_before_qa = _gpu_info()
    print(f"[RAG-EVAL] gpu_after_embed={gpu_after_embed} gpu_before_qa={gpu_before_qa}", flush=True)

    # Step 2: Retrieval ablation + End-to-End grounded Q&A.
    top_k = 5
    bm25_hits = 0
    vec_hits = 0
    hybrid_hits = 0
    ans_total = 0
    fact_hits = 0
    grounding_ok = 0
    unans_total = 0
    unans_refused = 0
    qa_latencies_s: list[float] = []
    details: list[dict[str, Any]] = []

    for item, q_vec in zip(EVAL_QUESTIONS, q_vecs, strict=True):
        chunks = doc_chunks[item["doc"]]
        bm25_res, _ = hybrid_rank_chunks(item["question"], chunks, None, top_k=top_k)
        bm25_pages = [r.page_number for r in bm25_res]
        vec_pages = _vector_only_top_k(chunks, q_vec, top_k=top_k)
        hyb_res, hyb_mode = hybrid_rank_chunks(item["question"], chunks, q_vec, top_k=top_k)
        hyb_pages = [r.page_number for r in hyb_res]

        if item["answerable"]:
            ans_total += 1
            exp_set = set(item["expected_pages"])
            b_hit = bool(exp_set & set(bm25_pages))
            v_hit = bool(exp_set & set(vec_pages))
            h_hit = bool(exp_set & set(hyb_pages))
            bm25_hits += int(b_hit)
            vec_hits += int(v_hit)
            hybrid_hits += int(h_hit)
        else:
            unans_total += 1
            b_hit = v_hit = h_hit = None

        qa = qa_engine.answer_question(
            document_id=item["doc"],
            question=item["question"],
            retrieved=hyb_res,
            retrieval_mode=hyb_mode,
        )
        qa_lat_s = qa.latency_ms / 1000.0
        qa_latencies_s.append(qa_lat_s)

        f_hit: bool | None = None
        if item["answerable"]:
            if qa.grounding_verified and qa.answered:
                grounding_ok += 1
            f_hit = bool(qa.answered and _fact_hit(qa.answer, item["expected_facts"]))
            fact_hits += int(f_hit)
        else:
            if not qa.answered:
                unans_refused += 1

        rec = {
            "id": item["id"],
            "doc": item["doc"],
            "lang": item["lang"],
            "answerable": item["answerable"],
            "question": item["question"],
            "expected_pages": item["expected_pages"],
            "bm25_pages": bm25_pages,
            "vec_pages": vec_pages,
            "hybrid_pages": hyb_pages,
            "bm25_hit": b_hit,
            "vec_hit": v_hit,
            "hybrid_hit": h_hit,
            "answered": qa.answered,
            "grounding_verified": qa.grounding_verified,
            "fact_hit": f_hit,
            "answer": qa.answer,
            "citations": [c.model_dump(mode="json") for c in qa.citations],
            "latency_s": round(qa_lat_s, 2),
        }
        details.append(rec)
        print(
            f"[RAG-EVAL] {item['id']:4s} ({item['lang']}, ans={int(item['answerable'])}) "
            f"R@5(B/V/H)={b_hit}/{v_hit}/{h_hit} | "
            f"qa_ans={qa.answered} ver={qa.grounding_verified} fact={f_hit} "
            f"cit={len(qa.citations)} {qa_lat_s:.1f}s",
            flush=True,
        )

    gpu_end = _gpu_info()
    summary = {
        "embed_model": embedder.model_name,
        "llm_model": qa_engine.model_name,
        "top_k": top_k,
        "answerable_count": ans_total,
        "unanswerable_count": unans_total,
        "bm25_recall_at_5": round(bm25_hits / ans_total, 4),
        "vector_recall_at_5": round(vec_hits / ans_total, 4),
        "hybrid_rrf_recall_at_5": round(hybrid_hits / ans_total, 4),
        "bm25_hits": bm25_hits,
        "vector_hits": vec_hits,
        "hybrid_hits": hybrid_hits,
        "citation_grounding_rate": round(grounding_ok / ans_total, 4),
        "citation_grounding_hits": grounding_ok,
        "answer_fact_hit_rate": round(fact_hits / ans_total, 4),
        "answer_fact_hits": fact_hits,
        "unanswerable_refusal_rate": round(unans_refused / unans_total, 4),
        "unanswerable_refused": unans_refused,
        "qa_latency_avg_s": round(statistics.mean(qa_latencies_s), 2),
        "qa_latency_p95_s": _p95(qa_latencies_s),
        "gpu_start": gpu_start,
        "gpu_after_embed": gpu_after_embed,
        "gpu_before_qa": gpu_before_qa,
        "gpu_end": gpu_end,
    }

    out = {"docs": doc_stats, "summary": summary, "details": details}
    out_path = REPO_ROOT / "reports/rag_eval_results.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\n=== RAG EVAL SUMMARY ===")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
