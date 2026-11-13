from rag.retriever import CodeRetriever


def get_indexed_chunk_count(vector_store):
    """Get the number of indexed chunks from either supported store."""

    if hasattr(vector_store, "count"):
        count = vector_store.count
        return count() if callable(count) else count

    if hasattr(vector_store, "collection"):
        return vector_store.collection.count()

    if hasattr(vector_store, "documents"):
        return len(vector_store.documents)

    raise AttributeError(
        "Cannot determine the number of indexed chunks. Check rag/vector_store.py."
    )


def test_retriever_returns_results():
    retriever = CodeRetriever()

    count = get_indexed_chunk_count(retriever.vector_store)

    assert count > 0, "The vector index is empty. Run python -m rag.build_index first."

    results = retriever.retrieve(
        "Find the function that divides two numbers",
        top_k=3,
    )

    assert results, "Retriever returned no results."

    for result in results:
        assert "source_code" in result
        assert "metadata" in result
        assert result["source_code"].strip()

    print("PASS: Retriever returned relevant code chunks.")


def test_retriever_rejects_empty_query():
    retriever = CodeRetriever()

    try:
        retriever.retrieve("")
    except ValueError:
        pass
    else:
        raise AssertionError("An empty query should raise ValueError.")

    print("PASS: Empty queries are rejected.")


if __name__ == "__main__":
    test_retriever_returns_results()
    test_retriever_rejects_empty_query()

    print("\nPASS: All retrieval tests passed!")
