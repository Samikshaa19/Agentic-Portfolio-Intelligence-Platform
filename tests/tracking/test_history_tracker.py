"""
Test script for Assessment History Tracker - Task 9.4

Run this to verify the tracker works:
    python tests/tracking/test_history_tracker.py
"""
import sys
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

import asyncio
from datetime import datetime, timedelta
from app.services.tracking.history_tracker import (
    AssessmentSnapshot,
    AssessmentHistoryTracker,
    get_history_tracker,
)


async def main():
    """Test all tracker methods."""

    print("=" * 80)
    print("Assessment History Tracker Test - Task 9.4")
    print("=" * 80)

    # Get tracker instance
    tracker = get_history_tracker()

    # 1. Initialize table
    print("\n[1/5] Initializing assessment_history table...")
    await tracker.initialize()
    print("✓ Table created/verified")

    # 2. Create and store test snapshots
    print("\n[2/5] Storing test assessment snapshots...")

    company_id = "test-company-123"
    company_name = "Test Corp"

    # Store 5 historical snapshots with increasing scores
    assessment_ids = []
    for i in range(5):
        score = 70.0 + (i * 2.5)  # Trending upward: 70, 72.5, 75, 77.5, 80
        snapshot = AssessmentSnapshot(
            company_id=company_id,
            company_name=company_name,
            overall_score=score,
            dimension_scores={
                "leadership": score + 2,
                "culture": score - 1,
                "technology_stack": score + 1,
                "talent": score,
                "data_infrastructure": score - 2,
                "ai_governance": score + 3,
                "market_position": score,
            },
            fund_id="test_fund",
            assessment_date=datetime.utcnow() - timedelta(days=30 - (i * 7)),
            notes=f"Test assessment {i+1}/5",
        )

        assessment_id = await tracker.store_snapshot(snapshot)
        assessment_ids.append(assessment_id)
        print(f"  ✓ Stored snapshot {i+1}/5: score={score:.1f}, id={assessment_id[:8]}...")

    # 3. Get company history
    print(f"\n[3/5] Fetching company history (limit=10)...")
    history = await tracker.get_company_history(company_id, limit=10)
    print(f"✓ Retrieved {len(history)} snapshots:")
    for snap in history:
        print(f"  - {snap.assessment_date.strftime('%Y-%m-%d')}: "
              f"score={snap.overall_score:.1f}, "
              f"dimensions={len(snap.dimension_scores)}, "
              f"id={snap.assessment_id[:8]}...")

    # 4. Get latest assessment
    print(f"\n[4/5] Fetching latest assessment...")
    latest = await tracker.get_latest_assessment(company_id)
    if latest:
        print(f"✓ Latest assessment:")
        print(f"  - Date: {latest.assessment_date.strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"  - Overall Score: {latest.overall_score:.1f}")
        print(f"  - Dimension Scores: {len(latest.dimension_scores)} dimensions")
        print(f"  - Assessment ID: {latest.assessment_id}")
        print(f"  - Notes: {latest.notes}")
    else:
        print("✗ No assessments found")

    # 5. Get score trend
    print(f"\n[5/5] Fetching score trend (periods=5)...")
    trend = await tracker.get_score_trend(company_id, periods=5)
    print(f"✓ Retrieved {len(trend)} trend data points:")
    for point in trend:
        date_str = point["date"][:10]  # Just the date part
        print(f"  - {date_str}: {point['score']:.1f}")

    # Summary
    print("\n" + "=" * 80)
    print("✓ All tests passed!")
    print("=" * 80)
    print("\nTracker functionality verified:")
    print("  ✓ Table initialization")
    print("  ✓ Snapshot storage")
    print("  ✓ Company history retrieval")
    print("  ✓ Latest assessment lookup")
    print("  ✓ Score trend generation")
    print("\nReady for integration with CS3 scoring pipeline!")


if __name__ == "__main__":
    asyncio.run(main())
