import logging
from typing import Dict, List, Optional, Tuple

from ai.evaluation.judge import _extract_json_dict
from ai.evaluation.metrics.correctness import calculate_cosine_similarity
from ai.llm.ollama_client import OllamaClient, ollama_client

logger = logging.getLogger(__name__)


class RAGHealer:
    """Performs query expansion (LLM sub-query decomposition or templates) and RRF passage reranking."""

    def __init__(
        self,
        client: Optional[OllamaClient] = None,
        default_model: str = "llama3.2:1b",
    ):
        self.client = client or ollama_client
        self.default_model = default_model

    def expand_query(self, original_query: str) -> List[str]:
        cleaned = original_query.strip()
        return [
            cleaned,
            f"Detailed explanation for: {cleaned}",
            f"Key facts and context regarding {cleaned}",
            f"What are the specific guidelines for {cleaned}?",
            f"Summary of documentation on {cleaned}",
        ]

    def expand_query_llm(
        self,
        original_query: str,
        model_name: Optional[str] = None,
        seed: int = 42,
    ) -> Tuple[List[str], int]:
        """Decompose a multi-hop or underspecified query into targeted retrieval sub-queries via Ollama."""
        cleaned = original_query.strip()
        prompt = (
            "Rewrite and decompose the following search question into 2 concise, distinct search queries "
            "to retrieve missing supporting evidence.\n"
            'Return ONLY JSON: {"queries": ["query 1", "query 2"]}\n\n'
            f"Question: {cleaned}\n"
            "JSON:"
        )
        target_model = model_name or self.default_model
        raw, _ = self.client.generate_strict(
            prompt=prompt,
            model_name=target_model,
            temperature=0.0,
            num_predict=120,
            format_json=True,
            timeout_s=90.0,
            seed=seed,
        )
        parsed = _extract_json_dict(raw)
        variants = [cleaned]
        if parsed and isinstance(parsed.get("queries"), list):
            for q in parsed["queries"]:
                q_str = str(q).strip()
                if q_str and q_str not in variants:
                    variants.append(q_str)
        return variants[:4], 1

    def rerank_documents(self, query: str, documents: List[str]) -> List[str]:
        """Reranks retrieved document chunks using semantic similarity."""
        scored_docs = []
        for idx, doc in enumerate(documents):
            sim = calculate_cosine_similarity(query, doc)
            scored_docs.append((sim, idx, doc))

        scored_docs.sort(key=lambda x: (-x[0], x[1]))
        return [doc for _, _, doc in scored_docs]

    def rerank_multi_query_rrf(
        self,
        queries: List[str],
        documents: List[str],
        top_k: int = 2,
        rrf_k: int = 60,
    ) -> List[str]:
        """Fuse per-query cosine rankings using Reciprocal Rank Fusion (RRF)."""
        if len(documents) <= top_k:
            return list(documents)

        rrf_scores: Dict[int, float] = {i: 0.0 for i in range(len(documents))}
        for q in queries:
            ranked = sorted(
                range(len(documents)),
                key=lambda idx: (-calculate_cosine_similarity(q, documents[idx]), idx),
            )
            for rank, doc_idx in enumerate(ranked, start=1):
                rrf_scores[doc_idx] += 1.0 / (rrf_k + rank)

        fused_indices = sorted(rrf_scores.keys(), key=lambda idx: (-rrf_scores[idx], idx))
        return [documents[i] for i in fused_indices[:top_k]]

    def heal_retrieval(
        self,
        query: str,
        documents: List[str],
        top_k: int = 2,
        use_llm_expansion: bool = True,
        model_name: Optional[str] = None,
        seed: int = 42,
    ) -> Tuple[List[str], List[str], int]:
        """Expand query and select top_k passages via RRF. Returns (passages, queries, llm_calls)."""
        if use_llm_expansion:
            queries, llm_calls = self.expand_query_llm(query, model_name=model_name, seed=seed)
        else:
            queries, llm_calls = self.expand_query(query), 0

        top_docs = self.rerank_multi_query_rrf(queries, documents, top_k=top_k)
        return top_docs, queries, llm_calls


rag_healer = RAGHealer()
