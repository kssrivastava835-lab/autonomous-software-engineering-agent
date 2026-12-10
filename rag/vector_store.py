# File: rag/vector_store.py

import json
import logging
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import chromadb

from ingestion.schemas import CodeChunk
from rag.embeddings import CodeEmbeddings


logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
VECTOR_DB_PATH = PROJECT_ROOT / "data" / "chroma_db"

COLLECTION_NAME = "codebase_chunks"

DEFAULT_BATCH_SIZE = 500
DEFAULT_MAX_CANDIDATES = 10_000


class CodeVectorStore:
    """
    Persistent vector storage for validated source-code chunks.

    Features:
        - Persistent ChromaDB storage
        - Typed CodeChunk integration
        - Deterministic chunk IDs
        - Idempotent upserts
        - Semantic similarity search
        - Metadata filtering
        - Bounded, paginated retrieval
    """

    def __init__(
        self,
        persist_directory: Path | str | None = None,
        collection_name: str = COLLECTION_NAME,
        embeddings: CodeEmbeddings | None = None,
    ) -> None:

        if not isinstance(collection_name, str) or not collection_name.strip():
            raise ValueError("Collection name cannot be empty.")

        directory = Path(persist_directory or VECTOR_DB_PATH).expanduser()

        directory.mkdir(parents=True, exist_ok=True)

        self.persist_directory = directory.resolve()
        self.embeddings = embeddings or CodeEmbeddings()

        self.client = chromadb.PersistentClient(path=str(self.persist_directory))

        self.collection = self.client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"},
        )

        logger.info(
            "Vector store initialized",
            extra={
                "collection": collection_name,
                "persist_directory": str(self.persist_directory),
                "existing_chunks": self.collection.count(),
            },
        )

    @property
    def count(self) -> int:
        """Return the number of stored chunks."""
        return self.collection.count()

    @staticmethod
    def _validate_positive_integer(
        value: int,
        field_name: str,
    ) -> None:
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"{field_name} must be an integer.")

        if value < 1:
            raise ValueError(f"{field_name} must be at least 1.")

    @staticmethod
    def _serialize_metadata(chunk: CodeChunk) -> dict[str, Any]:
        """
        Convert Pydantic metadata into ChromaDB-compatible scalars.
        """

        metadata = chunk.metadata.model_dump(
            mode="json",
            exclude_none=True,
        )

        metadata["imports"] = json.dumps(
            metadata.get("imports", []),
            ensure_ascii=False,
        )

        if "docstring" not in metadata:
            metadata["docstring"] = ""

        for key, value in metadata.items():
            if not isinstance(value, (str, int, float, bool)):
                raise TypeError(f"Unsupported metadata value for field: {key}")

        return metadata

    def add_chunks(
        self,
        chunks: Sequence[CodeChunk],
    ) -> int:
        """
        Generate embeddings and upsert validated code chunks.

        Existing IDs are updated rather than duplicated.
        Returns the number of unique non-empty chunks submitted.
        """

        if isinstance(chunks, (str, bytes)):
            raise TypeError("chunks must contain CodeChunk objects.")

        if not isinstance(chunks, Sequence):
            raise TypeError("chunks must be a sequence.")

        if not chunks:
            return 0

        unique_chunks: dict[str, CodeChunk] = {}

        for chunk in chunks:
            if not isinstance(chunk, CodeChunk):
                raise TypeError("Every item must be a CodeChunk instance.")

            source_code = chunk.source_code.strip()

            if not source_code:
                continue

            chunk_id = chunk.metadata.chunk_id

            if not chunk_id:
                raise ValueError("Chunk ID cannot be empty.")

            unique_chunks[chunk_id] = chunk

        if not unique_chunks:
            return 0

        ids: list[str] = []
        documents: list[str] = []
        metadatas: list[dict[str, Any]] = []

        for chunk_id, chunk in unique_chunks.items():
            ids.append(chunk_id)
            documents.append(chunk.source_code)
            metadatas.append(self._serialize_metadata(chunk))

        embeddings = self.embeddings.embed_documents(documents)

        if len(embeddings) != len(documents):
            raise ValueError("Embedding count does not match document count.")

        self.collection.upsert(
            ids=ids,
            documents=documents,
            metadatas=metadatas,
            embeddings=embeddings,
        )

        logger.info(
            "Code chunks indexed",
            extra={
                "indexed_count": len(ids),
                "collection": self.collection.name,
            },
        )

        return len(ids)

    def search(
        self,
        query: str,
        n_results: int = 4,
        where: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """
        Retrieve semantically similar code chunks.

        Optional metadata filters use ChromaDB where syntax.
        """

        if not isinstance(query, str) or not query.strip():
            raise ValueError("Query cannot be empty.")

        self._validate_positive_integer(
            n_results,
            "n_results",
        )

        if self.count == 0:
            return []

        query_embedding = self.embeddings.embed_query(query)

        results = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=n_results,
            where=where,
            include=[
                "documents",
                "metadatas",
                "distances",
            ],
        )

        matches: list[dict[str, Any]] = []

        ids = results.get("ids") or [[]]
        documents = results.get("documents") or [[]]
        metadatas = results.get("metadatas") or [[]]
        distances = results.get("distances") or [[]]

        for chunk_id, document, metadata, distance in zip(
            ids[0],
            documents[0],
            metadatas[0],
            distances[0],
        ):
            matches.append(
                {
                    "id": chunk_id,
                    "source_code": document,
                    "metadata": metadata,
                    "distance": float(distance),
                }
            )

        return matches

    def get_chunks(
        self,
        where: dict[str, Any] | None = None,
        batch_size: int = DEFAULT_BATCH_SIZE,
        max_candidates: int = DEFAULT_MAX_CANDIDATES,
    ) -> list[dict[str, Any]]:
        """
        Retrieve stored chunks using bounded pagination.

        Useful for lexical search and hybrid retrieval.
        """

        self._validate_positive_integer(
            batch_size,
            "batch_size",
        )

        self._validate_positive_integer(
            max_candidates,
            "max_candidates",
        )

        chunks: list[dict[str, Any]] = []
        offset = 0

        while offset < max_candidates:
            current_limit = min(
                batch_size,
                max_candidates - offset,
            )

            results = self.collection.get(
                where=where,
                limit=current_limit,
                offset=offset,
                include=[
                    "documents",
                    "metadatas",
                ],
            )

            ids = results.get("ids") or []
            documents = results.get("documents") or []
            metadatas = results.get("metadatas") or []

            if not ids:
                break

            for chunk_id, document, metadata in zip(
                ids,
                documents,
                metadatas,
            ):
                chunks.append(
                    {
                        "id": chunk_id,
                        "source_code": document,
                        "metadata": metadata,
                    }
                )

            offset += len(ids)

            if len(ids) < current_limit:
                break

        return chunks
