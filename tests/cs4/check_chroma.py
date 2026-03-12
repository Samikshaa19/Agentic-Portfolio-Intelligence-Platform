"""
ChromaDB Summary Checker
Analyzes what's indexed in your vector database.
"""

import chromadb
from chromadb.config import Settings
from pathlib import Path
from collections import Counter

CHROMA_PATH = str(Path(__file__).parent.parent.parent / "chroma_data")
client = chromadb.PersistentClient(
    path=CHROMA_PATH,
    settings=Settings(anonymized_telemetry=False),
)

collection = client.get_or_create_collection("pe_evidence")

print("=" * 70)
print("CHROMADB SUMMARY")
print("=" * 70)

# Basic stats
total_docs = collection.count()
print(f"\n📊 Total documents: {total_docs}")
print(f"📁 Database path: {CHROMA_PATH}")
print(f"📚 Collections: {[c.name for c in client.list_collections()]}")

if total_docs == 0:
    print("\n⚠️  ChromaDB is EMPTY! No documents indexed.")
    exit()

# Fetch all documents
print(f"\n⏳ Fetching all {total_docs} documents...")
results = collection.get(
    limit=total_docs,
    include=["metadatas", "documents"]
)

# Extract metadata
metadatas = results["metadatas"]
documents = results["documents"]

# Company analysis
print("\n" + "=" * 70)
print("COMPANIES INDEXED")
print("=" * 70)

companies = Counter(m.get("company_id") for m in metadatas if m.get("company_id"))
tickers = Counter(m.get("ticker") for m in metadatas if m.get("ticker"))

print(f"\n🏢 Total companies: {len(companies)}")
print("\nBy Company ID:")
for company_id, count in companies.most_common():
    ticker = next((m.get("ticker") for m in metadatas if m.get("company_id") == company_id), "Unknown")
    print(f"  {ticker:8s} ({company_id[:8]}...): {count:3d} documents")

# Dimension analysis
print("\n" + "=" * 70)
print("DIMENSIONS")
print("=" * 70)

dimensions = Counter(m.get("dimension") for m in metadatas if m.get("dimension"))
print(f"\n📐 Dimensions covered: {len(dimensions)}")
for dim, count in dimensions.most_common():
    pct = (count / total_docs) * 100
    print(f"  {dim:25s}: {count:4d} docs ({pct:5.1f}%)")

# Source type analysis
print("\n" + "=" * 70)
print("SOURCE TYPES")
print("=" * 70)

sources = Counter(m.get("source_type") for m in metadatas if m.get("source_type"))
print(f"\n📄 Source types: {len(sources)}")
for source, count in sources.most_common():
    pct = (count / total_docs) * 100
    print(f"  {source:30s}: {count:4d} docs ({pct:5.1f}%)")

# Signal category analysis
print("\n" + "=" * 70)
print("SIGNAL CATEGORIES")
print("=" * 70)

categories = Counter(m.get("signal_category") for m in metadatas if m.get("signal_category"))
print(f"\n🏷️  Signal categories: {len(categories)}")
for cat, count in categories.most_common():
    pct = (count / total_docs) * 100
    print(f"  {cat:30s}: {count:4d} docs ({pct:5.1f}%)")

# Confidence analysis
print("\n" + "=" * 70)
print("CONFIDENCE SCORES")
print("=" * 70)

confidences = [float(m.get("confidence", 0)) for m in metadatas if m.get("confidence")]
if confidences:
    avg_conf = sum(confidences) / len(confidences)
    min_conf = min(confidences)
    max_conf = max(confidences)
    
    print(f"\n📊 Confidence statistics:")
    print(f"  Average: {avg_conf:.3f}")
    print(f"  Min:     {min_conf:.3f}")
    print(f"  Max:     {max_conf:.3f}")
    
    # Confidence buckets
    high = sum(1 for c in confidences if c >= 0.8)
    med = sum(1 for c in confidences if 0.5 <= c < 0.8)
    low = sum(1 for c in confidences if c < 0.5)
    
    print(f"\n  High (≥0.8):  {high:4d} docs ({high/len(confidences)*100:5.1f}%)")
    print(f"  Med (0.5-0.8): {med:4d} docs ({med/len(confidences)*100:5.1f}%)")
    print(f"  Low (<0.5):   {low:4d} docs ({low/len(confidences)*100:5.1f}%)")

