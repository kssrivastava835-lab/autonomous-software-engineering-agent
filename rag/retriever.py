from rag.vector_store import CodeVectorStore


class CodeRetriever:
    """Retrieve relevant code chunks using semantic search."""

    def __init__(self):
        self.vector_store = CodeVectorStore()

    def retrieve(self, query, top_k=3):
        """Return the top-k matching code chunks."""
        if not query or not query.strip():
            raise ValueError("Query cannot be empty.")

        if top_k < 1:
            raise ValueError("top_k must be at least 1.")

        return self.vector_store.search(
            query=query,
            n_results=top_k,
        )


def main():
    print("\n========== PHASE 3: CODE RETRIEVAL ==========")

    retriever = CodeRetriever()
    store = retriever.vector_store

    # Support both the NumPy and ChromaDB implementations.
    if hasattr(store, "count"):
        count_value = store.count
        total_chunks = count_value() if callable(count_value) else count_value
    elif hasattr(store, "collection"):
        total_chunks = store.collection.count()
    else:
        total_chunks = len(getattr(store, "documents", []))

    print("Indexed chunks:", total_chunks)

    if total_chunks == 0:
        print("No indexed chunks found. Run: python -m rag.build_index")
        return

    query = input("\nEnter a code-related question: ").strip()

    if not query:
        print("Query cannot be empty.")
        return

    results = retriever.retrieve(query, top_k=3)

    print("\n========== RETRIEVED CODE ==========")

    if not results:
        print("No matching code chunks found.")
        return

    for rank, result in enumerate(results, start=1):
        metadata = result.get("metadata") or {}

        print(f"\n--- Result {rank} ---")
        print("File:", metadata.get("file_path", "Unknown"))
        print("Name:", metadata.get("name", "Unknown"))
        print("Type:", metadata.get("chunk_type", "Unknown"))

        if "similarity" in result:
            print("Similarity:", round(float(result["similarity"]), 4))

        if "distance" in result:
            print("Distance:", round(float(result["distance"]), 4))

        print("\nSource code:")
        print(result.get("source_code", ""))

    print("\nPASS: Retrieval completed.")


if __name__ == "__main__":
    main()
