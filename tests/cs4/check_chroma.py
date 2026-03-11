import chromadb
from chromadb.config import Settings
from pathlib import Path

CHROMA_PATH = str(Path(__file__).parent.parent.parent / "chroma_data")
client = chromadb.PersistentClient(
    path=CHROMA_PATH,
    settings=Settings(anonymized_telemetry=False),
)

collection = client.get_or_create_collection("pe_evidence")

print(f"Total documents in ChromaDB: {collection.count()}")
print(f"Reading from: {CHROMA_PATH}")
print(client.list_collections())
results = collection.get(limit=1, include=["metadatas"])
print(results["metadatas"][0]["company_id"])

# Check NVDA specifically
nvda_id = "cc9e0401-3f70-4eaa-bf4f-42786881c777"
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