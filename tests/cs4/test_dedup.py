"""
Test script to verify content-based deduplication works.

WHAT: Simulates indexing same evidence twice with different API UUIDs
WHY: Proves that duplicates are prevented with new logic
"""

from app.services.retrieval.hybrid import HybridRetriever
import tempfile
import shutil

# Create temp directory for test ChromaDB
test_dir = tempfile.mkdtemp()
print(f"📁 Test ChromaDB directory: {test_dir}")

try:
    # Initialize retriever
    retriever = HybridRetriever(persist_dir=test_dir)
    print("✅ HybridRetriever initialized\n")

    # Simulate same evidence with different UUIDs (duplicate scenario)
    documents = [
        {
            "doc_id": "uuid-123-old-format",  # Old UUID (ignored now)
            "content": "NVDA has 500 AI job postings with strong ML skills focus.",
            "metadata": {
                "company_id": "NVDA",
                "source_type": "job_posting",
                "dimension": "talent",
            }
        },
        {
            "doc_id": "uuid-789-different",  # Different UUID, SAME content
            "content": "NVDA has 500 AI job postings with strong ML skills focus.",
            "metadata": {
                "company_id": "NVDA",
                "source_type": "job_posting",
                "dimension": "talent",
            }
        },
        {
            "doc_id": "uuid-456-unique",  # Different content
            "content": "NVDA filed 50 AI patents in computer vision category.",
            "metadata": {
                "company_id": "NVDA",
                "source_type": "patent_uspto",
                "dimension": "innovation_activity",
            }
        }
    ]

    print("📝 Indexing 3 documents (2 are duplicates with different UUIDs)...\n")

    # First indexing
    count = retriever.index_documents(documents[:2])
    print(f"✅ First batch indexed: {count} documents")

    # Check current state
    all_docs = retriever._collection.get()
    print(f"📊 Total in ChromaDB: {len(all_docs['ids'])} documents")
    print(f"   IDs: {all_docs['ids']}\n")

    # Try to re-index the duplicate (with different UUID)
    print("🔄 Re-indexing duplicate with new UUID...")
    count = retriever.index_documents([documents[1]])
    print(f"✅ Upsert completed: {count} document")

    # Check final state
    all_docs = retriever._collection.get()
    print(f"📊 Total in ChromaDB: {len(all_docs['ids'])} documents")
    print(f"   IDs: {all_docs['ids'][:2]}...\n")  # Show first 2 IDs

    # Add the unique document
    print("➕ Adding unique document...")
    count = retriever.index_documents([documents[2]])
    all_docs = retriever._collection.get()
    print(f"✅ Final total: {len(all_docs['ids'])} documents\n")

    # Verify deduplication
    if len(all_docs['ids']) == 2:
        print("✅ SUCCESS: Deduplication works!")
        print("   Expected: 2 documents (1 duplicate removed)")
        print(f"   Got: {len(all_docs['ids'])} documents")
    else:
        print(f"❌ FAILED: Expected 2 documents, got {len(all_docs['ids'])}")

except Exception as e:
    print(f"❌ Error: {e}")
    import traceback
    traceback.print_exc()
finally:
    # Cleanup
    shutil.rmtree(test_dir)
    print(f"\n🧹 Cleaned up test directory: {test_dir}")
