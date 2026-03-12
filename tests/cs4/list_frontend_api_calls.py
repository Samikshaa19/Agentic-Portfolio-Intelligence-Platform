"""
List all API calls made by the Streamlit frontend.
Extracts from api_client.py
"""

import re

print("=" * 80)
print("FRONTEND API CALLS (from api_client.py)")
print("=" * 80)

# Read the api_client.py file
try:
    with open("streamlit_ui/utils/api_client.py", "r") as f:
        content = f.read()
except FileNotFoundError:
    print("❌ File not found: streamlit_ui/utils/api_client.py")
    exit(1)

# Extract all API call patterns
patterns = [
    r'requests\.(get|post|put|delete|patch)\(f?["\']({self\.base_url}[^"\']+)["\']',
    r'requests\.(get|post|put|delete|patch)\(["\']([^"\']+)["\']',
]

api_calls = []

# Find all request calls
for pattern in patterns:
    matches = re.findall(pattern, content, re.MULTILINE)
    for method, url in matches:
        api_calls.append({
            "method": method.upper(),
            "url": url
        })

# Group by endpoint prefix
from collections import defaultdict

by_prefix = defaultdict(list)

for call in api_calls:
    url = call["url"]
    # Clean up the URL
    url = url.replace("{self.base_url}", "")
    url = url.replace("f\"", "").replace("\"", "")
    
    # Extract prefix
    parts = [p for p in url.split("/") if p and not p.startswith("{")]
    prefix = parts[0] if parts else "root"
    
    by_prefix[prefix].append({
        "method": call["method"],
        "url": url
    })

# Display
for prefix in sorted(by_prefix.keys()):
    print(f"\n📁 /{prefix}")
    print("-" * 80)
    
    seen = set()
    for call in by_prefix[prefix]:
        key = f"{call['method']} {call['url']}"
        if key not in seen:
            print(f"  {call['method']:8s} {call['url']}")
            seen.add(key)

print("\n" + "=" * 80)
print(f"Total unique API calls: {len(set(f\"{c['method']} {c['url']}\" for c in api_calls))}")
print("=" * 80)

# Check for search specifically
search_calls = [c for c in api_calls if "search" in c["url"].lower()]

if search_calls:
    print("\n🔍 SEARCH API CALLS:")
    for call in search_calls:
        url = call["url"].replace("{self.base_url}", "")
        print(f"  {call['method']:8s} {url}")
else:
    print("\n⚠️  NO SEARCH CALLS FOUND IN FRONTEND!")

# Check base_url configuration
base_url_match = re.search(r'self\.base_url\s*=\s*.*?["\']([^"\']+)["\']', content)
if base_url_match:
    print(f"\n🌐 Default base_url: {base_url_match.group(1)}")
