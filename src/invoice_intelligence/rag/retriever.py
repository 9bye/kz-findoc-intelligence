"""Hybrid dense + lexical retrieval with Reciprocal Rank Fusion (pgvector & portable fallback)."""

import math
import re
from collections import Counter
from typing import Any, Literal

from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

RetrievalMode = Literal["hybrid_pgvector", "hybrid_sqlite", "lexical_only"]

_TOKEN_RE = re.compile(r"[0-9a-zA-Zа-яА-ЯёЁәіңғүұқөһӘІҢҒҮҰҚӨҺ]+")
_PGVECTOR_DIM = 1024
_FTS_STOPWORDS: frozenset[str] = frozenset(
    {
        "какая", "какой", "какие", "каков", "какова", "каково", "есть", "ли", "или", "и",
        "в", "на", "по", "с", "к", "о", "об", "от", "до", "за", "из", "для", "при",
        "что", "где", "когда", "кто", "как", "сколько", "это", "не", "нет", "да",
        "the", "is", "are", "was", "were", "what", "which", "who", "where", "when", "how",
        "and", "or", "of", "to", "in", "for", "with", "on", "at", "by", "a", "an",
        "do", "does", "can", "қандай", "бар", "ма", "ме", "ба", "бе", "па", "пе",
        "және", "мен", "пен", "бен", "туралы", "неше",
    }
)


def build_pg_or_tsquery(query: str, *, max_terms: int = 16) -> str:
    """Build a stopword-filtered PostgreSQL OR tsquery string from RU/KK/EN text."""
    raw_tokens = [
        tok for tok in tokenize_multilingual(query) if len(tok) >= 2 or tok.isdigit()
    ]
    filtered = [tok for tok in raw_tokens if tok not in _FTS_STOPWORDS]
    chosen = filtered if filtered else raw_tokens
    unique: list[str] = []
    seen: set[str] = set()
    for tok in chosen:
        if tok not in seen:
            seen.add(tok)
            unique.append(tok)
        if len(unique) >= max_terms:
            break
    return " | ".join(unique)


class RetrievedChunk(BaseModel):
    """Ranked chunk returned from hybrid or lexical retrieval."""

    chunk_id: int | None = None
    chunk_index: int
    page_number: int
    section_heading: str | None = None
    content: str
    rrf_score: float
    vector_score: float | None = None
    lexical_score: float | None = None


def tokenize_multilingual(value: str) -> list[str]:
    """Tokenize RU/KK/EN text and clause numbers cleanly without external stemmers."""
    return _TOKEN_RE.findall((value or "").lower())


def bm25_scores(
    query: str,
    contents: list[str],
    *,
    k1: float = 1.5,
    b: float = 0.75,
) -> list[float]:
    """Compute portable BM25 lexical relevance scores across chunk contents."""
    n = len(contents)
    if n == 0:
        return []
    q_tokens = tokenize_multilingual(query)
    if not q_tokens:
        return [0.0] * n

    doc_tokens = [tokenize_multilingual(c) for c in contents]
    doc_lens = [len(dt) for dt in doc_tokens]
    avgdl = sum(doc_lens) / n if n > 0 else 1.0
    avgdl = avgdl if avgdl > 0 else 1.0

    term_freqs = [Counter(dt) for dt in doc_tokens]
    df: dict[str, int] = {}
    unique_q = set(q_tokens)
    for term in unique_q:
        df[term] = sum(1 for tf in term_freqs if tf.get(term, 0) > 0)

    scores: list[float] = []
    for idx in range(n):
        tf = term_freqs[idx]
        dl = doc_lens[idx]
        score = 0.0
        for term in unique_q:
            freq = tf.get(term, 0)
            if freq == 0:
                continue
            idf = math.log(1.0 + (n - df[term] + 0.5) / (df[term] + 0.5))
            denom = freq + k1 * (1.0 - b + b * dl / avgdl)
            score += idf * (freq * (k1 + 1.0)) / denom
        scores.append(score)
    return scores


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """Return cosine similarity in [-1, 1]; returns 0.0 on empty/zero/mismatched vectors."""
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = 0.0
    norm_a = 0.0
    norm_b = 0.0
    for xa, xb in zip(a, b, strict=True):
        dot += xa * xb
        norm_a += xa * xa
        norm_b += xb * xb
    if norm_a <= 0.0 or norm_b <= 0.0:
        return 0.0
    return dot / (math.sqrt(norm_a) * math.sqrt(norm_b))


