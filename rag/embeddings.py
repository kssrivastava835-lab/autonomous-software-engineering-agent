# File: rag/embeddings.py

from collections.abc import Sequence

from chromadb.utils.embedding_functions import (
    SentenceTransformerEmbeddingFunction,
)


DEFAULT_MODEL_NAME = "all-MiniLM-L6-v2"


class CodeEmbeddings:
    """Generate embeddings for source code and natural-language queries."""

    def __init__(self, model_name: str = DEFAULT_MODEL_NAME) -> None:
        if not model_name.strip():
            raise ValueError("Embedding model name cannot be empty.")

        self.model_name = model_name
        self._model = SentenceTransformerEmbeddingFunction(model_name=model_name)

    def embed_documents(
        self,
        texts: Sequence[str],
    ) -> list[list[float]]:
        """Generate embeddings for multiple documents."""
        validated = self._validate_texts(texts)

        vectors = self._model(validated)

        return [[float(value) for value in vector] for vector in vectors]

    def embed_query(self, query: str) -> list[float]:
        """Generate an embedding for a single search query."""
        if not isinstance(query, str) or not query.strip():
            raise ValueError("Query cannot be empty.")

        return self.embed_documents([query])[0]

    @staticmethod
    def _validate_texts(texts: Sequence[str]) -> list[str]:
        if not texts:
            raise ValueError("At least one text is required.")

        validated = []

        for text in texts:
            if not isinstance(text, str) or not text.strip():
                raise ValueError("Documents cannot contain empty text.")

            validated.append(text)

        return validated
