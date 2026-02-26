import asyncio
from app.services.integration.cs2_client import CS2Client

async def test():
    async with CS2Client(base_url="http://localhost:8000") as client:
        
        # Replace with a real company_id from your Snowflake COMPANIES table
        company_id = "0c5c7684-48a4-4e3c-8e24-98c96a18f2f0"
        
        evidence = await client.get_evidence(company_id)
        
        print(f"Total evidence items: {len(evidence)}")
        print()
        
        for ev in evidence:
            print(f"Source:     {ev.source_type.value}")
            print(f"Category:   {ev.signal_category.value}")
            print(f"Confidence: {ev.confidence}")
            print(f"Content:    {ev.content[:150]}...")
            print(f"Entities:   {len(ev.extracted_entities)} found")
            print("---")

asyncio.run(test())