# Check specific company (NVDA)
print("\n" + "=" * 70)
print("SAMPLE COMPANY: NVDA")
print("=" * 70)

nvda_id = "cc9e0401-3f70-4eaa-bf4f-42786881c777"
nvda_results = collection.get(
    where={"company_id": {"$eq": nvda_id}},
    include=["documents", "metadatas"]
)

if nvda_results['ids']:
    print(f"\n✅ NVDA documents: {len(nvda_results['ids'])}")
    
    # NVDA dimensions
    nvda_dims = Counter(m.get('dimension') for m in nvda_results['metadatas'])
    print("\n  Dimensions:")
    for dim, count in nvda_dims.most_common():
        print(f"    {dim:25s}: {count:3d} docs")
    
    # NVDA sources
    nvda_sources = Counter(m.get('source_type') for m in nvda_results['metadatas'])
    print("\n  Sources:")
    for source, count in nvda_sources.most_common():
        print(f"    {source:30s}: {count:3d} docs")
    
    # Sample document
    print(f"\n  📄 Sample Document:")
    print(f"    ID:         {nvda_results['ids'][0]}")
    print(f"    Source:     {nvda_results['metadatas'][0].get('source_type')}")
    print(f"    Category:   {nvda_results['metadatas'][0].get('signal_category')}")
    print(f"    Dimension:  {nvda_results['metadatas'][0].get('dimension')}")
    print(f"    Confidence: {nvda_results['metadatas'][0].get('confidence')}")
    print(f"    Content:    {nvda_results['documents'][0][:150]}...")
else:
    print("\n❌ No NVDA documents found!")

# Data quality checks
print("\n" + "=" * 70)
print("DATA QUALITY CHECKS")
print("=" * 70)

missing_company_id = sum(1 for m in metadatas if not m.get("company_id"))
missing_dimension = sum(1 for m in metadatas if not m.get("dimension"))
missing_source = sum(1 for m in metadatas if not m.get("source_type"))
missing_confidence = sum(1 for m in metadatas if not m.get("confidence"))

print(f"\n⚠️  Missing metadata:")
print(f"  company_id:     {missing_company_id:4d} docs")
print(f"  dimension:      {missing_dimension:4d} docs")
print(f"  source_type:    {missing_source:4d} docs")
print(f"  confidence:     {missing_confidence:4d} docs")

# Content length analysis
print("\n" + "=" * 70)
print("CONTENT LENGTH")
print("=" * 70)

content_lengths = [len(doc) for doc in documents]
if content_lengths:
    avg_len = sum(content_lengths) / len(content_lengths)
    min_len = min(content_lengths)
    max_len = max(content_lengths)
    
    print(f"\n📏 Content length statistics:")
    print(f"  Average: {avg_len:,.0f} chars")
    print(f"  Min:     {min_len:,d} chars")
    print(f"  Max:     {max_len:,d} chars")
    
    # Length buckets
    short = sum(1 for l in content_lengths if l < 200)
    medium = sum(1 for l in content_lengths if 200 <= l < 1000)
    long = sum(1 for l in content_lengths if l >= 1000)
    
    print(f"\n  Short (<200):     {short:4d} docs")
    print(f"  Medium (200-1K):  {medium:4d} docs")
    print(f"  Long (≥1K):       {long:4d} docs")

print("\n" + "=" * 70)
print("✅ SUMMARY COMPLETE")
print("=" * 70)