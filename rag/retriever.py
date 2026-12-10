# File: rag/retriever.py

import logging
import re
from collections.abc import Mapping
from typing import Any

from rag.reranker import CodeReranker
from rag.vector_store import CodeVectorStore


logger = logging.getLogger(__name__)

DEFAULT_TOP_K = 3
DEFAULT_CANDIDATE_K = 20
DEFAULT_RRF_K = 60
DEFAULT_MAX_KEYWORD_CANDIDATES = 10_000


STOP_WORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "do",
    "does",
    "find",
    "for",
    "from",
    "function",
    "get",
    "how",
    "in",
    "is",
    "it",
    "me",
    "of",
    "on",
    "or",
    "the",
    "to",
    "what",
    "where",
    "which",
    "with",
}


class CodeRetriever:
    """Hybrid code retrieval with optional cross-encoder reranking."""

    def __init__(
        self,
        vector_store: CodeVectorStore | None = None,
        reranker: CodeReranker | None = None,
        rrf_k: int = DEFAULT_RRF_K,
        max_keyword_candidates: int = DEFAULT_MAX_KEYWORD_CANDIDATES,
        enable_reranking: bool = True,
    ) -> None:

        self.vector_store = vector_store or CodeVectorStore()

        self._validate_positive_integer(rrf_k, "rrf_k")
        self._validate_positive_integer(
            max_keyword_candidates,
            "max_keyword_candidates",
        )

        if not isinstance(enable_reranking, bool):
            raise TypeError("enable_reranking must be a boolean.")

        self.rrf_k = rrf_k
        self.max_keyword_candidates = max_keyword_candidates
        self.enable_reranking = enable_reranking

        self._reranker = reranker

    @staticmethod
    def _validate_positive_integer(value: int, name: str) -> None:
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"{name} must be an integer.")

        if value < 1:
            raise ValueError(f"{name} must be at least 1.")

    @staticmethod
    def _tokenize(text: str) -> set[str]:
        if not isinstance(text, str):
            return set()

        text = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text)
        tokens = re.findall(r"[a-zA-Z][a-zA-Z0-9]*", text.lower())

        return {token for token in tokens if token not in STOP_WORDS and len(token) > 1}

    @classmethod
    def _keyword_score(
        cls,
        query: str,
        document: Mapping[str, Any],
    ) -> float:

        query_tokens = cls._tokenize(query)

        if not query_tokens:
            return 0.0

        metadata = document.get("metadata") or {}

        searchable_parts = [
            document.get("source_code", ""),
            metadata.get("name", ""),
            metadata.get("file_path", ""),
            metadata.get("class_name", ""),
            metadata.get("docstring", ""),
            metadata.get("imports", ""),
        ]

        searchable_text = " ".join(
            str(part) for part in searchable_parts if part is not None
        )

        document_tokens = cls._tokenize(searchable_text)

        return len(query_tokens.intersection(document_tokens)) / len(query_tokens)

    def _get_reranker(self) -> CodeReranker:
        """Initialize the cross-encoder only when required."""

        if self._reranker is None:
            self._reranker = CodeReranker()

        return self._reranker

    def retrieve(
        self,
        query: str,
        top_k: int = DEFAULT_TOP_K,
        candidate_k: int = DEFAULT_CANDIDATE_K,
        where: dict[str, Any] | None = None,
        rerank: bool | None = None,
    ) -> list[dict[str, Any]]:
        """
        Retrieve code through hybrid search, RRF and optional reranking.

        Args:
            query: Natural-language or code-related query.
            top_k: Number of final results.
            candidate_k: Candidate count from each retrieval method.
            where: Optional ChromaDB metadata filter.
            rerank: Override the instance reranking setting.
        """

        if not isinstance(query, str) or not query.strip():
            raise ValueError("Query cannot be empty.")

        self._validate_positive_integer(top_k, "top_k")
        self._validate_positive_integer(candidate_k, "candidate_k")

        if where is not None and not isinstance(where, dict):
            raise TypeError("where must be a dictionary or None.")

        if rerank is not None and not isinstance(rerank, bool):
            raise TypeError("rerank must be a boolean or None.")

        should_rerank = self.enable_reranking if rerank is None else rerank

        normalized_query = query.strip()

        # Stage 1: Semantic retrieval.
        semantic_results = self.vector_store.search(
            query=normalized_query,
            n_results=candidate_k,
            where=where,
        )

        # Stage 2: Keyword retrieval.
        keyword_candidates = self.vector_store.get_chunks(
            where=where,
            max_candidates=self.max_keyword_candidates,
        )

        scored_candidates = []

        for candidate in keyword_candidates:
            score = self._keyword_score(
                normalized_query,
                candidate,
            )

            if score > 0:
                scored_candidates.append((score, candidate))

        scored_candidates.sort(
            key=lambda item: (
                -item[0],
                str(item[1].get("id", "")),
            )
        )

        keyword_results = [
            candidate for _, candidate in scored_candidates[:candidate_k]
        ]

        # Stage 3: Reciprocal Rank Fusion.
        combined: dict[str, dict[str, Any]] = {}

        def get_identity(item: dict[str, Any]) -> str:
            chunk_id = item.get("id")

            if chunk_id:
                return str(chunk_id)

            metadata = item.get("metadata") or {}

            return "|".join(
                [
                    str(metadata.get("repository_id", "")),
                    str(metadata.get("file_path", "")),
                    str(metadata.get("name", "")),
                    str(metadata.get("start_line", "")),
                ]
            )

        def add_ranking(
            results: list[dict[str, Any]],
            ranking_type: str,
        ) -> None:

            for rank, item in enumerate(results, start=1):
                identity = get_identity(item)

                if identity not in combined:
                    combined[identity] = {
                        **item,
                        "retrieval_score": 0.0,
                        "semantic_rank": None,
                        "keyword_rank": None,
                        "keyword_score": 0.0,
                        "distance": item.get("distance"),
                    }

                entry = combined[identity]

                entry["retrieval_score"] += 1.0 / (self.rrf_k + rank)

                if ranking_type == "semantic":
                    entry["semantic_rank"] = rank

                    if item.get("distance") is not None:
                        entry["distance"] = float(item["distance"])
                else:
                    entry["keyword_rank"] = rank
                    entry["keyword_score"] = self._keyword_score(
                        normalized_query,
                        item,
                    )

        add_ranking(semantic_results, "semantic")
        add_ranking(keyword_results, "keyword")

        candidates = sorted(
            combined.values(),
            key=lambda item: (
                -item["retrieval_score"],
                get_identity(item),
            ),
        )

        # Stage 4: Cross-encoder reranking.
        if should_rerank and candidates:
            candidates = self._get_reranker().rerank(
                query=normalized_query,
                results=candidates,
                top_n=top_k,
            )
        else:
            candidates = candidates[:top_k]

        logger.info(
            "Code retrieval completed",
            extra={
                "semantic_candidates": len(semantic_results),
                "keyword_candidates": len(keyword_results),
                "final_results": len(candidates),
                "reranking_enabled": should_rerank,
            },
        )

        return candidates


def main() -> None:
    """Interactive retrieval demonstration."""

    logging.basicConfig(level=logging.INFO)

    retriever = CodeRetriever()

    print("\n========== HYBRID CODE RETRIEVAL ==========")
    print("Indexed chunks:", retriever.vector_store.count)

    if retriever.vector_store.count == 0:
        print("No indexed chunks. Run: python -m rag.build_index")
        return

    query = input("\nEnter a code-related question: ").strip()

    if not query:
        print("Query cannot be empty.")
        return

    results = retriever.retrieve(query, top_k=3)

    if not results:
        print("No matching code chunks found.")
        return

    for rank, result in enumerate(results, start=1):
        metadata = result.get("metadata") or {}

        print(f"\n========== RESULT {rank} ==========")
        print("File:", metadata.get("file_path", "Unknown"))
        print("Name:", metadata.get("name", "Unknown"))
        print("Language:", metadata.get("language", "Unknown"))
        print("Type:", metadata.get("chunk_type", "Unknown"))
        print("RRF score:", round(result["retrieval_score"], 6))

        if "rerank_score" in result:
            print("Cross-encoder score:", round(result["rerank_score"], 4))

        print("\nSource code:")
        print(result.get("source_code", ""))


if __name__ == "__main__":
    main()
