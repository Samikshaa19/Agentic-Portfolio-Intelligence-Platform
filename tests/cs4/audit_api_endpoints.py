"""
Complete API Audit - Compare Backend vs Frontend
"""

import sys
from pathlib import Path
import re

sys.path.insert(0, str(Path(__file__).parent))

print("=" * 80)
print("COMPLETE API AUDIT - BACKEND vs FRONTEND")
print("=" * 80)

# ============================================================================
# PART 1: BACKEND ENDPOINTS
# ============================================================================

print("\n" + "=" * 80)
print("PART 1: BACKEND ENDPOINTS (FastAPI)")
print("=" * 80)

try:
    from app.main import app
    from fastapi.routing import APIRoute
    
    backend_endpoints = {}
    
    for route in app.routes:
        if isinstance(route, APIRoute):
            for method in route.methods:
                key = f"{method} {route.path}"
                backend_endpoints[key] = {
                    "method": method,
                    "path": route.path,
                    "name": route.name,
                    "tags": route.tags or []
                }
    
    # Group by prefix
    by_prefix = {}
    for key, ep in backend_endpoints.items():
        parts = ep["path"].split("/")
        prefix = f"/{parts[1]}" if len(parts) > 1 and parts[1] else "/"
        
        if prefix not in by_prefix:
            by_prefix[prefix] = []
        by_prefix[prefix].append(ep)
    
    # Display
    for prefix in sorted(by_prefix.keys()):
        print(f"\n📁 {prefix}")
        print("   " + "-" * 76)
        
        for ep in sorted(by_prefix[prefix], key=lambda x: x["path"]):
            tags = f"[{', '.join(ep['tags'])}]" if ep['tags'] else ""
            print(f"   {ep['method']:8s} {ep['path']:45s} {tags}")
    
    print(f"\n✅ Total backend endpoints: {len(backend_endpoints)}")
    
    # Check for search
    search_eps = [ep for ep in backend_endpoints.values() if "search" in ep["path"].lower()]
    if search_eps:
        print(f"\n🔍 Search endpoints found: {len(search_eps)}")
        for ep in search_eps:
            print(f"   {ep['method']} {ep['path']}")
    else:
        print("\n⚠️  NO search endpoints in backend!")
        
except Exception as e:
    print(f"❌ Could not load backend: {e}")
    import traceback
    traceback.print_exc()

# ============================================================================
# PART 2: FRONTEND API CALLS
# ============================================================================

print("\n" + "=" * 80)
print("PART 2: FRONTEND API CALLS (Streamlit)")
print("=" * 80)

try:
    api_client_path = Path("streamlit_ui/utils/api_client.py")
    
    if not api_client_path.exists():
        print(f"❌ File not found: {api_client_path}")
    else:
        with open(api_client_path, "r", encoding="utf-8") as f:
            content = f.read()
        
        # Find base_url
        base_url_match = re.search(r'self\.base_url\s*=\s*.*?["\']([^"\']+)["\']', content)
        base_url = base_url_match.group(1) if base_url_match else "UNKNOWN"
        
        print(f"\n🌐 Base URL: {base_url}")
        
        # Extract API calls
        request_pattern = r'requests\.(get|post|put|delete|patch)\(f?"?\{?self\.base_url\}?/?([^"\']+)["\']'
        matches = re.findall(request_pattern, content)
        
        frontend_calls = {}
        for method, path in matches:
            # Clean path
            path = path.strip('/"').split('"')[0].split("'")[0]
            if path and not path.startswith("http"):
                key = f"{method.upper()} /{path}"
                frontend_calls[key] = {
                    "method": method.upper(),
                    "path": f"/{path}"
                }
        
        # Group by prefix
        by_prefix = {}
        for key, call in frontend_calls.items():
            parts = call["path"].split("/")
            prefix = f"/{parts[1]}" if len(parts) > 1 and parts[1] else "/"
            
            if prefix not in by_prefix:
                by_prefix[prefix] = []
            by_prefix[prefix].append(call)
        
        # Display
        for prefix in sorted(by_prefix.keys()):
            print(f"\n📁 {prefix}")
            print("   " + "-" * 76)
            
            for call in sorted(by_prefix[prefix], key=lambda x: x["path"]):
                print(f"   {call['method']:8s} {call['path']}")
        
        print(f"\n✅ Total frontend API calls: {len(frontend_calls)}")
        
        # Check for search
        search_calls = [c for c in frontend_calls.values() if "search" in c["path"].lower()]
        if search_calls:
            print(f"\n🔍 Search calls found: {len(search_calls)}")
            for call in search_calls:
                print(f"   {call['method']} {call['path']}")
        else:
            print("\n⚠️  NO search calls in frontend!")

except Exception as e:
    print(f"❌ Could not analyze frontend: {e}")
    import traceback
    traceback.print_exc()

# ============================================================================
# PART 3: COMPARISON
# ============================================================================

print("\n" + "=" * 80)
print("PART 3: MISMATCHES (Frontend calls that don't exist in Backend)")
print("=" * 80)

if 'backend_endpoints' in locals() and 'frontend_calls' in locals():
    mismatches = []
    
    for fe_key, fe_call in frontend_calls.items():
        # Check if this endpoint exists in backend
        found = False
        for be_key, be_ep in backend_endpoints.items():
            if fe_call["method"] == be_ep["method"] and fe_call["path"] == be_ep["path"]:
                found = True
                break
        
        if not found:
            mismatches.append(fe_call)
    
    if mismatches:
        print(f"\n⚠️  Found {len(mismatches)} mismatches:")
        for call in mismatches:
            print(f"   {call['method']:8s} {call['path']:50s} ← MISSING IN BACKEND!")
    else:
        print("\n✅ All frontend calls have matching backend endpoints!")

else:
    print("\n⚠️  Could not compare (backend or frontend data missing)")

print("\n" + "=" * 80)
