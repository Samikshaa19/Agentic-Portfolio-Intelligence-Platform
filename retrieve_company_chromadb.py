"""
Retrieve ALL data for NVDA from ChromaDB
Includes: CS2 signals, SEC chunks, leadership profiles, AND analyst notes
"""

from app.services.retrieval.hybrid import HybridRetriever
from collections import Counter
import json

# Initialize retriever
retriever = HybridRetriever(persist_dir="./chroma_data")

# NVDA company ID
NVDA_ID = "cc9e0401-3f70-4eaa-bf4f-42786881c777"

print("=" * 80)
print("NVDA - COMPLETE EVIDENCE RETRIEVAL")
print("=" * 80)

# Get ALL NVDA documents
results = retriever._collection.get(
    where={"company_id": NVDA_ID},
    include=["documents", "metadatas"],
    limit=1000  # Get all
)

if not results or not results["ids"]:
    print("\nNo documents found for NVDA!")
    exit()

total_docs = len(results["ids"])
print(f"\nTotal NVDA Documents: {total_docs}")

# ============================================================================
# BREAKDOWN BY SOURCE TYPE
# ============================================================================

print("\n" + "=" * 80)
print("BY SOURCE TYPE")
print("=" * 80)

source_types = Counter(m.get("source_type") for m in results["metadatas"])

for source, count in source_types.most_common():
    print(f"\n{source}: {count} docs")
    
    # Show sample for this source
    docs_of_type = [
        (results["ids"][i], results["documents"][i], results["metadatas"][i])
        for i in range(len(results["ids"]))
        if results["metadatas"][i].get("source_type") == source
    ]
    
    # Show first doc of this type
    if docs_of_type:
        doc_id, content, metadata = docs_of_type[0]
        print(f"   Sample ID: {doc_id}")
        print(f"   Dimension: {metadata.get('dimension')}")
        print(f"   Confidence: {metadata.get('confidence')}")
        print(f"   Content preview: {content[:150]}...")

# ============================================================================
# ANALYST NOTES SPECIFICALLY
# ============================================================================

print("\n" + "=" * 80)
print("ANALYST NOTES (Manual Submissions)")
print("=" * 80)

analyst_note_types = [
    "interview_transcript",
    "dd_finding",
    "data_room_summary",
    "management_meeting"
]

analyst_notes = [
    (results["ids"][i], results["documents"][i], results["metadatas"][i])
    for i in range(len(results["ids"]))
    if results["metadatas"][i].get("source_type") in analyst_note_types
]

if analyst_notes:
    print(f"\nFound {len(analyst_notes)} analyst notes\n")
    
    for doc_id, content, metadata in analyst_notes:
        note_type = metadata.get("source_type")
        
        print("─" * 80)
        print(f"{note_type.upper()}")
        print("─" * 80)
        print(f"ID:              {doc_id}")
        print(f"Dimension:       {metadata.get('dimension')}")
        print(f"Assessor:        {metadata.get('assessor')}")
        print(f"Confidence:      {metadata.get('confidence')}")
        print(f"Created:         {metadata.get('created_at')}")
        
        if metadata.get("interviewee"):
            print(f"Interviewee:     {metadata.get('interviewee')}")
            print(f"Title:           {metadata.get('interviewee_title')}")
        
        if metadata.get("severity"):
            print(f"Severity:        {metadata.get('severity')}")
        
        if metadata.get("document_name"):
            print(f"Document:        {metadata.get('document_name')}")
        
        print(f"\nFULL CONTENT ({len(content)} chars):")
        print(content)
        print("\n")
else:
    print("\nNo analyst notes found for NVDA")
    print("   Analyst notes are submitted manually via UI or API")

# ============================================================================
# CS2 SIGNALS
# ============================================================================

print("\n" + "=" * 80)
print("CS2 SIGNALS (Automated Collection)")
print("=" * 80)

cs2_source_types = [
    "job_posting",
    "patent_uspto",
    "glassdoor_review",
    "board_proxy_def14a",
    "digital_presence",
    "sec_10k_item_1",
    "sec_10k_item_1a",
    "sec_10k_item_7",
]

