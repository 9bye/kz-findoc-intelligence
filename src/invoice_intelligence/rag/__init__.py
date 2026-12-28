"""Local pgvector hybrid RAG & grounded contract Q&A package."""

from invoice_intelligence.rag.chunker import DocumentChunk, chunk_parsed_document
from invoice_intelligence.rag.embedder import (
    EmbeddingProvider,
    OllamaEmbeddingProvider,
    OpenAIEmbeddingProvider,
    build_embedding_provider,
)
from invoice_intelligence.rag.qa import (
    ContractQAEngine,
    ContractQAResponse,
    QACitation,
    verify_citation,
)
from invoice_intelligence.rag.retriever import (
    RetrievalMode,
    RetrievedChunk,
    bm25_scores,
    cosine_similarity,
    hybrid_rank_chunks,
    pgvector_hybrid_retrieve,
    tokenize_multilingual,
)

__all__ = [
    "ContractQAEngine",
    "ContractQAResponse",
    "DocumentChunk",
    "EmbeddingProvider",
    "OllamaEmbeddingProvider",
    "OpenAIEmbeddingProvider",
    "QACitation",
    "RetrievalMode",
    "RetrievedChunk",
    "bm25_scores",
    "build_embedding_provider",
    "chunk_parsed_document",
    "cosine_similarity",
    "hybrid_rank_chunks",
    "pgvector_hybrid_retrieve",
    "tokenize_multilingual",
    "verify_citation",
]