def format_pgvector_literal(embedding: list[float]) -> str:
    """Serialize float vector into pgvector text literal '[0.1,0.2,...]'."""
    return "[" + ",".join(f"{float(v):.8f}" for v in embedding) + "]"


def hybrid_rank_chunks(
    query: str,
    chunks: list[dict[str, Any]],
    query_embedding: list[float] | None,
    *,
    top_k: int = 5,
    rrf_k: int = 60,
) -> tuple[list[RetrievedChunk], Literal["hybrid_sqlite", "lexical_only"]]:
    """Rank chunks using RRF over cosine similarity + BM25, or BM25-only fallback."""
    if not chunks or top_k <= 0:
        return [], "lexical_only"

    contents = [str(c.get("content") or "") for c in chunks]
    lex_scores = bm25_scores(query, contents)

    vec_scores: list[float | None] = [None] * len(chunks)
    has_vector = False
    if query_embedding:
        q_len = len(query_embedding)
        for idx, chunk in enumerate(chunks):
            emb = chunk.get("embedding_json")
            if isinstance(emb, list) and len(emb) == q_len:
                vec_scores[idx] = cosine_similarity(query_embedding, emb)
                has_vector = True

    lex_order = sorted(
        range(len(chunks)),
        key=lambda i: (-lex_scores[i], int(chunks[i]["chunk_index"])),
    )
    lex_ranks: dict[int, int] = {}
    for rank, idx in enumerate(lex_order, start=1):
        if lex_scores[idx] > 0.0:
            lex_ranks[idx] = rank

    vec_ranks: dict[int, int] = {}
    if has_vector:
        vec_order = sorted(
            [i for i, sc in enumerate(vec_scores) if sc is not None],
            key=lambda i: (-(vec_scores[i] or 0.0), int(chunks[i]["chunk_index"])),
        )
        for rank, idx in enumerate(vec_order, start=1):
            vec_ranks[idx] = rank

    mode: Literal["hybrid_sqlite", "lexical_only"] = (
        "hybrid_sqlite" if has_vector else "lexical_only"
    )
    ranked_items: list[tuple[float, float, int, RetrievedChunk]] = []
    for idx, chunk in enumerate(chunks):
        rrf = 0.0
        if idx in vec_ranks:
            rrf += 1.0 / (rrf_k + vec_ranks[idx])
        if idx in lex_ranks:
            rrf += 1.0 / (rrf_k + lex_ranks[idx])
        if not has_vector and idx not in lex_ranks:
            continue

        retrieved = RetrievedChunk(
            chunk_id=chunk.get("id"),
            chunk_index=int(chunk["chunk_index"]),
            page_number=int(chunk["page_number"]),
            section_heading=chunk.get("section_heading"),
            content=contents[idx],
            rrf_score=round(rrf, 6),
            vector_score=round(vec_scores[idx], 6) if vec_scores[idx] is not None else None,
            lexical_score=round(lex_scores[idx], 6),
        )
        ranked_items.append((rrf, lex_scores[idx], int(chunk["chunk_index"]), retrieved))

    # If lexical-only query shares zero exact tokens, still return leading chunks gracefully?
    # Better to return [] so the Q&A engine refuses honestly instead of citing irrelevant text.
    ranked_items.sort(key=lambda item: (-item[0], -item[1], item[2]))
    return [item[3] for item in ranked_items[:top_k]], mode