cs2_signals = [
    (results["ids"][i], results["documents"][i], results["metadatas"][i])
    for i in range(len(results["ids"]))
    if results["metadatas"][i].get("source_type") in cs2_source_types
]

print(f"\nFound {len(cs2_signals)} CS2 signals")

# Group by source type
cs2_by_source = Counter(m.get("source_type") for _, _, m in cs2_signals)

for source, count in cs2_by_source.most_common():
    print(f"   {source:25s}: {count} signals")

# Show one sample
if cs2_signals:
    print("\nSample CS2 Signal:")
    doc_id, content, metadata = cs2_signals[0]
    print(f"   Source: {metadata.get('source_type')}")
    print(f"   Category: {metadata.get('signal_category')}")
    print(f"   Dimension: {metadata.get('dimension')}")
    print(f"   Content: {content[:200]}...")

# ============================================================================
# SEC FILING CHUNKS
# ============================================================================

print("\n" + "=" * 80)
print("SEC FILING CHUNKS")
print("=" * 80)

sec_chunks = [
    (results["ids"][i], results["documents"][i], results["metadatas"][i])
    for i in range(len(results["ids"]))
    if results["metadatas"][i].get("source_type") == "sec_filing"
]

if sec_chunks:
    print(f"\nFound {len(sec_chunks)} SEC filing chunks")
    
    # Group by dimension
    sec_by_dim = Counter(m.get("dimension") for _, _, m in sec_chunks)
    
    for dim, count in sec_by_dim.most_common():
        print(f"   {dim:25s}: {count} chunks")
else:
    print("\nNo SEC chunks found")

# ============================================================================
# LEADERSHIP PROFILES
# ============================================================================

print("\n" + "=" * 80)
print("LEADERSHIP PROFILES")
print("=" * 80)

leadership = [
    (results["ids"][i], results["documents"][i], results["metadatas"][i])
    for i in range(len(results["ids"]))
    if results["metadatas"][i].get("source_type") in ["leadership_profile", "leadership_signals"]
]

if leadership:
    print(f"\n✅ Found {len(leadership)} leadership documents")
    
    # Show executives
    executives = []
    for doc_id, content, metadata in leadership:
        if metadata.get("interviewee"):
            executives.append({
                "name": metadata.get("interviewee"),
                "title": metadata.get("interviewee_title"),
                "confidence": metadata.get("confidence")
            })
    
    if executives:
        print("\n   Executives profiled:")
        for exec in executives:
            print(f"   - {exec['name']:30s} ({exec['title']}) - conf: {exec['confidence']}")
else:
    print("\n No leadership profiles found")

# ============================================================================
# SUMMARY
# ============================================================================

print("\n" + "=" * 80)
print("SUMMARY")
print("=" * 80)

print(f"\nNVDA Evidence Breakdown:")
print(f"  CS2 Signals:        {len(cs2_signals):3d} docs")
print(f"  SEC Chunks:         {len(sec_chunks):3d} docs")
print(f"  Leadership:         {len(leadership):3d} docs")
print(f"  Analyst Notes:      {len(analyst_notes):3d} docs")
print(f"  ─────────────────────────")
print(f"  TOTAL:              {total_docs:3d} docs")

print(f"\nDimensions covered:")
dimensions = Counter(m.get("dimension") for m in results["metadatas"])
for dim, count in dimensions.most_common():
    print(f"  {dim:25s}: {count:3d} docs")

print("\n" + "=" * 80)

# ============================================================================
# EXPORT OPTIONS
# ============================================================================

print("\nExport options:")
print("  1. Save to JSON: python retrieve_nvda_data.py > nvda_evidence.json")
print("  2. Search specific: Use /api/v1/search endpoint")
print("  3. Generate justification: Use /api/v1/justify endpoint")

# Optional: Export to JSON
if input("\nExport all NVDA data to JSON? (y/n): ").lower() == 'y':
    export_data = []
    
    for i in range(len(results["ids"])):
        export_data.append({
            "doc_id": results["ids"][i],
            "content": results["documents"][i],
            "metadata": results["metadatas"][i]
        })
    
    with open("nvda_evidence_export.json", "w") as f:
        json.dump(export_data, f, indent=2)
    
    print(f" Exported {len(export_data)} documents to nvda_evidence_export.json")