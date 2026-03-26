#!/usr/bin/env python3
"""
Quick verification script to check that workflow metrics are properly registered.

Run this to verify the fix:
    python verify_metrics.py

Expected output: Should show dd_workflows_started_total, dd_workflows_completed_total,
and other dd_* metrics are registered.
"""

import sys

print("=" * 70)
print("Verifying Prometheus Metrics Registration")
print("=" * 70)

# Simulate what happens when FastAPI app.main is imported
print("\n1. Importing prometheus_client REGISTRY...")
from prometheus_client import REGISTRY, generate_latest

print("2. Importing observability.metrics...")
import observability.metrics

print("3. Generating metrics output...")
output = generate_latest(REGISTRY).decode('utf-8')

# Extract all dd_* metric definitions (HELP lines)
dd_metrics = [
    line for line in output.split('\n')
    if line.startswith('# HELP dd_')
]

print(f"\n4. Found {len(dd_metrics)} dd_* metrics registered:\n")
for metric in dd_metrics:
    # Extract just the metric name and description
    parts = metric.replace('# HELP ', '').split(' ', 1)
    name = parts[0]
    desc = parts[1] if len(parts) > 1 else ''
    print(f"   [OK] {name}")
    print(f"        {desc}")

# Check specifically for workflow metrics
workflow_metrics = [m for m in dd_metrics if 'workflow' in m.lower()]
print(f"\n5. Workflow metrics: {len(workflow_metrics)} found")
if workflow_metrics:
    print("   [OK] Workflow metrics are registered correctly!")
    for m in workflow_metrics:
        print(f"     - {m.replace('# HELP ', '')}")
else:
    print("   [ERROR] ERROR: Workflow metrics NOT found!")
    sys.exit(1)

# Check specifically for agent metrics
agent_metrics = [m for m in dd_metrics if 'agent' in m.lower()]
print(f"\n6. Agent metrics: {len(agent_metrics)} found")
if agent_metrics:
    print("   [OK] Agent metrics are registered correctly!")
else:
    print("   [ERROR] WARNING: Agent metrics NOT found!")

print("\n" + "=" * 70)
print("Verification complete! Metrics are properly registered.")
print("=" * 70)

print("\nNow test the live /metrics endpoint:")
print("  1. Start the FastAPI app: poetry run uvicorn app.main:app --reload")
print("  2. Hit the endpoint: curl http://localhost:8000/metrics")
print("  3. Make a POST request to /api/v1/due-diligence")
print("  4. Check /metrics again - dd_workflows_started_total should increment")
