# test_portfolio_service.py
import sys
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

import asyncio
from app.services.integration.portfolio_data_service import get_portfolio_data_service

async def main():
    svc = get_portfolio_data_service()

    print("\n=== Portfolio View ===")
    views = await svc.get_portfolio_view()
    for v in views:
        print(f"  {v.ticker}: org_air={v.org_air:.1f}  delta={v.delta_since_entry:+.1f}  evidence={v.evidence_count}")

    print("\n=== Single Company ===")
    view = await svc.get_company_view("NVDA")
    if view:
        print(f"  {view.ticker}: vr={view.vr_score:.1f}  hr={view.hr_score:.1f}  ci={view.confidence_interval}")

    print("\n=== Dimension Scores ===")
    dims = await svc.get_dimension_scores("NVDA")
    for d, s in dims.items():
        print(f"  {d}: {s:.1f}")

asyncio.run(main())