
from ingestion.ingestion_pipeline import IngestionPipeline
from rag.vector_store import CodeVectorStore


REPOSITORY_PATH = "workspace/agent-test-repo"


def main():
    print("\n========== PHASE 3: BUILD CODE INDEX ==========")

    # Step 1: Run the Phase 2 ingestion pipeline.
    print("\n[1] Running Phase 2 ingestion...")

    pipeline = IngestionPipeline()
    result = pipeline.ingest(REPOSITORY_PATH)

    print("Files scanned:", result["files_scanned"])
    print("Files processed:", result["files_processed"])
    print("Chunks generated:", result["total_chunks"])
    print("Ingestion errors:", len(result["errors"]))

    if result["errors"]:
        for error in result["errors"]:
            print("Ingestion error:", error)

    chunks = result["chunks"]

    if not chunks:
        raise RuntimeError(
            "No code chunks were generated. "
            "Check the repository path and ingestion pipeline."
        )

    # Step 2: Initialize the local NumPy vector store.
    print("\n[2] Initializing Sentence Transformers + NumPy...")
    vector_store = CodeVectorStore()

    # Step 3: Generate embeddings and save the index.
    print("\n[3] Embedding and storing code chunks...")
    stored_count = vector_store.add_chunks(chunks)

    print("Chunks indexed:", stored_count)
    print("Total chunks in local vector store:", vector_store.count)

    if vector_store.count == 0:
        raise RuntimeError("The vector index is empty.")

    print("\nPASS: Codebase indexing completed.")


if __name__ == "__main__":
    main()
