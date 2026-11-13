from pathlib import Path

import chromadb
from chromadb.utils.embedding_functions import (
    SentenceTransformerEmbeddingFunction,
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent
VECTOR_DB_PATH = PROJECT_ROOT / "data" / "chroma_db"
COLLECTION_NAME = "codebase_chunks"


class CodeVectorStore:
    """Manages persistent storage and retrieval of code chunks."""

    def __init__(self):
        VECTOR_DB_PATH.mkdir(parents=True, exist_ok=True)

        self.client = chromadb.PersistentClient(path=str(VECTOR_DB_PATH))

        self.embedding_function = SentenceTransformerEmbeddingFunction(
            model_name="all-MiniLM-L6-v2"
        )

        self.collection = self.client.get_or_create_collection(
            name=COLLECTION_NAME,
            embedding_function=self.embedding_function,
            metadata={"hnsw:space": "cosine"},
        )

    def add_chunks(self, chunks):
        """Store code chunks and their metadata."""

        documents = []
        metadatas = []
        ids = []

        for index, chunk in enumerate(chunks):
            source_code = chunk.get("source_code", "").strip()
            metadata = chunk.get("metadata", {})

            if not source_code:
                continue

            file_path = metadata.get("file_path", "unknown")
            name = metadata.get("name", "unnamed")
            start_line = metadata.get("start_line", index)

            # Stable IDs help avoid duplicates on repeated indexing.
            chunk_id = f"{file_path}::{name}::{start_line}"

            # Chroma metadata values must be supported scalar values.
            safe_metadata = {
                key: value
                for key, value in metadata.items()
                if isinstance(value, (str, int, float, bool))
            }

            documents.append(source_code)
            metadatas.append(safe_metadata)
            ids.append(chunk_id)

        if not documents:
            return 0

        self.collection.upsert(
            ids=ids,
            documents=documents,
            metadatas=metadatas,
        )

        return len(documents)

    def search(self, query, n_results=4):
        """Return code chunks most relevant to a query."""

        if not query.strip():
            raise ValueError("Query cannot be empty.")

        total = self.collection.count()

        if total == 0:
            return []

        results = self.collection.query(
            query_texts=[query],
            n_results=min(n_results, total),
            include=["documents", "metadatas", "distances"],
        )

        matches = []

        for index, document in enumerate(results["documents"][0]):
            matches.append(
                {
                    "source_code": document,
                    "metadata": results["metadatas"][0][index],
                    "distance": results["distances"][0][index],
                }
            )

        return matches
