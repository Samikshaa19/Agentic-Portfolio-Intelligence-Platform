"""
Test script for LLM Leadership Extraction.

This script tests the LLM extractor on a real company URL to verify it works
before integrating into the main pipeline.

Usage:
    python test_llm_extraction.py

Requirements:
    - ANTHROPIC_API_KEY environment variable set
    - httpx, anthropic, beautifulsoup4 installed
"""

import asyncio
import sys
import os
from dotenv import load_dotenv
load_dotenv()
# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.pipelines.collectors.llm_leadership_extractor import LLMLeadershipExtractor


async def test_extraction():
    """Test LLM extraction on a real company."""
    
    # Test case: Microsoft's leadership page
    test_url = "https://www.aboutamazon.com/news/workplace/amazon-s-team-members"
    company_name = "Microsoft Corporation"
    ticker = "MSFT"
    
    print("=" * 60)
    print("LLM Leadership Extraction Test")
    print("=" * 60)
    print(f"Company: {company_name} ({ticker})")
    print(f"URL: {test_url}")
    print("-" * 60)
    
    # Create extractor
    extractor = LLMLeadershipExtractor()
    
    try:
        # Extract executives
        print("\nFetching and extracting executives...")
        executives = await extractor.extract_from_url(test_url, company_name, ticker)
        
        if not executives:
            print("\n❌ FAILED: No executives extracted")
            return False
        
        print(f"\n✅ SUCCESS: Extracted {len(executives)} executives")
        print("\n" + "=" * 60)
        print("EXECUTIVES FOUND:")
        print("=" * 60)
        
        # Display results
        ai_count = 0
        for i, exec_profile in enumerate(executives, 1):
            is_ai = "AI-Relevant" in " ".join(exec_profile.sources)
            if is_ai:
                ai_count += 1
            
            print(f"\n{i}. {exec_profile.name}")
            print(f"   Title: {exec_profile.title}")
            print(f"   Role Weight: {exec_profile.role_weight}")
            print(f"   AI-Relevant: {'YES ✓' if is_ai else 'NO'}")
            print(f"   AI Score: {exec_profile.max_indicator_score}")
            
            if exec_profile.indicators:
                print(f"   AI Indicators ({len(exec_profile.indicators)}):")
                for ind in exec_profile.indicators:
                    print(f"      - {ind.type.value}: {ind.evidence[:80]}...")
        
        print("\n" + "=" * 60)
        print("SUMMARY:")
        print("=" * 60)
        print(f"Total Executives: {len(executives)}")
        print(f"AI-Relevant Executives: {ai_count}")
        print(f"Generic Executives: {len(executives) - ai_count}")
        print(f"Success Rate: {(len(executives) > 0) * 100}%")
        
        return True
        
    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        import traceback
        traceback.print_exc()
        return False
    
    finally:
        await extractor.close()


async def test_multiple_companies():
    """Test extraction on multiple companies to verify robustness."""
    
    test_cases = [
        {
            "url": "https://www.microsoft.com/en-us/about/leadership",
            "name": "Microsoft Corporation",
            "ticker": "MSFT"
        },
        {
            "url": "https://www.nvidia.com/en-us/about-nvidia/leadership/",
            "name": "NVIDIA Corporation",
            "ticker": "NVDA"
        },
        {
            "url": "https://about.google/intl/en-US/leadership/",
            "name": "Alphabet Inc.",
            "ticker": "GOOGL"
        }
    ]
    
    print("=" * 60)
    print("MULTI-COMPANY LLM EXTRACTION TEST")
    print("=" * 60)
    
    extractor = LLMLeadershipExtractor()
    results = []
    
    try:
        for i, test_case in enumerate(test_cases, 1):
            print(f"\n[{i}/{len(test_cases)}] Testing: {test_case['ticker']}")
            print(f"URL: {test_case['url']}")
            
            executives = await extractor.extract_from_url(
                test_case['url'],
                test_case['name'],
                test_case['ticker']
            )
            
            ai_count = sum(1 for e in executives if "AI-Relevant" in " ".join(e.sources))
            
            result = {
                "ticker": test_case['ticker'],
                "total": len(executives),
                "ai_relevant": ai_count,
                "success": len(executives) > 0
            }
            results.append(result)
            
            status = "✅ SUCCESS" if result['success'] else "❌ FAILED"
            print(f"{status}: {result['total']} executives ({result['ai_relevant']} AI-relevant)")
        
        print("\n" + "=" * 60)
        print("OVERALL RESULTS:")
        print("=" * 60)
        
        total_success = sum(1 for r in results if r['success'])
        print(f"Success Rate: {total_success}/{len(results)} ({total_success/len(results)*100:.0f}%)")
        
        for result in results:
            print(f"  {result['ticker']}: {result['total']} execs, {result['ai_relevant']} AI-relevant")
        
    finally:
        await extractor.close()


if __name__ == "__main__":
    # Check for API key
    if not os.getenv("ANTHROPIC_API_KEY"):
        print("ERROR: ANTHROPIC_API_KEY environment variable not set")
        print("Set it with: export ANTHROPIC_API_KEY='your-key-here'")
        sys.exit(1)
    
    # Run single test
    print("Running single company test...\n")
    success = asyncio.run(test_extraction())
    
    if success:
        print("\n" + "=" * 60)
        choice = input("\nRun multi-company test? (y/n): ")
        if choice.lower() == 'y':
            asyncio.run(test_multiple_companies())
    
    sys.exit(0 if success else 1)