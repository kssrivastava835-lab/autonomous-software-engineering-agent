# File: rag/rag_pipeline.py

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from typing import Any

from rag.context_builder import BuiltContext, ContextBuilder
from rag.retriever import CodeRetriever


logger = logging.getLogger(__name__)


class RAGPipelineError(RuntimeError):
    """Raised when the RAG pipeline cannot complete a request."""


@dataclass(frozen=True, slots=True)
class RAGResult:
    query: str
    results: tuple[dict[str, Any], ...]
    context: BuiltContext

    @property
    def result_count(self) -> int:
        return len(self.results)


class RAGPipeline:
    """Orchestrates retrieval, reranking and bounded context construction."""

    def __init__(
        self,
        retriever: CodeRetriever | None = None,
        context_builder: ContextBuilder | None = None,
    ) -> None:
        self.retriever = retriever or CodeRetriever()
        self.context_builder = context_builder or ContextBuilder()

    @staticmethod
    def _validate_query(query: str) -> str:
        if not isinstance(query, str):
            raise TypeError("query must be a string.")

        normalized = query.strip()

        if not normalized:
            raise ValueError("query cannot be empty.")

        if len(normalized) > 4_000:
            raise ValueError("query exceeds the 4000-character limit.")

        return normalized

    @staticmethod
    def _normalize_results(
        results: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Adapt retriever output to the ContextBuilder input contract."""

        normalized: list[dict[str, Any]] = []

        for result in results:
            if not isinstance(result, dict):
                raise RAGPipelineError("Retriever returned an invalid result.")

            item = dict(result)
            source = item.get("source")

            if source is None:
                source = item.get("source_code")

            if source is None:
                source = item.get("content")

            if not isinstance(source, str):
                raise RAGPipelineError("A retrieved result has no valid source code.")

            item["source"] = source
            normalized.append(item)

        return normalized

    def run(
        self,
        query: str,
        top_k: int = 3,
        candidate_k: int = 20,
        where: dict[str, Any] | None = None,
        rerank: bool | None = None,
    ) -> RAGResult:
        """Retrieve relevant code and build agent-ready context."""

        normalized_query = self._validate_query(query)

        if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k < 1:
            raise ValueError("top_k must be a positive integer.")

        if (
            isinstance(candidate_k, bool)
            or not isinstance(candidate_k, int)
            or candidate_k < 1
        ):
            raise ValueError("candidate_k must be a positive integer.")

        if where is not None and not isinstance(where, dict):
            raise TypeError("where must be a dictionary or None.")

        if rerank is not None and not isinstance(rerank, bool):
            raise TypeError("rerank must be a boolean or None.")

        try:
            retrieved = self.retriever.retrieve(
                query=normalized_query,
                top_k=top_k,
                candidate_k=candidate_k,
                where=where,
                rerank=rerank,
            )

            if not isinstance(retrieved, list):
                raise RAGPipelineError("Retriever returned an invalid response.")

            normalized_results = self._normalize_results(retrieved)
            built_context = self.context_builder.build(normalized_results)

            if not isinstance(built_context, BuiltContext):
                raise RAGPipelineError("ContextBuilder returned an invalid response.")

            if (
                isinstance(built_context.character_count, bool)
                or not isinstance(built_context.character_count, int)
                or built_context.character_count != len(built_context.text)
            ):
                raise RAGPipelineError(
                    "ContextBuilder returned an inconsistent character count."
                )

            if not isinstance(built_context.truncated, bool):
                raise RAGPipelineError(
                    "ContextBuilder returned an invalid truncation status."
                )

            logger.info(
                "RAG pipeline completed",
                extra={
                    "result_count": len(normalized_results),
                    "context_documents": built_context.document_count,
                    "context_characters": built_context.character_count,
                    "context_truncated": built_context.truncated,
                },
            )

            return RAGResult(
                query=normalized_query,
                results=tuple(normalized_results),
                context=built_context,
            )

        except RAGPipelineError:
            raise
        except Exception as exc:
            logger.exception("RAG pipeline execution failed")
            raise RAGPipelineError("Unable to complete the RAG request.") from exc
