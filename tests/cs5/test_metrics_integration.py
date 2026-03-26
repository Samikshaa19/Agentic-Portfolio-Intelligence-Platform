#!/usr/bin/env python3
"""
Integration test to verify that workflow metrics appear in /metrics endpoint.

This simulates what happens when:
1. FastAPI app.main is loaded (imports REGISTRY and observability.metrics)
2. /metrics endpoint is called
3. A workflow runs and calls record_workflow_started()
4. /metrics is called again to see the incremented counter

Run: python test_metrics_integration.py
"""

import sys
from io import StringIO

print("=" * 70)
print("Prometheus Metrics Integration Test")
print("=" * 70)

# Step 1: Simulate FastAPI app startup (importing app.main)
print("\n[Step 1] Simulating FastAPI app startup...")
print("  - Importing prometheus_client.REGISTRY")
from prometheus_client import REGISTRY, generate_latest

print("  - Importing observability.metrics (registers all dd_* metrics)")
import observability.metrics

# Step 2: Simulate /metrics endpoint being called BEFORE any workflow runs
print("\n[Step 2] Simulating GET /metrics BEFORE any workflow...")
initial_output = generate_latest(REGISTRY).decode('utf-8')

# Check if workflow metrics exist (they should, even with 0 counts)
has_workflows_started = 'dd_workflows_started_total' in initial_output
has_workflows_completed = 'dd_workflows_completed_total' in initial_output

print(f"  dd_workflows_started_total present: {has_workflows_started}")
print(f"  dd_workflows_completed_total present: {has_workflows_completed}")

if not has_workflows_started or not has_workflows_completed:
    print("\n[ERROR] Workflow metrics not found in /metrics!")
    print("This means the fix did NOT work.")
    sys.exit(1)

# Extract the initial count (should be 0 or not shown)
started_lines = [line for line in initial_output.split('\n')
                 if line.startswith('dd_workflows_started_total{')]
completed_lines = [line for line in initial_output.split('\n')
                   if line.startswith('dd_workflows_completed_total{')]

print(f"\n  Initial started count: {len(started_lines)} labels")
print(f"  Initial completed count: {len(completed_lines)} labels")

# Step 3: Simulate a workflow running
print("\n[Step 3] Simulating workflow execution...")
print("  - Calling record_workflow_started('full')")
observability.metrics.record_workflow_started("full")

print("  - Workflow runs...")
print("  - Calling record_workflow_complete('full')")
observability.metrics.record_workflow_complete("full")

# Step 4: Simulate /metrics endpoint being called AFTER workflow
print("\n[Step 4] Simulating GET /metrics AFTER workflow...")
final_output = generate_latest(REGISTRY).decode('utf-8')

# Check if the counters incremented
started_lines = [line for line in final_output.split('\n')
                 if 'dd_workflows_started_total{assessment_type="full"}' in line]
completed_lines = [line for line in final_output.split('\n')
                   if 'dd_workflows_completed_total{assessment_type="full"}' in line]

print(f"\n  Metrics after workflow:")
for line in started_lines:
    if not line.startswith('#'):
        print(f"    {line}")
for line in completed_lines:
    if not line.startswith('#'):
        print(f"    {line}")

# Verify the counts are > 0
success = False
for line in started_lines:
    if not line.startswith('#') and 'dd_workflows_started_total{assessment_type="full"}' in line:
        # Extract the value
        parts = line.split()
        if len(parts) >= 2:
            value = float(parts[1])
            if value > 0:
                success = True
                print(f"\n  [OK] dd_workflows_started_total incremented to {value}")
            break

if not success:
    print("\n[ERROR] dd_workflows_started_total did not increment!")
    sys.exit(1)

success = False
for line in completed_lines:
    if not line.startswith('#') and 'dd_workflows_completed_total{assessment_type="full"}' in line:
        parts = line.split()
        if len(parts) >= 2:
            value = float(parts[1])
            if value > 0:
                success = True
                print(f"  [OK] dd_workflows_completed_total incremented to {value}")
            break

if not success:
    print("\n[ERROR] dd_workflows_completed_total did not increment!")
    sys.exit(1)

# Step 5: Test with different assessment types
print("\n[Step 5] Testing with different assessment types...")
observability.metrics.record_workflow_started("screening")
observability.metrics.record_workflow_complete("screening")

final_output = generate_latest(REGISTRY).decode('utf-8')
screening_lines = [line for line in final_output.split('\n')
                   if 'dd_workflows_started_total{assessment_type="screening"}' in line
                   and not line.startswith('#')]

if screening_lines:
    print(f"  [OK] Screening workflow metrics work too:")
    print(f"    {screening_lines[0]}")
else:
    print("  [WARNING] Screening metrics not found")

# Final summary
print("\n" + "=" * 70)
print("Integration Test Result: SUCCESS")
print("=" * 70)
print("\nThe fix works! Workflow metrics are:")
print("  1. Registered to REGISTRY at app startup")
print("  2. Visible in /metrics endpoint before any workflows run")
print("  3. Properly incremented when workflows execute")
print("  4. Properly labeled with assessment_type")
print("\nYou can now test with the live FastAPI app.")
