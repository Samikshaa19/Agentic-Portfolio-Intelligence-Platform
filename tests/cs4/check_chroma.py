import chromadb
from chromadb.config import Settings

client = chromadb.PersistentClient(
    path="./chroma_data",
    settings=Settings(anonymized_telemetry=False),
)

collection = client.get_or_create_collection("pe_evidence")

print(f"Total documents in ChromaDB: {collection.count()}")

# Check NVDA specifically
nvda_id = "0c5c7684-48a4-4e3c-8e24-98c96a18f2f0"
results = collection.get(
    where={"company_id": {"$eq": nvda_id}},
    include=["documents", "metadatas"]
)

print(f"\nNVDA documents: {len(results['ids'])}")
print(f"Dimensions: {set(m.get('dimension') for m in results['metadatas'])}")
print(f"Sources: {set(m.get('source_type') for m in results['metadatas'])}")

if results['ids']:
    print(f"\nSample doc:")
    print(f"  Source: {results['metadatas'][0].get('source_type')}")
    print(f"  Dimension: {results['metadatas'][0].get('dimension')}")
    print(f"  Content: {results['documents'][0][:200]}")