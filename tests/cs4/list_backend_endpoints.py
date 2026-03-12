"""
List all FastAPI endpoints defined in your backend.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from app.main import app
from fastapi.routing import APIRoute

print("=" * 80)
print("BACKEND API ENDPOINTS")
print("=" * 80)

endpoints = []

for route in app.routes:
    if isinstance(route, APIRoute):
        endpoints.append({
            "path": route.path,
            "methods": list(route.methods),
            "name": route.name,
            "tags": route.tags or []
        })

# Group by tag/prefix
from collections import defaultdict

by_prefix = defaultdict(list)
for ep in endpoints:
    prefix = ep["path"].split("/")[1] if len(ep["path"].split("/")) > 1 else "root"
    by_prefix[prefix].append(ep)

# Display grouped
for prefix in sorted(by_prefix.keys()):
    print(f"\n📁 /{prefix}")
    print("-" * 80)
    
    for ep in sorted(by_prefix[prefix], key=lambda x: x["path"]):
        methods = ", ".join(ep["methods"])
        tags = f"[{', '.join(ep['tags'])}]" if ep["tags"] else ""
        print(f"  {methods:20s} {ep['path']:50s} {tags}")

print("\n" + "=" * 80)
print(f"Total endpoints: {len(endpoints)}")
print("=" * 80)

# Check for search endpoint specifically
search_endpoints = [ep for ep in endpoints if "search" in ep["path"].lower()]

if search_endpoints:
    print("\n🔍 SEARCH ENDPOINTS FOUND:")
    for ep in search_endpoints:
        methods = ", ".join(ep["methods"])
        print(f"  {methods:10s} {ep['path']}")
else:
    print("\n⚠️  NO SEARCH ENDPOINTS FOUND!")
    print("   The /search route is not registered in your app!")
