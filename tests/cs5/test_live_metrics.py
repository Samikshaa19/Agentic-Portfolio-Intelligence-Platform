#!/usr/bin/env python3
"""
Test script to verify live metrics are working.

Prerequisites:
1. FastAPI server must be running: poetry run uvicorn app.main:app --reload
2. Server should be on http://localhost:8000

This script will:
1. Check initial metrics state
2. Trigger a workflow
3. Check if metrics incremented
"""

import requests
import json
import sys

BASE_URL = "http://localhost:8000"

print("=" * 70)
print("Live Metrics Test")
print("=" * 70)

# Step 1: Check if server is running
print("\n[Step 1] Checking if FastAPI server is running...")
try:
    response = requests.get(f"{BASE_URL}/health", timeout=5)
    if response.status_code == 200:
        print("  [OK] Server is running")
    else:
        print(f"  [ERROR] Server returned status {response.status_code}")
        sys.exit(1)
except Exception as e:
    print(f"  [ERROR] Cannot connect to server: {e}")
    print("  Make sure to start the server with:")
    print("    poetry run uvicorn app.main:app --reload")
    sys.exit(1)

# Step 2: Check debug endpoint
print("\n[Step 2] Checking metrics registration...")
try:
    response = requests.get(f"{BASE_URL}/metrics/debug", timeout=5)
    data = response.json()
    print(f"  Total dd_* metrics registered: {data['total_dd_metrics_registered']}")
    print(f"  Workflow metrics with data: {data['workflow_metrics_count']}")

    if data['total_dd_metrics_registered'] < 14:
        print("  [WARNING] Expected 14 metrics, but found fewer")
        print("  You may need to restart the server completely (stop and start)")
    else:
        print("  [OK] All metrics are registered")

    if data['workflow_metrics_count'] > 0:
        print("\n  Current workflow metrics:")
        for metric, value in data['workflow_metrics'].items():
            print(f"    {metric} = {value}")
    else:
        print("  No workflow metrics have been incremented yet (expected)")

except Exception as e:
    print(f"  [ERROR] Cannot get debug metrics: {e}")

# Step 3: Trigger a workflow
print("\n[Step 3] Triggering a due diligence workflow...")
print("  Making POST request to /api/v1/due-diligence...")

try:
    payload = {
        "company_id": "TEST",
        "assessment_type": "screening"  # Use screening for faster test
    }

    response = requests.post(
        f"{BASE_URL}/api/v1/due-diligence",
        json=payload,
        timeout=120  # Give it 2 minutes
    )

    if response.status_code == 200:
        print("  [OK] Workflow completed successfully")
        result = response.json()
        print(f"  Assessment type: {result.get('assessment_type')}")
        print(f"  Error (if any): {result.get('error', 'None')}")
    else:
        print(f"  [WARNING] Workflow returned status {response.status_code}")
        print(f"  Response: {response.text[:200]}")

except Exception as e:
    print(f"  [ERROR] Workflow request failed: {e}")
    print("  The workflow may have timed out or errored")

# Step 4: Check metrics after workflow
print("\n[Step 4] Checking metrics after workflow...")
try:
    response = requests.get(f"{BASE_URL}/metrics/debug", timeout=5)
    data = response.json()

    if data['workflow_metrics_count'] > 0:
        print("  [SUCCESS] Workflow metrics are now populated!")
        print("\n  Current values:")
        for metric, value in data['workflow_metrics'].items():
            print(f"    {metric} = {value}")

        # Calculate success rate if we have the data
        started = sum(v for k, v in data['workflow_metrics'].items()
                      if 'started' in k)
        completed = sum(v for k, v in data['workflow_metrics'].items()
                        if 'completed' in k)
        failed = sum(v for k, v in data['workflow_metrics'].items()
                     if 'failed' in k)

        if started > 0:
            success_rate = (completed / started) * 100
            print(f"\n  Calculated metrics:")
            print(f"    Total started: {started}")
            print(f"    Total completed: {completed}")
            print(f"    Total failed: {failed}")
            print(f"    Success rate: {success_rate:.1f}%")
    else:
        print("  [ERROR] Workflow metrics are still empty!")
        print("\n  Possible issues:")
        print("    1. The workflow failed before calling record_workflow_complete()")
        print("    2. Check server logs for errors")
        print("    3. The server might need a full restart (not just reload)")

except Exception as e:
    print(f"  [ERROR] Cannot get metrics: {e}")

print("\n" + "=" * 70)
print("Test Complete")
print("=" * 70)
print("\nNext steps:")
print("  1. Check server logs for 'workflow_metric_*_recorded' messages")
print("  2. Try accessing http://localhost:8000/metrics/debug in your browser")
print("  3. If metrics are still empty, restart the server completely")
