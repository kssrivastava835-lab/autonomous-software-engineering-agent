# File: rag/reranker.py

import logging
from collections.abc import Mapping, Sequence
from typing import Any

from sentence_transformers import CrossEncoder


logger = logging.getLogger(__name__)

DEFAULT_RERANKER_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"


class CodeReranker:
    """Rerank retrieved code chunks using a cross-encoder."""

    def __init__(
        self,
        model_name: str = DEFAULT_RERANKER_MODEL,
        model: Any | None = None,
        batch_size: int = 16,
    ) -> None:
        if not isinstance(model_name, str) or not model_name.strip():
            raise ValueError("Model name cannot be empty.")

        if isinstance(batch_size, bool) or not isinstance(batch_size, int):
            raise TypeError("batch_size must be an integer.")

        if batch_size < 1:
            raise ValueError("batch_size must be positive.")

        self.model_name = model_name
        self.batch_size = batch_size

        # Model injection makes testing independent of model downloads.
        self.model = model or CrossEncoder(model_name)

    @staticmethod
    def _document_text(result: Mapping[str, Any]) -> str:
        """Build searchable text from source code and metadata."""

        source = result.get("source_code", "")
        metadata = result.get("metadata") or {}

        if not isinstance(source, str):
            raise TypeError("source_code must be a string.")

        if not isinstance(metadata, Mapping):
            raise TypeError("metadata must be a mapping.")

        fields = [
            metadata.get("name", ""),
            metadata.get("class_name", ""),
            metadata.get("file_path", ""),
            metadata.get("docstring", ""),
            source,
        ]

        return "\n".join(str(value) for value in fields if value is not None)

    def rerank(
        self,
        query: str,
        results: Sequence[Mapping[str, Any]],
        top_n: int | None = None,
    ) -> list[dict[str, Any]]:
        """Return candidate chunks ordered by cross-encoder score."""

        if not isinstance(query, str) or not query.strip():
            raise ValueError("Query cannot be empty.")

        if isinstance(results, (str, bytes)):
            raise TypeError("results must be a sequence of mappings.")

        if not isinstance(results, Sequence):
            raise TypeError("results must be a sequence.")

        if top_n is not None:
            if isinstance(top_n, bool) or not isinstance(top_n, int):
                raise TypeError("top_n must be an integer.")

            if top_n < 1:
                raise ValueError("top_n must be positive.")

        if not results:
            return []

        pairs = []
        valid_results = []

        for result in results:
            if not isinstance(result, Mapping):
                raise TypeError("Every result must be a mapping.")

            document = self._document_text(result)

            if not document.strip():
                continue

            pairs.append((query.strip(), document))
            valid_results.append(dict(result))

        if not pairs:
            return []

        scores = self.model.predict(
            pairs,
            batch_size=self.batch_size,
            show_progress_bar=False,
        )

        if len(scores) != len(valid_results):
            raise ValueError("Reranker returned an unexpected number of scores.")

        ranked = []

        for result, score in zip(valid_results, scores):
            score = float(score)

            if not (-float("inf") < score < float("inf")):
                raise ValueError("Reranker produced a non-finite score.")

            result["rerank_score"] = score
            ranked.append(result)

        ranked.sort(
            key=lambda item: item["rerank_score"],
            reverse=True,
        )

        final_results = ranked[:top_n] if top_n is not None else ranked

        logger.info(
            "Code reranking completed",
            extra={
                "candidate_count": len(valid_results),
                "returned_count": len(final_results),
            },
        )

        return final_results