async def pgvector_hybrid_retrieve(
    session: AsyncSession,
    document_id: str,
    query: str,
    query_embedding: list[float] | None,
    *,
    top_k: int = 5,
    rrf_k: int = 60,
) -> tuple[list[RetrievedChunk], RetrievalMode] | None:
    """Execute native PostgreSQL pgvector (HNSW cosine) + FTS (GIN) RRF retrieval.

    Returns ``None`` if dialect is not PostgreSQL, query embedding is unavailable/wrong size,
    or no native pgvector embeddings are populated for ``document_id``.
    """
    if session.get_bind().dialect.name != "postgresql":
        return None
    if query_embedding is None or len(query_embedding) != _PGVECTOR_DIM:
        return None

    has_native = (
        await session.execute(
            text(
                "SELECT EXISTS ("
                "  SELECT 1 FROM document_chunks "
                "  WHERE document_id = :doc_id AND embedding IS NOT NULL"
                ")"
            ),
            {"doc_id": document_id},
        )
    ).scalar_one()
    if not has_native:
        return None

    candidate_limit = max(top_k * 4, 20)
    qvec_lit = format_pgvector_literal(query_embedding)
    q_or = build_pg_or_tsquery(query)
    if q_or:
        lex_cte = """
        lex AS (
            SELECT
                id,
                ts_rank_cd(search_tsv, to_tsquery('simple', :q_or)) AS lexical_score,
                ROW_NUMBER() OVER (
                    ORDER BY ts_rank_cd(search_tsv, to_tsquery('simple', :q_or)) DESC
                ) AS r_lex
            FROM document_chunks
            WHERE document_id = :doc_id
              AND search_tsv @@ to_tsquery('simple', :q_or)
            ORDER BY lexical_score DESC
            LIMIT :cand_limit
        ),"""
        params: dict[str, Any] = {
            "doc_id": document_id,
            "qvec": qvec_lit,
            "q_or": q_or,
            "cand_limit": candidate_limit,
            "rrf_k": rrf_k,
            "top_k": top_k,
        }
    else:
        lex_cte = """
        lex AS (
            SELECT
                NULL::integer AS id,
                NULL::double precision AS lexical_score,
                NULL::bigint AS r_lex
            WHERE FALSE
        ),"""
        params = {
            "doc_id": document_id,
            "qvec": qvec_lit,
            "cand_limit": candidate_limit,
            "rrf_k": rrf_k,
            "top_k": top_k,
        }

    sql = text(
        f"""
        WITH vec AS (
            SELECT
                id,
                1 - (embedding <=> CAST(:qvec AS vector)) AS vector_score,
                ROW_NUMBER() OVER (ORDER BY embedding <=> CAST(:qvec AS vector)) AS r_vec
            FROM document_chunks
            WHERE document_id = :doc_id AND embedding IS NOT NULL
            ORDER BY embedding <=> CAST(:qvec AS vector)
            LIMIT :cand_limit
        ),
        {lex_cte}
        fused AS (
            SELECT
                COALESCE(v.id, l.id) AS id,
                v.vector_score,
                l.lexical_score,
                (
                    COALESCE(1.0 / (:rrf_k + v.r_vec), 0.0)
                    + COALESCE(1.0 / (:rrf_k + l.r_lex), 0.0)
                ) AS rrf_score
            FROM vec v
            FULL OUTER JOIN lex l ON v.id = l.id
        )
        SELECT
            c.id,
            c.chunk_index,
            c.page_number,
            c.section_heading,
            c.content,
            f.rrf_score,
            f.vector_score,
            f.lexical_score
        FROM fused f
        JOIN document_chunks c ON c.id = f.id
        ORDER BY f.rrf_score DESC, COALESCE(f.lexical_score, 0.0) DESC, c.chunk_index ASC
        LIMIT :top_k
        """
    )
    rows = (await session.execute(sql, params)).mappings().all()

    results = [
        RetrievedChunk(
            chunk_id=int(row["id"]),
            chunk_index=int(row["chunk_index"]),
            page_number=int(row["page_number"]),
            section_heading=row["section_heading"],
            content=str(row["content"]),
            rrf_score=round(float(row["rrf_score"]), 6),
            vector_score=(
                round(float(row["vector_score"]), 6)
                if row["vector_score"] is not None
                else None
            ),
            lexical_score=(
                round(float(row["lexical_score"]), 6)
                if row["lexical_score"] is not None
                else None
            ),
        )
        for row in rows
    ]
    return results, "hybrid_pgvector"
