from fastmcp import FastMCP
from typing import Dict, Any
import sys

mcp = FastMCP("pe-org-air")

@mcp.tool()
async def get_portfolio(fund_id: str = "default") -> Dict[str, Any]:
    """Return portfolio summary."""
    return {"status": "ok", "fund_id": fund_id}

@mcp.tool()  
async def get_company(ticker: str) -> Dict[str, Any]:
    """Return company data."""
    return {"status": "ok", "ticker": ticker}

# FastMCP 3.x requires this exact pattern for stdio transport
mcp.run(transport="stdio")